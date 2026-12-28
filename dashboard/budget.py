"""Every Groq attempt reserves quota first. Store only hashed identifiers."""
import hashlib, hmac, json, os, re, sqlite3, time, urllib.request, uuid
from contextlib import closing
from pathlib import Path
from contextvars import ContextVar

session=ContextVar('request',default=None)
LOCAL=Path(__file__).resolve().parent/'.runtime.sqlite'
PREFIX='bmw:v3:'
TTL=86400

def begin(env):
    hosted=bool(os.getenv('VERCEL'))
    ip=env.get('HTTP_X_FORWARDED_FOR','').split(',')[0].strip() if hosted else env.get('REMOTE_ADDR','local')
    secret=os.getenv('RATE_LIMIT_SECRET','')
    visitor=hmac.new(secret.encode(),(ip or 'unknown').encode(),'sha256').hexdigest()
    return session.set(dict(visitor=visitor,request=uuid.uuid4().hex,hosted=hosted,cache=False,reason='',charged=False))

def redis_config():
    url=os.getenv('UPSTASH_REDIS_REST_URL') or os.getenv('KV_REST_API_URL','')
    token=os.getenv('UPSTASH_REDIS_REST_TOKEN') or os.getenv('KV_REST_API_TOKEN')
    return url.rstrip('/'),token

def remote(*cmd):
    url,token=redis_config()
    if not token or not re.fullmatch(r'https://[a-zA-Z0-9.-]+\.upstash\.io',url) or not os.getenv('RATE_LIMIT_SECRET'):
        raise OSError('Shared quota not configured')
    req=urllib.request.Request(url,json.dumps(cmd).encode(),{'Authorization':'Bearer '+token,'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=2) as resp:
        result=json.load(resp)
    if 'result' not in result or result.get('error'):raise OSError('Shared quota unavailable')
    return result['result']

# One atomic operation across all warm processes and regions. Time windows roll.
LUA="""
local now=tonumber(ARGV[1])
local function trim(key,seconds)
 redis.call('ZREMRANGEBYSCORE',key,'-inf',now-seconds)
 return redis.call('ZCARD',key)
end
if redis.call('EXISTS',KEYS[5])==1 then return 'provider' end
if trim(KEYS[1],60)>=8 then return 'minute' end
if trim(KEYS[2],86400)>=80 then return 'day' end
if trim(KEYS[3],86400)>=5 and not redis.call('ZSCORE',KEYS[3],ARGV[2]) then return 'visitor' end
if not redis.call('SET',KEYS[4],'1','NX','EX',15) then return 'busy' end
redis.call('ZADD',KEYS[1],now,ARGV[3])
redis.call('ZADD',KEYS[2],now,ARGV[3])
redis.call('ZADD',KEYS[3],now,ARGV[2])
for i=1,3 do redis.call('EXPIRE',KEYS[i],86410) end
return 'ok'
"""

def local(op,key,ctx,value=None):
    now=time.time()
    with closing(sqlite3.connect(LOCAL,timeout=2)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS cache(k TEXT PRIMARY KEY,v TEXT,expiry REAL)')
        db.execute('CREATE TABLE IF NOT EXISTS events(t REAL,visitor TEXT,r TEXT)')
        db.execute('DELETE FROM cache WHERE expiry<=?',(now,))
        db.execute('DELETE FROM events WHERE t<=?',(now-TTL,))
        if op=='get':
            row=db.execute('SELECT v FROM cache WHERE k=?',(key,)).fetchone()
            return row[0] if row else None
        if op=='set':
            db.execute('INSERT OR REPLACE INTO cache VALUES(?,?,?)',(key,value,now+TTL))
            return
        if db.execute("SELECT 1 FROM cache WHERE k='pause'").fetchone():return 'provider'
        if db.execute('SELECT count(*) FROM events WHERE t>?',(now-60,)).fetchone()[0]>=8:return 'minute'
        if db.execute('SELECT count(*) FROM events').fetchone()[0]>=80:return 'day'
        count=db.execute('SELECT count(distinct r) FROM events WHERE visitor=? AND r<>?',(ctx['visitor'],ctx['request'])).fetchone()[0]
        if count>=5:return 'visitor'
        if db.execute('SELECT 1 FROM cache WHERE k=?',(key,)).fetchone():return 'busy'
        db.execute('INSERT INTO cache VALUES(?,NULL,?)',(key,now+15))
        db.execute('INSERT INTO events VALUES(?,?,?)',(now,ctx['visitor'],ctx['request']))
        return 'ok'

def pause():
    ctx=session.get()
    if not ctx:return
    if ctx['hosted']:remote('SET',PREFIX+'pause','1','EX',60)
    else:
        with closing(sqlite3.connect(LOCAL)) as db,db:
            db.execute("INSERT OR REPLACE INTO cache VALUES('pause',1,?)",(time.time()+60,))

# Shared between preview and production. Count AI requests including cache hits.
REDIS_DAILY=1000
blocked_day=None
ADMIT="""
local n=redis.call('INCR',KEYS[1])
if n==1 then redis.call('EXPIRE',KEYS[1],90000) end
return n
"""

def admit(ctx):
    global blocked_day
    if not ctx['hosted'] or ctx.get('admitted'):
        return
    day=int(time.time()//86400)
    if blocked_day!=day:
        count=remote('EVAL',ADMIT,1,PREFIX+'admit:'+str(day))
        if type(count) is not int or count<1:
            raise OSError('Invalid quota response')
        if count<=REDIS_DAILY:
            ctx['admitted']=True
            return
        blocked_day=day
    ctx['reason']='redis'
    raise OSError('Daily AI request limit')

def guarded(fn,model,system,user):
    ctx=session.get()
    if ctx is None:raise OSError('Missing request context')
    key=PREFIX+'cache:'+hashlib.sha256(json.dumps([model,system,user]).encode()).hexdigest()
    try:
        admit(ctx)
        hit=remote('GET',key) if ctx['hosted'] else local('get',key,ctx)
        if hit:
            ctx['cache']=True
            return json.loads(hit)
        if not os.getenv('GROQ_API_KEY'):
            ctx['reason']='offline'
            raise OSError()
        if ctx['hosted']:
            reason=remote('EVAL',LUA,5,PREFIX+'minute',PREFIX+'day',PREFIX+ctx['visitor'],key+':lock',PREFIX+'pause',str(time.time()),ctx['request'],uuid.uuid4().hex)
        else:reason=local('reserve',key,ctx)
        if reason!='ok':
            ctx['reason']=reason or 'store'
            raise OSError()
        ctx['charged']=True
    except (OSError,ValueError,sqlite3.Error,TypeError,KeyError):
        ctx['reason']=ctx['reason'] or 'store'
        raise OSError('AI paused') from None
    try:
        result=fn(system,user)
    except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError) as exc:
        ctx['reason']='provider'
        if getattr(exc,'code',0)==429:
            try:pause()
            except (OSError,sqlite3.Error,ValueError):pass
        raise OSError('Provider unavailable') from None
    try:
        value=json.dumps(result)
        if ctx['hosted']:remote('SET',key,value,'EX',TTL)
        else:local('set',key,ctx,value)
    except (OSError,ValueError,sqlite3.Error):pass
    return result
