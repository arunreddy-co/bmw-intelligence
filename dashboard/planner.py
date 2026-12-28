"""Compile bounded inventory queries. Never execute model-provided SQL."""
import re

def compile_question(raw, models, filters, words):
    q=' '.join(raw.lower().strip(' ?.').split())
    q=re.sub(r"^(?:please |can you |could you )+",'',q)
    q=re.sub(r"^(?:show me |tell me |give me |what is |what's )(?:the )?",'',q)
    q=re.sub(r"^the ","",q)
    q=re.sub(r"\b(?:the|an|a)\b"," ",q)
    q=re.sub(r'\b(?:mean|avg)\b','average',q)
    q=re.sub(r'\b(?:fewer than|less than|cheaper than)\b','under',q)
    q=re.sub(r'\b(?:priced|costing|have|having|that cost|that are)\b',' ',q)
    q=' '.join(q.split())
    q=re.sub(r'\b(?:are|is) (?=under|over|below|above|between|at least|at most)','',q)
    q=re.sub(r'\b(?:miles on the clock|miles on clock)\b','miles',q)
    q=re.sub(r'\b([0-9,]+k?) mileage\b',r'\1 miles',q)
    q=re.sub(r'\b(?:fuel efficiency|fuel economy)\b','mpg',q)
    q=' '.join(q.split())
    q=re.sub(r'^(?:what do|how much do) (.+?) cost on average(.*)$',r'average price for \1\2',q)
    q=re.sub(r'^how many (.+?) are there (.+)$',r'count \1 \2',q)
    q=re.sub(r'\bsemi[ -]automatic\b','semi-auto',q)
    q=re.sub(r'^(?:what is the |what.s the |show (?:the )?)','',q)
    q=re.sub(r'^(?:(?:give|show) me )?(?:the )?number of ', 'count ',q)
    for i,w in enumerate(words):
        q=re.sub(r'\b'+w+r'\b',str(i),q)
    q=re.sub(r'^which (\d+) models (highest|lowest) average ',lambda m:('top' if m[2]=='highest' else 'bottom')+' '+m[1]+' models by average ',q)
    rank=re.fullmatch(r'(top|bottom) (\d+) (.*?)\bmodels by (average (?:price|tax|mileage|mpg)|listings)(.*)',q)
    limit=None
    direction='DESC'
    group=None
    if rank:
        limit=int(rank[2])
        if not 1<=limit<=24:raise ValueError()
        direction='ASC' if rank[1]=='bottom' else 'DESC'
        group='model'
        q=('count cars' if rank[4]=='listings' else rank[4])+' '+rank[3]+rank[5]
    start=re.match(r'^(how many|count|(?:average|minimum|maximum) (?:price|mileage|mpg|tax))\b',q)
    if not start:return None
    tail=q[start.end():].strip()
    measure='COUNT(*)'
    alias='listings'
    if start[1] not in ('how many','count'):
        op,field=start[1].split()
        fn={'average':'avg','maximum':'max','minimum':'min'}[op]
        measure=f'{fn.upper()}({field})'
        alias=fn+'_'+field
    elif not tail:raise ValueError()
    sample=None
    match=re.search(r'\b(?:with )?at least (\d+) listings$',tail)
    if match:
        sample=int(match[1])
        if not 1<=sample<=100000:raise ValueError()
        tail=tail[:match.start()].strip()
    match=re.search(r'\b(?:by|per) (model|year|transmission|fuel type)$',tail)
    if match:
        if group:raise ValueError()
        group=match[1].replace('fuel type','fuelType')
        tail=tail[:match.start()].strip()
    if sample and not group:raise ValueError()
    clauses={}
    def add(field,expr):
        if field in clauses:raise ValueError()
        clauses[field]=field+expr
    number=r'(?:\d{1,3}(?:,\d{3})+|\d+)k?'
    def amount(x):
        v=int(x.rstrip('k').replace(',',''))*(1000 if x.endswith('k') else 1)
        if v>10000000:raise ValueError()
        return v
    while tail:
        tail=tail.strip()
        yr=re.match(r'(?:between|from) ((?:19|20)\d\d) (?:and|to) ((?:19|20)\d\d)\b',tail)
        single=re.match(r'(?:(in|from|before|after|since) )?((?:19|20)\d\d)\b',tail)
        money=re.match(r'between £?('+number+r') and £?('+number+r')\b',tail)
        bound=re.match(r'(under|below|less than|over|above|more than|at most|at least) *(£?)('+number+r')( miles| mpg)?\b',tail)
        if bound and not bound[2] and not bound[4] and re.fullmatch(r'(19|20)\d\d',bound[3]):raise ValueError()
        if yr:
            if yr[1]>yr[2]:raise ValueError()
            add('year',f' BETWEEN {yr[1]} AND {yr[2]}')
            tail=tail[yr.end():]
        elif single:
            add('year',{'before':'<','after':'>','since':'>='}.get(single[1],'=')+single[2])
            tail=tail[single.end():]
        elif money:
            lo,hi=map(amount,money.groups())
            if lo>hi:raise ValueError()
            add('price',f' BETWEEN {lo} AND {hi}')
            tail=tail[money.end():]
        elif bound:
            if bound[2] and bound[4]:raise ValueError()
            field={' miles':'mileage',' mpg':'mpg',None:'price'}[bound[4]]
            op={'under':'<','below':'<','less than':'<','above':'>','over':'>','more than':'>','at most':'<=','at least':'>='}[bound[1]]
            add(field,op+str(amount(bound[3])))
            tail=tail[bound.end():]
        else:
            key=next((k for k in [*models,*filters,'cars','vehicles','listings','bmw','bmws','for','of','are there','with','and'] if tail==k or tail.startswith(k+' ')),None)
            if not key or (key in ('and','with','for','of') and tail==key):raise ValueError()
            if key in models:add('model',"='"+models[key].replace("'","''")+"'")
            if key in filters:add(filters[key][0],"='"+filters[key][1]+"'")
            tail=tail[len(key):]
        tail=tail.strip()
    display=f'ROUND({measure},{0 if alias=="avg_price" else 2})' if alias.startswith('avg') else measure
    sql='SELECT '+(group+', ' if group else '')+display+' AS '+alias+' FROM inventory'
    if clauses:sql+=' WHERE '+' AND '.join(clauses.values())
    if group:
        sql+=' GROUP BY '+group
        if sample:sql+=' HAVING COUNT(*) >= '+str(sample)
        sql+=f' ORDER BY {measure} {direction}, 1 ASC'
        if limit:sql+=' LIMIT '+str(limit)
    return sql
