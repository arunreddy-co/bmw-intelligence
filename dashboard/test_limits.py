"""Offline regression tests. Optional --redis uses fakeredis[lua] only."""
import sys,os,sqlite3,tempfile,time,json,io,urllib.error
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import server,budget

cases=[
 ('What is the average price of an X5?', "round(avg(price)) from inventory where model='X5'"),
 ('Show me the average price for the X5', "round(avg(price)) from inventory where model='X5'"),
 ('How many cars have fewer than 50,000 miles?', 'count(*) from inventory where mileage<50000'),
 ('How many vehicles are priced below £20,000?', 'count(*) from inventory where price<20000'),
 ('What is the average price of the 3 Series?', "round(avg(price)) from inventory where model='3 Series'"),
 ('How many diesel cars are there under £20k?', "count(*) from inventory where price<20000 and fuelType='Diesel'"),
 ('How many diesel cars are there at most £20k?', "count(*) from inventory where price<=20000 and fuelType='Diesel'"),
 ('How much do diesel cars cost on average by transmission?', "transmission,round(avg(price)) from inventory where fuelType='Diesel' group by transmission order by avg(price) desc"),
 ('What do petrol cars cost on average?', "round(avg(price)) from inventory where fuelType='Petrol'")]
db=sqlite3.connect('file:bmw.db?mode=ro',uri=True)
with patch.object(server,'groq',side_effect=OSError()):
 for q,ref in cases:
    assert server.answer(dict(query=q))['rows']==db.execute('select '+ref).fetchall(),q
 assert len(server.answer(dict(preset='Price by year'))['rows'])==25
print('9 phrasing and boundary checks, 25-year coverage passed')

def once(user,i,double=False):
    budget.begin({'REMOTE_ADDR':str(user),'HTTP_X_FORWARDED_FOR':str(user)})
    def send(n):
        return budget.guarded(lambda *_:{'index':1},'demo','demo',str(n))
    try:
        send(i)
        if double:send('next'+str(i))
        return 'cached' if budget.session.get()['cache'] else 'ok'
    except OSError:return budget.session.get()['reason']

def suite(reset,name):
    reset()
    assert once(1,1,True)=='ok'
    assert once(1,1,True)=='cached'
    assert all(once(1,i)=='ok' for i in range(2,6))
    assert once(1,6)=='visitor'
    assert once(2,6)=='ok' and once(2,7)=='ok'
    assert once(3,8)=='minute'
    assert once(1,1)=='cached'
    reset()
    with ThreadPoolExecutor(12) as pool:
        out=list(pool.map(lambda i:once(i,i),range(16)))
    assert out.count('ok')==8 and out.count('minute')==8,out
    reset()
    start=time.time()
    for i in range(80):
        with patch('budget.time.time',return_value=start+i*65):
            assert once(i,i)=='ok',i
    with patch('budget.time.time',return_value=start+5300):
        assert once(81,81)=='day'
    with patch('budget.time.time',return_value=start+86500):
        assert once(81,81)=='ok'
    reset()
    with patch.object(server,'provider',side_effect=urllib.error.HTTPError('demo',429,'limit',{},None)) as provider:
        for q in ['Count cars','Count diesel cars']:
            d,status=server.protected_answer({'query':q},{})
            assert status==200 and d['notice'] and not d['ai']
        assert provider.call_count==1
    print(name,'cache, two-call accounting, visitor, minute, concurrent, daily, reset and 429 cooldown passed')

with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'GROQ_API_KEY':'test','VERCEL':''}):
    budget.LOCAL=Path(folder)/'test.sqlite'
    suite(lambda:budget.LOCAL.unlink(missing_ok=True),'SQLite')
    os.environ['VERCEL']='1'
    with patch.dict(os.environ,{'UPSTASH_REDIS_REST_TOKEN':''}),patch.object(server,'provider') as provider:
        d,status=server.protected_answer({'query':'Count cars'},{})
        assert d['notice'] and status==200 and not provider.called
    if '--redis' in sys.argv:
        import fakeredis
        store=fakeredis.FakeRedis(decode_responses=True)
        with patch.object(budget,'remote',side_effect=store.execute_command):
            suite(store.flushall,'Redis Lua')
            store.flushall()
            with patch.object(budget,'REDIS_DAILY',2),patch.object(budget,'blocked_day',None):
                assert once(10,1,True)=='ok'
                assert once(10,1,True)=='cached'
                assert once(11,2)=='redis'
                budget.blocked_day=None
                assert once(11,2)=='redis'
                with patch.object(budget,'remote',side_effect=AssertionError('unexpected Redis call')):
                    assert once(11,3)=='redis'
                    assert server.protected_answer({'query':'Count cars'},{})[0]['rows']==[(10781,)]
                    assert server.protected_answer({'preset':'Transmission mix'},{})[1]==200
                with patch('budget.time.time',return_value=time.time()+86401):
                    assert once(12,4)=='ok'
            print('Shared Redis budget, cache hits, fresh instance, SQL fallback and UTC reset passed')
