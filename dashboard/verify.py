"""Offline acceptance checks against independently authored SQL. --live enables Groq."""
import json,sqlite3,sys,io,os
from unittest.mock import patch
from api.query import app
import server
db=sqlite3.connect('file:bmw.db?mode=ro',uri=True)
cases=[
("Top 3 diesel models by average mpg under 20k","model,round(avg(mpg),2) from inventory where price<20000 and fuelType='Diesel' group by model order by avg(mpg) desc,model limit 3"),
("Average price before 2020","round(avg(price)) from inventory where year<=2019"),
("Count cars between 2017 and 2019","count(*) from inventory where year in (2017,2018,2019)"),
("Average price for X5 with under 50000 miles","round(avg(price)) from inventory where mileage<50000 and model='X5'"),
("Which five models have the highest average MPG?","model,round(avg(mpg),2) from inventory group by model order by avg(mpg) desc,model limit 5"),
("Bottom 4 models by average price from 2016 to 2019 with at least 100 listings","model,round(avg(price)) from inventory where year>=2016 and year<=2019 group by model having count(*)>99 order by avg(price),model limit 4"),
("Top 5 automatic models by listings since 2018","model,count(*) from inventory where year>=2018 and transmission='Automatic' group by model order by 2 desc,model limit 5"),
("How many automatic diesel X5 in 2019 under £40k and under 30k miles?","count(*) from inventory where price<40000 and year=2019 and mileage<30000 and model='X5' and fuelType='Diesel' and transmission='Automatic'"),
("Maximum mileage for manual 3 Series","max(mileage) from inventory where transmission='Manual' and model='3 Series'"),
("Minimum price for hybrid cars by year","year,min(price) from inventory where fuelType='Hybrid' group by year order by 2 desc,1"),
("Average tax for petrol cars after 2015 by transmission","transmission,round(avg(tax),2) from inventory where year>=2016 and fuelType='Petrol' group by transmission order by avg(tax) desc,1"),
("Count cars between £15,000 and £20,000 by fuel type","fuelType,count(*) from inventory where price>=15000 and price<=20000 group by fuelType order by 2 desc,1"),
("Average price for i3 in 1996","avg(price) from inventory where year=1996 and model='i3'"),
("How many cars at most £20k","count(*) from inventory where price<=20000"),
("Count cars with at least 60 mpg","count(*) from inventory where mpg>=60"),
("Count semi-automatic vehicles in 2018","count(*) from inventory where year=2018 and transmission='Semi-Auto'"),
("Count electric cars after 2020","count(*) from inventory where fuelType='Electric' and year>2020")]
def request(obj,**extra):
    body=json.dumps(obj).encode()
    e=dict(PATH_INFO='/api/query',REQUEST_METHOD='POST',CONTENT_TYPE='application/json',CONTENT_LENGTH=str(len(body)))
    e['wsgi.input']=io.BytesIO(body)
    e.update(extra)
    status=[]
    out=app(e,lambda code,h:status.append(int(code[:3])))
    return status[0],json.loads(out[0])
def compare(q,sql):
    status,d=request(dict(query=q))
    expected=[list(r) for r in db.execute('select '+sql)]
    assert status==200 and d['rows']==expected,(q,status,d.get('rows',[])[:3],expected[:3])
    if '--live' in sys.argv:print(q,d['mode'],d['ai'],d['insight'])
if '--live' in sys.argv:
    for i in (0,5,7):compare(*cases[i])
    compare('Give me the number of petrol listings',"count(*) from inventory where fuelType='Petrol'")
    sys.exit()
with patch.object(server,'groq',side_effect=OSError()):
    for case in cases:compare(*case)
    print(len(cases),'SQL comparisons passed')
    bad=['Top 25 models by average mpg','Count petrol or diesel cars','Count cars between 2019 and 2016','Average price under 20k under 25k','Count cars; drop table inventory','Average price of Audi','Median mileage by model','Percentage of diesel cars','Average price and mileage','Count cars in 2018 in 2019','Count cars with over £5 miles']
    for q in bad:assert request(dict(query=q))[0]==422,q
    assert request(dict(query='Give me the number of petrol listings'))[1]['rows']==[[3417]]
    assert request(dict(query='What do cars cost?'))[0]==503
    assert request({},REQUEST_METHOD='GET')[0]==405
    assert request({},HTTP_ORIGIN='https://other.invalid',HTTP_HOST='demo.local')[0]==403
    assert request({},CONTENT_TYPE='text/plain')[0]==415
    assert request({'query':'a'*5000})[0]==413
    assert request({'query':'Count cars','preset':'Transmission mix'})[0]==422
    with patch.dict(os.environ,VERCEL='1'):
        # SQL remains available even without shared AI credentials.
        for i in range(5):assert request({'query':'Count cars'})[0]==200
        assert request({'query':'Count cars'})[0]==200
        assert request({'preset':'Transmission mix'})[0]==200
    print(len(bad),'rejections, provider outage, HTTP and offline fallback checks passed')
