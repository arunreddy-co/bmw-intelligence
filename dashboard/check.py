import json, sqlite3, urllib.request
import server,sys
from unittest.mock import patch

def ask(question):
    if "--live" not in sys.argv:
        with patch.object(server,"groq",side_effect=OSError()):
            return [list(row) for row in server.answer(dict(query=question))["rows"]]
    req = urllib.request.Request("http://127.0.0.1:8788/api/query",
        json.dumps({"query":question}).encode(), {"Content-Type":"application/json"})
    with urllib.request.urlopen(req, timeout=110) as response:
        return json.load(response)["rows"]

for title, sql in server.PRESETS.items():
    assert server.run(sql)["rows"], title
for sql in ["DELETE FROM inventory", "SELECT * FROM sqlite_master", "DROP TABLE inventory"]:
    try:
        server.run(sql)
    except (sqlite3.Error, ValueError):
        continue
    raise AssertionError(sql)
print("Seven presets and three SQL restrictions passed")
with sqlite3.connect("file:bmw.db?mode=ro", uri=True) as db:
    for question, reference in [
        ("Which five models have the highest average MPG?", "SELECT model,round(avg(mpg),2) FROM inventory GROUP BY model ORDER BY 2 DESC LIMIT 5"),
        ("How many diesel vehicles are there?", "SELECT count(*) FROM inventory WHERE fuelType='Diesel'"),
        ("Show average price by transmission","SELECT transmission,round(avg(price)) FROM inventory GROUP BY transmission ORDER BY 2 DESC")]:
        result=ask(question)
        assert result == [list(row) for row in db.execute(reference)], (question,result)
        print("Passed",question)


from unittest.mock import patch
with patch.object(server,'groq',side_effect=OSError()):
    for p in server.PRESETS:assert server.answer({'preset':p})['insight']
    for question in ['Top 30 models by average price','drop table inventory','how many petrol or diesel cars','average price before yesterday','average price between 200 and 100']:
        try:server.answer({'query':question})
        except ValueError:continue
        raise AssertionError(question)
    assert server.answer({'query':'How many diesel vehicles are there?'})['rows']==[(7027,)]
with patch.object(server,'groq',return_value={'text':'There are 7,027 listings.'}):
    assert server.answer({'query':'Give me the number of diesel listings'})['ai']
with patch.object(server,'groq',return_value={'text':'There are 8,000 listings.'}):
    assert not server.answer({'query':'How many diesel vehicles are there?'})['ai']
with patch.object(server,'groq',return_value={'metric':'price; DROP TABLE inventory','group':'all'}):
    try:server.answer({'query':'What do cars cost?'})
    except ValueError:pass
    else:raise AssertionError()
print('Preset insights, invalid inputs, offline path and mocked Groq checks passed')

with sqlite3.connect("file:bmw.db?mode=ro",uri=True) as db:
    for q,ref in [
        ("How many diesel cars under \u00a320k?","count(*) from inventory where price<20000 and fuelType='Diesel'"),
        ("Average price for diesel X5","round(avg(price)) from inventory where model='X5' and fuelType='Diesel'"),
        ("Count manual 3 Series in 2018","count(*) from inventory where model='3 Series' and year=2018 and transmission='Manual'"),
        ("Average price for BMW i3 in 1996","round(avg(price)) from inventory where model='i3' and year=1996"),
        ("Average mpg for automatic cars under 20,000 by model","model,round(avg(mpg),2) from inventory where price<20000 and transmission='Automatic' group by model order by 2 desc,1")]:
        assert ask(q)==[list(r) for r in db.execute("SELECT "+ref)],q
    assert server.answer({'preset':'Under \u00a320k'})['rows']==db.execute("SELECT model,round(avg(mpg),1),round(avg(price)) FROM inventory WHERE price < 20000 GROUP BY model ORDER BY 2 DESC").fetchall()
print('Five filter checks and budget preset passed')
