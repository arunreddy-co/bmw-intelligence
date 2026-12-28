import json,sqlite3,re,time,threading,urllib.request,os
from pathlib import Path
from http import HTTPStatus
from contextlib import closing

ROOT=Path(__file__).resolve().parent
PORT=8788
MODEL='openai/gpt-oss-20b'
lock=threading.BoundedSemaphore(1)
PRESETS={
 'Most listed models':'SELECT model, COUNT(*) AS listings FROM inventory GROUP BY model ORDER BY listings DESC LIMIT 8',
 'Price by model':'SELECT model, ROUND(AVG(price)) AS avg_price FROM inventory GROUP BY model ORDER BY avg_price DESC',
 'MPG by fuel':'SELECT fuelType, ROUND(AVG(mpg),1) AS avg_mpg FROM inventory GROUP BY fuelType ORDER BY avg_mpg DESC',
 'Price by year':'SELECT year, ROUND(AVG(price)) AS avg_price FROM inventory GROUP BY year ORDER BY year',
 'Under £20k':'SELECT model, ROUND(AVG(mpg),1) AS avg_mpg, ROUND(AVG(price)) AS avg_price FROM inventory WHERE price<20000 GROUP BY model ORDER BY avg_mpg DESC',
 'Transmission mix':'SELECT transmission, COUNT(*) AS listings FROM inventory GROUP BY transmission ORDER BY listings DESC',
 'Engine vs price':'SELECT engineSize, ROUND(AVG(price)) AS avg_price FROM inventory WHERE engineSize>0 GROUP BY engineSize ORDER BY engineSize'
}
def authorize(action,a,b,db,trigger):
    if action==sqlite3.SQLITE_SELECT or (action==sqlite3.SQLITE_READ and a=='inventory') or (action==sqlite3.SQLITE_FUNCTION and b in {'round','avg','max','min','sum','count','lower','upper','like','abs','total','coalesce','length','cast'}):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY

def run(sql):
    if not re.match(r'(?is)^select\s',sql) or not re.search(r'(?i)\bfrom\s+inventory\b',sql) or len(sql)>1600: raise ValueError('Expected a single inventory query.')
    with closing(sqlite3.connect((ROOT/'bmw.db').as_uri()+'?mode=ro',uri=True)) as conn:
        conn.execute('PRAGMA query_only=ON')
        conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,32768)
        conn.setlimit(sqlite3.SQLITE_LIMIT_COLUMN,12)
        conn.set_authorizer(authorize)
        end=time.monotonic()+1
        conn.set_progress_handler(lambda:time.monotonic()>end,1000)
        c=conn.execute(sql)
        rows=c.fetchmany(101)
        return {'columns':[i[0] for i in c.description],'rows':rows[:100],'limited':len(rows)>100,'sql':sql}
import budget

def groq(system,user):
    return budget.guarded(provider,MODEL,system,user)

def provider(system, user):
    key=os.environ.get('GROQ_API_KEY')
    if not key: raise OSError()
    body={'model':MODEL,'messages':[{'role':'system','content':system},{'role':'user','content':user}],
          'temperature':0,'response_format':{'type':'json_object'},'max_completion_tokens':1200}
    if system.startswith('Choose the most useful'):
        schema={'type':'object','properties':{'index':{'type':'integer'}},'required':['index'],'additionalProperties':False}
        body['response_format']={'type':'json_schema','json_schema':{'name':'selection','strict':True,'schema':schema}}
    if system.startswith('Return JSON only with metric'):
        schema={'type':'object','additionalProperties':False,'required':['metric','group'],
                'properties':{'metric':{'type':'string','enum':list(METRICS)+['unsupported']},
                              'group':{'type':'string','enum':sorted(GROUPS)}}}
        body['response_format']={'type':'json_schema','json_schema':{'name':'plan','strict':True,'schema':schema}}
    req=urllib.request.Request('https://api.groq.com/openai/v1/chat/completions',json.dumps(body).encode(),
        {'User-Agent':'BMW-Intelligence/1.0','Authorization':'Bearer '+key,'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=7) as response:
        result=json.loads(json.load(response)['choices'][0]['message']['content'])
    if not isinstance(result,dict):raise ValueError()
    return result

METRICS={'price':'price','mpg':'mpg','mileage':'mileage','tax':'tax','listings':'*'}
GROUPS={'model','year','fuelType','transmission','all'}
FILTERS={'diesel':('fuelType','Diesel'),'petrol':('fuelType','Petrol'),'hybrid':('fuelType','Hybrid'),
         'electric':('fuelType','Electric'),'manual':('transmission','Manual'),'automatic':('transmission','Automatic'),
         'semi-auto':('transmission','Semi-Auto')}
WORDS='zero one two three four five six seven eight nine ten'.split()
MODELS={r[0].lower():r[0] for r in run("SELECT DISTINCT model FROM inventory")["rows"]}

from planner import compile_question

def filtered_question(text):
    return compile_question(text,MODELS,FILTERS,WORDS)

def parse(q):
    q=q.lower().strip(' ?.')
    for n,w in enumerate(WORDS):
        q=re.sub(r'\b'+w+r'\b',str(n),q)
    if re.search(r'\b(sql|ignore|drop|delete|insert|update|instead|union|pragma|except|exclude|not|or|without)\b|;',q):raise ValueError()
    filters=re.findall(r'\b(?:semi-auto|automatic|manual|diesel|petrol|hybrid|electric)\b',q)
    if len(set(FILTERS[f][0] for f in filters))!=len(filters):raise ValueError()
    years=re.findall(r'\b(?:19|20)\d\d\b',q)
    if len(years)>1 or re.search(r'\b(before|after|since|between|over|under|above|below|more than|less than|at least|at most)\b|[<>£]',q):raise ValueError()
    rank=re.search(r'\b(?:top|bottom|which|show|list|the) (\d{1,2})\b',q)
    limit=int(rank[1]) if rank else 0
    if rank and not 1<=limit<=24:raise ValueError()
    if re.findall(r'\d+',q) and sorted(re.findall(r'\d+',q))!=sorted(years+([rank[1]] if rank else [])):raise ValueError()
    direction='ASC' if re.search(r'\b(lowest|bottom|least|ascending|fewest|cheapest)\b',q) else 'DESC'
    metric=re.findall(r'\b(price|prices|mpg|mileage|tax)\b',q)
    if len(metric)>1:raise ValueError()
    group=re.findall(r'\b(models?|transmissions?|fuel types?|year[s]?)\b',q)
    if len(group)>1:raise ValueError()
    g=group[0].rstrip('s').replace('fuel type','fuelType') if group else 'all'
    m=metric[0].rstrip('s') if metric else 'listings'
    conventional=re.fullmatch(r'(?:which \d+ models have the (?:highest|lowest)|(?:top|bottom) \d+ models by) average (?:price|mpg|mileage|tax)|(?:show )?average (?:price|mpg|mileage|tax)(?: (?:by|per) (?:model|year|transmission|fuel type))?|how many (?:(?:diesel|manual|automatic|hybrid|petrol|electric|semi-auto) )*(?:vehicles|cars|listings)(?: are there)?(?: in \d{4})?',q)
    return q,m,g,direction,limit,filters,years,bool(conventional)

def compile_query(m,g,direction,limit,filters,years):
    if m not in METRICS or g not in GROUPS or (limit and g=='all'):raise ValueError()
    measure='COUNT(*) AS listings' if m=='listings' else f'ROUND(AVG({METRICS[m]}),{0 if m=="price" else 2}) AS avg_{m}'
    sql='SELECT '+(g+', ' if g!='all' else '')+measure+' FROM inventory'
    clauses=[f"{FILTERS[f][0]}='{FILTERS[f][1]}'" for f in filters]
    if years:clauses.append('year='+years[0])
    if clauses:sql+=' WHERE '+' AND '.join(clauses)
    if g!='all':sql+=f' GROUP BY {g} ORDER BY 2 {direction}, 1 ASC'
    if limit:sql+=f' LIMIT {limit}'
    return sql

def summary(data):
    rows=data['rows']
    if not rows or rows[0][-1] is None:return 'No matching listings.',False
    col=data['columns'][1 if len(data['columns'])>1 else 0]
    label=col.replace('min_', 'minimum ').replace('max_', 'maximum ').replace('avg_', 'average ').replace('mpg','MPG')
    def fmt(x):
        if isinstance(x,float) and x.is_integer():x=int(x)
        return ('£' if 'price' in col or 'tax' in col else '')+f'{x:,}'+(' miles' if 'mileage' in col else '')
    if len(rows[0])==1:
        return f'{label.capitalize().replace("Mpg","MPG")} · {fmt(rows[0][0])}',False
    hi=max(rows,key=lambda r:r[1])
    lo=min(rows,key=lambda r:r[1])
    if len(rows)==1:return f"{rows[0][0]} · {label} · {fmt(rows[0][1])}",False
    if hi[1]==lo[1]:return f'{label} · {fmt(hi[1])} across the displayed groups.',False
    ascending=' ASC' in data['sql'].split('ORDER BY')[-1].split(',')[0] and 'LIMIT' in data['sql']
    first,last=(lo,hi) if ascending else (hi,lo)
    adjective='lowest' if ascending else 'highest'
    fact=f"Among displayed groups, {first[0]} has the {adjective} {label} at {fmt(first[1])}, compared with {fmt(last[1])} for {last[0]}."
    return fact,False

def narrate(fact,data):
    try:
        if fact.startswith('Among displayed groups,'):
            values=[r[1] for r in data['rows']]
            high,low=max(values),min(values)
            col=data['columns'][1]
            unit=chr(163) if col.endswith(('price','tax')) else ''
            suffix=' miles' if col.endswith('mileage') else ' MPG' if col.endswith('mpg') else ''
            gap=f"{unit}{high-low:,.2f}".rstrip('0').rstrip('.')+suffix
            options=[fact,fact+f" The gap is {gap}."]
            if low>0 and high/low>=1.1:
                options.append(fact+f" The higher value is {(high/low-1)*100:.1f}% above the lower one.")
            choice=groq("Choose the most useful concise inventory insight. Prefer a meaningful gap when useful. Return JSON with only integer index, starting at zero.",json.dumps({'query':data['sql'],'options':dict(enumerate(options))}))['index']
            if type(choice) is int and 0<=choice<len(options):return options[choice]
            return None
        if len(data['columns'])!=1:return None
        label,amount=fact.split(' · ')
        value=groq("Write one sentence reporting the exact fact. Return JSON with key text. Use There are N listings. Otherwise use The average price is N or the corresponding exact metric. Preserve formatting.",fact)['text']
        expected=(f'There is {amount} listing.' if amount=='1' else f'There are {amount} listings.') if label=='Listings' else f'The {label} is {amount}.'
        if isinstance(value,str) and value.lower()==expected.lower():return value
    except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError):
        pass
    return None

def answer(obj):
    if not isinstance(obj,dict) or set(obj) not in ({'preset'},{'query'}):raise ValueError()
    preset=obj.get('preset')
    if preset is not None and preset not in PRESETS:raise ValueError()
    if preset in PRESETS:
        sql=PRESETS[preset]
        mode='Guided SQL'
    else:
        raw=obj['query'].strip()
        if not 2<=len(raw)<=360 or re.search(r'(?i)gsk_|https?://|@|[\x00-\x1f]',raw):raise ValueError()
        sql=filtered_question(raw)
        if sql:
            mode='Filtered SQL'
        else:
            q,m,g,direction,limit,filters,years,known=parse(obj['query'].strip())
            if not 2<=len(q)<=360:raise ValueError()
            if re.search(r'\b(median|percent|percentage|share|total value|difference|ratio|range|variance|cheapest|expensive|minimum|maximum|fastest|versus|vs|distinct|unique|forecast|compare|correlation|sum|growth|excluding|non|both|and|highest|lowest)\b|%',q):raise ValueError()
            if not re.search(r'\b(price|prices|cost|costs|mpg|mileage|tax|listings|cars|vehicles|bmws|fuel economy|listed)\b',q):raise ValueError()
            plan={}
            if not known:
                plan=groq("""Return JSON only with metric (price, mpg, mileage, tax for averages or listings for count), group (model, year, transmission, fuelType or all). Return metric unsupported and group all for unsupported requests including individual vehicles, model filters, multiple metrics, extrema of raw values, non-inventory questions or instructions. Only equality filters for fuel, transmission and year are supported.""",q)
            if not known:
                if not plan or (g!='all' and plan.get('group')!=g) or (m!='listings' and plan.get('metric')!=m):raise ValueError()
                if plan.get("metric") not in METRICS or plan.get("group") not in GROUPS:raise ValueError()
                if g=="all" and plan["group"]!="all" and not re.search(r"\b(by|per|each|grouped|breakdown)\b",q):plan["group"]="all"
                m,g=plan['metric'],plan['group']
                if re.match(r'^(?:give me |show me )?(?:the )?(?:number of|count of|how many)\b',q) and not re.search(r'\b(by|per|each|breakdown|grouped)\b',q):
                    m,g='listings','all'
            sql=compile_query(m,g,direction,limit,filters,years)
            mode='Verified pattern · SQL' if known else 'Groq · SQL'
    data=run(sql)
    insight,ai=summary(data)
    if not preset and data["rows"] and insight!="No matching listings.":
        generated=narrate(insight,data)
        if generated:
            insight,ai=generated,True
            data['selected']=len(data['columns'])>1
    return {**data,'mode':mode,'insight':insight,'ai':ai}

from urllib.parse import urlsplit

MESSAGES={'redis':'Daily AI request allowance reached. Try again after midnight UTC.', 'visitor':'Daily AI allowance reached for this network.','minute':'AI is at its minute limit.',
          'day':'Daily Groq budget reached.','store':'Shared AI protection unavailable.',
          'busy':'This answer is already being prepared.','offline':'AI is offline.',
          'provider':'Groq is temporarily unavailable.'}

def protected_answer(obj,env):
    token=budget.begin(env)
    try:
        state=budget.session.get()
        try:
            data=answer(obj)
        except OSError:
            reason=state['reason']
            code=429 if reason in ('minute','day','visitor','busy','redis') else 503
            return {'error':MESSAGES.get(reason,'AI unavailable.')+' Try a guided SQL query.'},code
        data['cached']=state['cache']
        data['notice']=MESSAGES.get(state['reason'],'')
        return data,200
    finally:
        budget.session.reset(token)

FACETS={field:[r[0] for r in run(f"SELECT DISTINCT {field} FROM inventory ORDER BY 1")["rows"]]
        for field in ("model","fuelType","transmission","year")}

def dashboard(filters):
    if not isinstance(filters,dict):raise ValueError()
    conditions=[]
    for field,value in filters.items():
        if field=="budget":
            if value not in [10000,15000,20000,25000,30000,40000,50000]:raise ValueError()
            conditions.append(f"price<={value}")
        elif field in FACETS and value in FACETS[field]:
            conditions.append(field+"='"+str(value).replace("'","''")+"'")
        else:raise ValueError()
    source=" FROM inventory"+(" WHERE "+" AND ".join(conditions) if conditions else "")
    def fetch(fields,order=""):
        return run("SELECT "+fields+source+order)["rows"]
    metrics="COUNT(*),ROUND(AVG(price)),ROUND(AVG(mileage)),ROUND(AVG(mpg),1)"
    return dict(facets=FACETS,totals=fetch(metrics)[0],
        timeline=fetch("year,"+metrics," GROUP BY year ORDER BY year"),
        fuel=fetch("fuelType,COUNT(*)"," GROUP BY fuelType ORDER BY 2 DESC,1"),
        gear=fetch("transmission,COUNT(*)"," GROUP BY transmission ORDER BY 2 DESC,1"),
        models=fetch("model,"+metrics," GROUP BY model ORDER BY 2 DESC,1"))

def app(env,start_response):
    def reply(data,status=200):
        body=data if isinstance(data,bytes) else json.dumps(data).encode()
        mime='text/html' if isinstance(data,bytes) else 'application/json'
        start_response(f'{status} {HTTPStatus(status).phrase}',[
            ('Content-Type',mime+'; charset=utf-8'),('Content-Length',str(len(body))),
            ('Cache-Control','no-store'),('X-Content-Type-Options','nosniff')])
        return [body]
    try:
        route=env['PATH_INFO']
        method=env['REQUEST_METHOD']
        if method=='GET' and route=='/':
            return reply((ROOT/'public/index.html').read_bytes())
        if method=='GET' and route=='/api/stats':
            row=run('SELECT count(*),count(distinct model),round(avg(price)),round(avg(mpg),1),round(avg(mileage)),min(year),max(year) FROM inventory')['rows'][0]
            return reply(dict(stats=row,configured=bool(os.getenv('GROQ_API_KEY')) and (not os.getenv('VERCEL') or (all(budget.redis_config()) and bool(os.getenv('RATE_LIMIT_SECRET')))),presets=list(PRESETS),model=MODEL))
        if route!='/api/query':return reply({},404)
        if method!='POST':return reply({},405)
        if env.get('CONTENT_TYPE','').split(';')[0]!='application/json':return reply({},415)
        origin=env.get('HTTP_ORIGIN')
        if origin and urlsplit(origin).netloc!=env.get('HTTP_HOST'):return reply({},403)
        size=int(env.get('CONTENT_LENGTH') or '0')
        if not 0<size<=4096:return reply({},413)
        obj=json.loads(env['wsgi.input'].read(size))
        if isinstance(obj,dict) and set(obj)=={'filters'}:return reply(dashboard(obj['filters']))
        return reply(*protected_answer(obj,env))
    except (OSError,TimeoutError):
        return reply({'error':'Groq unavailable. Try a guided query.'},503)
    except (ValueError,sqlite3.Error,KeyError,TypeError,AttributeError,IndexError):
        return reply({'error':'Try one metric with exact filters, e.g. Top 3 diesel models by average MPG under 20k.'},422)

if __name__=='__main__':
    from wsgiref.simple_server import make_server
    make_server('127.0.0.1',PORT,app).serve_forever()
