import sys; sys.path.insert(0,'/Users/dreamondal/workspace/trekking/test/api')
from lib import *
def brief(s):
    if not isinstance(s,dict): return str(s)
    if 'allOf' in s:
        m={}
        for x in s['allOf']:
            if isinstance(x,dict): m.update({k:v for k,v in x.items() if k not in('required','properties')}); m.setdefault('properties',{}).update(x.get('properties',{}))
        s=dict(m, required=sum([x.get('required',[]) for x in s['allOf']],[]))
    t=s.get('type')
    if t=='object' or 'properties' in s:
        req=set(s.get('required',[]))
        return '{'+', '.join(f"{k}{'*' if k in req else ''}:{brief(v)}" for k,v in s.get('properties',{}).items())+'}'
    if t=='array': return '['+brief(s.get('items',{}))+']'
    extra=''
    for k in('enum','minimum','maximum','minLength','maxLength','pattern'):
        if k in s: extra+=f" {k}={s[k]}"
    return str(t)+extra
for svc in BASE:
    d=spec(svc)
    for p,ops in d['paths'].items():
        for m,o in ops.items():
            if m not in('get','post','put','patch','delete'):continue
            print(svc.upper(),m.upper(),p)
            for pr in o.get('parameters',[]):
                pr=resolve_ref(pr,d); print('   param',pr['in'],pr['name'],'*' if pr.get('required') else '',pr.get('schema',{}).get('type'),pr.get('schema',{}).get('enum',''),pr.get('schema',{}).get('maximum',''))
            rs=req_schema(svc,p,m)
            if rs: print('   REQ',brief(rs))
            for st,r in o['responses'].items():
                if st.startswith('2'):
                    s=schema_for(svc,p,m,st)
                    if s: print('   RES',st,brief(s)[:500])
