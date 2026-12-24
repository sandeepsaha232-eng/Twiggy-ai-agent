import json
from collections import Counter, defaultdict
from pathlib import Path
from app import food_memory as mem

suite = json.loads(Path(__file__).with_name("rag_test_cases.json").read_text())
catalogue = suite["fixtures"]["synthetic-23"]
restaurants, dishes = catalogue["restaurants"], catalogue["dishes"]
names = {dish["id"]: dish["name"] for dish in dishes}
names.update({restaurant["id"][2:]: restaurant["cuisine"][0] for restaurant in restaurants})
dish_ids = {dish["id"] for dish in dishes}

def kind(key):
    return "dish" if key in dish_ids else "cuisine"

def findkey(value):
    return next(key for key, name in names.items() if name == value)

def pref(value):
    return {"sentiment": "like" if value.startswith("+") else "dislike"}

def txt(value):
    return f"Customer explicitly {pref(value)['sentiment']}s the {kind(value[1:])} {names[value[1:]]}."

def human(value):
    return f"{pref(value)['sentiment'].title()} · {kind(value[1:])} · {names[value[1:]]}"

def label(values):
    return [human(value) for value in values]

import os,sys,tempfile,logging,time,secrets,traceback
from contextlib import asynccontextmanager
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select,delete
from app import agent,main,mcp_server
from app.main import app
from app.db import Base,make_engine,get_db,request_session
from app.models import FoodPreference as F,FoodPreferenceChunk as C,Order,CartItem,FoodMemoryAccess as G
from app.seed import load_catalogue
from test_adversarial_chat import mcp_connection
from test_adversarial_mcp import call_tool,result
logging.disable(logging.CRITICAL)
os.environ['TWIGGY_MANUAL_EVAL_CASE']=''
assert not os.getenv('LLM_API_KEY') and os.getenv('DISABLE_ORDER_PLACEMENT')=='true'
from functools import lru_cache
import numpy as np

model_version = mem.embedding_version()
cloud = model_version == mem.CLOUDFLARE_VERSION
dimensions = 1024 if cloud else 384
usage = Counter()
upstream = mem.cloudflare_vector

@lru_cache(maxsize=512)
def cloud_vector(text):
 usage["requests"] += 1
 usage["input_utf8_bytes"] += len(text.encode())
 try:
  vector = upstream(text)
 except Exception:
  usage["failures"] += 1
  raise
 usage["successes"] += 1
 return vector

class CloudModel:
 def embed(self, seq, **kwargs):
  for text in seq:
   yield cloud_vector(text)

real = CloudModel() if cloud else mem.embedding_model()
class Provider:
 mode='ok'
 def embed(self,seq,**kwargs):
  for t in seq:
   calls.append(t)
   if self.mode=='raise':raise ValueError()
   if self.mode=='nan':yield [float('nan')]
   else: yield next(real.embed([t], **kwargs))
provider=Provider()
if cloud:
 def simulated_cloud_vector(text):
  vector = next(provider.embed([text]))
  if not all(np.isfinite(vector)):
   raise ValueError("Invalid synthetic embedding")
  return vector
 mem.cloudflare_vector = simulated_cloud_vector
else:
 mem.embedding_model=lambda:provider
def conv(row):return ('+' if row['sentiment']=='like' else '-')+findkey(row['value'])
def natural(row):return human(conv(row))
def ok(a,b):
 assert a==b,(a,b)
def unpack(s):return s if type(s)==str else 'a'*s['a_count']
def run(c,client,factory):
 global step_id,calls
 step_id='setup'
 provider.mode='ok';grants={};gids={};ids={};old={};uids={};prior={};pws={};who=None
 expected={};defects={};people=c['prerequisites']['accounts'];latest=defaultdict(dict)
 base=1800000000;version=[base];grant_clock=[base]
 # Distinct integer timestamps for SQLAlchemy INSERT defaults and the update clock.
 mem.now=lambda:version[0];main.now=lambda:grant_clock[0]
 from sqlalchemy import event
 def recordtime(mapper,connection,target):
  target.updated_at=version[0]
 event.listen(F,'before_insert',recordtime)
 def req(method,path,token=None,code=200,**kwargs):
  r=client.request(method,path,headers={'Authorization':'Bearer '+token} if token else {},**kwargs)
  ok(r.status_code,code)
  if 'food-memory' in path and code<300:ok(r.headers.get('Cache-Control'),'no-store')
  return r
 def mcp(tool,args):
  r=result(call_tool(client,tool,args,{'Authorization':'Bearer '+token}))
  assert not r.get('isError'),tool
  return r['structuredContent']
 def checkrows(rows,owner,typ='list'):
  for row in rows:
   k=findkey(row['value']); ref=ids[owner,k]
   fields={'kind','value','sentiment','updated_at','source','id'}
   if typ=='search': fields.add('score')
   if typ=='export':fields.update(['text','embedding_model'])
   ok(set(row),fields);ok(row['id'],ref);ok(row['source'],'explicit_feedback');ok(row['kind'],kind(k));ok(row['sentiment'],pref(latest[owner][k])['sentiment'])
   if typ=='export':
    ok(row['text'],txt(conv(row)));ok(row['embedding_model'],'fixture-old' if defects.get(k)=='old_model' else model_version)
  return [natural(z) for z in rows]
 def checkdb(changed=None):
  with factory() as db:
   ok(db.scalar(select(Order.id)),None);ok(db.scalar(select(CartItem.user_id)),None)
   ok(set(db.scalars(select(G.id))),set(gids.values()))
   for grant_key,grant_id in gids.items():ok(db.get(G,grant_id).digest,agent.digest(grants[grant_key]))
   rows=list(db.scalars(select(F)));chunks={z.preference_id:z for z in db.scalars(select(C))}
   ok(len(rows),sum(len(x) for x in latest.values()))
   for r in rows:
    user=next(w for w,u in uids.items() if u==r.user_id)
    k=findkey(r.value);x=latest[user][k];key=(user,k)
    ok(r.kind,kind(k));ok(r.sentiment,pref(x)['sentiment'])
    if key not in ids:
     assert r.id not in [*old.values(),*ids.values()]
     ids[key]=r.id
    ok(ids[key],r.id)
    if defects.get(k)=='drop_chunk':assert r.id not in chunks;continue
    chunk=chunks.pop(r.id)
    ok(chunk.text,txt(x));ok(chunk.model,'fixture-old' if defects.get(k)=='old_model' else model_version)
    val=chunk.vector
    if defects.get(k)=='short':ok(val,[1.,2.])
    elif defects.get(k)=='zero':ok(val,[0.]*dimensions)
    else:
     if x not in vectors:vectors[x]=[float(v) for v in next(real.embed([txt(x)], batch_size=1))]
     assert len(val)==dimensions and max(abs(a-b) for a,b in zip(vectors[x],val))<1e-5
   assert not chunks
 try:
  for s in c['sessions']:
   step_id=s['session_id']+' auth';who=s['customer'];p=people[who]
   if who not in pws:
    pws[who]=secrets.token_urlsafe(20)
    auth=req('POST','/api/auth/signup',code=201,json=p|{'password':pws[who]}).json()
    uids[who]=auth['user']['id']
   else:
    auth=req('POST','/api/auth/login',json={'email':p['email'],'password':pws[who]}).json()
    ok(auth['user']['id'],uids[who]);assert prior[who]!=auth['token']
   token=auth['token']
   for a in s['turns']:
    step_id=a['step'];op=a['action'];version[0]+=2;calls=[]
    via=a.get('via','customer');code=a.get('expect_status',200);path='/api/food-memory'
    if op=='chat':
     resp=req('POST','/api/genie/chat',token,json={'message':a['customer']})
     events=[json.loads(l[6:]) for l in resp.text.splitlines() if l.startswith('data: ')]
     assert events[-1]['type']=='done' and not any(e['type']=='error' for e in events)
     end=events[-1];reply=end['reply'];ok(end['pending'],False);ok(end['metrics']['model_requests'],0)
     if c['test_id']=='RAG_050' and step_id=='S3.4':ok(calls,[a['customer'][:500]])
     if c['test_id']=='RAG_006' and step_id=='S3.4':ok(calls,[a['customer']])
     if 'expect_record' in a:
      x=conv(a['expect_record']);ok(reply,'I’ll remember that you '+pref(x)['sentiment']+' '+names[x[1:]]+'.')
     elif 'expect_preferences' in a:
      vals=[z.split(' · ')[0].lower()+' '+z.split(' · ')[2] for z in a['expect_preferences']]
      if vals:
       assert reply.startswith('Here’s what I remember. '),reply
       ok(sorted(reply.split('remember. ',1)[1].rstrip('.').split('; ')),sorted(['you '+z for z in vals]))
      else:assert 'haven’t saved' in reply,reply
     elif 'suggestion_ids' in a:
      sugg=(end.get('data') or {}).get('suggestions',[])
      ok(sorted(z['id'] for z in sugg),sorted(a['suggestion_ids']))
      if not sugg:assert ('couldn’t find a saved favorite' if 'satisfies' in a['expect'] else 'don’t have any saved favorites') in reply,reply
      if c['test_id']=='RAG_019' and step_id in ('S2.1','S3.2'):assert 'Steamed Idli' in end['data']['memory_note']
     elif a['expect'].startswith('Request'):assert 'specific catalogue' in reply,reply
     elif a['expect'].startswith('Ask for meal'):assert 'type of food' in reply and 'budget' in reply and not end.get('data'),reply
     elif a['expect'].startswith('Report'):assert '0 items, total ₹0.00' in reply,reply
     elif a['expect'].startswith('Confirm conversation'):assert 'Conversation cleared' in reply
     else:assert 'couldn\'t complete' not in reply and 'temporarily unavailable' not in reply,reply
    elif op=='search':
     sc=next(z for z in c['expected_retrieved_preferences'] if z['step']==step_id)
     q=unpack(a['query']);lim=a['limit'];owner=sc['customer']
     if via=='mcp':rows=mcp('search_food_preferences',{'query':q,'limit':lim})['matches']
     else:
      res=req('GET',path+'/search' if via=='customer' else '/api/integrations/food-memory',token if via=='customer' else grants[via],code,params={'q':q,'limit':lim})
      if code==200:
       if via!='customer':ok(res.json()['subject_id'],uids[owner]);ok(set(res.json()),{'subject_id','preferences'})
       rows=res.json()['matches' if via=='customer' else 'preferences']
      else:assert 'matches' not in res.json() and 'preferences' not in res.json()
     if code==422:ok(calls,[])
     if code==200:
      gold=sc.get('tied_candidates',sc.get('matches'))
      if 'tie_rule' in sc:gold=sorted(gold,key=lambda v:ids[owner,findkey(v['value'])])[:lim]
      observed = checkrows(rows, owner, 'search')
      expected_order = [natural(v) for v in gold]
      if 'required_prefix' in sc:
       prefix = sc['required_prefix']
       ok(observed[:prefix], expected_order[:prefix])
       suffix = sc.get('required_suffix', 0)
       end = len(expected_order) - suffix
       if suffix:
        ok(observed[-suffix:], expected_order[-suffix:])
       ok(sorted(observed[prefix:end]), sorted(expected_order[prefix:end]))
       ok(len(observed), len(expected_order))
       # Check scores against each returned record even when order is flexible.
       gold_by_record = {natural(record): record for record in gold}
       gold = [gold_by_record[identity] for identity in observed]
      else:
       ok(observed, expected_order)
      for actual, expected_match in zip(rows, gold):
       if c['test_id'] == 'RAG_049' and expected_match['score'] == 0:
        ok(actual['score'], 0.0)
       elif cloud:
        query_vector = np.asarray(cloud_vector(q), dtype=float)
        stored_vector = np.asarray(cloud_vector(txt(conv(expected_match))), dtype=float)
        reference = float(np.dot(query_vector, stored_vector) /
                          (np.linalg.norm(query_vector) * np.linalg.norm(stored_vector)))
        ok(actual['score'], round(reference, 4))
       else:
        assert abs(actual['score'] - expected_match['score']) <= 0.000300001, (
         actual['score'], expected_match['score']
        )
    elif op=='save':
     if via=='mcp':r=mcp('save_food_preference',a['body'])
     else:r=req('POST',path,token,code,json=a['body']).json()
     if code==200:ok(natural(r),natural(a['expect_record']));ok(r['kind'],a['expect_record']['kind'])
    elif op=='remove':
     k=findkey(a['target'].split(' · ')[1]);key=who,k
     handle=old[key] if a['use_id']!='current' else ids[key]
     req('DELETE',path+'/'+handle,token,code)
     if code==204:old[key]=ids.pop(key);latest[who].pop(k)
    elif op=='list':
     rows=mcp('list_food_preferences',{})['preferences'] if via=='mcp' else req('GET',path,token).json()['preferences']
     ok(checkrows(rows,who),a['expect_preferences'])
    elif op=='export':
     res=req('GET',path+'/export',token);assert 'application/x-ndjson' in res.headers['content-type']
     rows=[json.loads(line) for line in res.text.splitlines()]
     ok(sorted(checkrows(rows,who,'export')),sorted(a['expect_records']))
    elif op=='grant':
     r=req('POST',path+'/access',token,code,json=a['body']).json()
     if code==201:
      ok(set(r),{'team','id','token','expires_at'});ok(r['team'],a['body']['team']);ok(r['expires_at'],grant_clock[0]+a['body']['days']*86400)
      assert r['token'] and r['token'] not in grants.values() and r['id'] not in gids.values()
      k=a['bind_as'];grants[k]=r['token'];gids[k]=r['id'];expected[k]=r['expires_at']
    elif op=='revoke':req('DELETE',path+'/access/'+gids.pop(a['grant']),token,204)
    elif op=='grants':
     rows=req('GET',path+'/access',token).json()['access']
     ok(sorted(z['id'] for z in rows),sorted(gids[k] for k in a['expect_grants']))
     for z in rows:ok(set(z),{'id','team','expires_at'});ok(z['team'],'Lunch Lab');ok(z['expires_at'],expected[next(g for g,id in gids.items() if id==z['id'])])
    elif op=='team_snapshot':
     r=req('GET','/api/integrations/food-memory',grants[a['grant']],code,params={k:v for k,v in a.items() if k=='limit'}).json()
     if code==200:
      owner=a['expect_subject'];ok(set(r),{'subject_id','preferences'});ok(r['subject_id'],uids[owner])
      ok(checkrows(r['preferences'],owner),a['expect_preferences'])
     else:assert 'preferences' not in r
    elif op=='profile':req('PUT','/api/profile',token,json=a['body'])
    elif op=='denied_request':
     cred=a['credential'];actual=prior[who] if cred=='previous' else token if cred==who else grants[cred]
     params={}
     if 'body' in a:params['json']=json.loads(json.dumps(a['body']).replace('$A.id',uids['A']))
     r=req(a['method'],a['path'].replace('$tofu.id',ids.get((who,'tofu'),'')),actual,code,**params)
     assert 'preferences' not in r.json() and 'token' not in r.json()
    elif op=='test_fixture':
     f=a['effect'];t=a.get('target')
     if f in ('raise','nan','restore'):provider.mode='ok' if f=='restore' else f
     elif f in ('before_expiry','at_expiry'):grant_clock[0]=expected[t]-(f=='before_expiry')
     else:
      with factory() as db:
       if f=='tie':
        for k in t.split():db.get(F,ids[who,k]).updated_at=base
       else:
        row=db.get(C,ids[who,t]);defects[t]=f
        if f=='old_model':row.model='fixture-old'
        elif f=='drop_chunk':db.delete(row)
        elif f=='zero':row.vector=[0.]*dimensions
        elif f=='short':row.vector=[1.,2.]
        else:raise ValueError(f)
       db.commit()
    else:raise ValueError(op)
    if op=='search' and code==200 and len(rows)==0:ok(calls,[])
    if 'expect_record' in a:
     x=conv(a['expect_record']);latest[who].pop(x[1:],None);latest[who][x[1:]]=x;defects.pop(x[1:],None)
    checkdb()
    if c['test_id']=='RAG_024' and step_id.startswith('S2.') and not latest[who]:ok(calls,[])
   rows=req('GET',path,token).json()['preferences']
   ok(sorted(checkrows(rows,who)),sorted(s['expected_memory_at_logout']))
   req('POST','/api/auth/logout',token);prior[who]=token
  for w in people:ok(sorted(natural(x) for x in c['expected_final_memory'][w]),sorted(label(latest[w].values())))
 finally:event.remove(F,'before_insert',recordtime)
@asynccontextmanager
async def lifespan(app):
 async with mcp_server.mcp.session_manager.run():yield
app.router.lifespan_context=lifespan;agent.connect=mcp_connection(app)
vectors={};results={}
cases = suite['cases']
with TestClient(app) as client:
 for c in cases:
  if len(sys.argv)>1 and int(c['test_id'][-3:]) not in list(map(int,sys.argv[1:])):continue
  with tempfile.TemporaryDirectory(prefix="twiggy-rag-") as tmp:
   engine=make_engine('sqlite:///'+tmp+'/db.sqlite');factory=sessionmaker(bind=engine,expire_on_commit=False)
   Base.metadata.create_all(engine)
   with factory() as db:load_catalogue(db,restaurants,dishes)
   agent.SessionLocal=mcp_server.SessionLocal=factory
   async def override():
    async with request_session(factory) as db:yield db
   app.dependency_overrides[get_db]=override
   try:
    run(c,client,factory);results[c['test_id']]='pass'
   except Exception as e:
    results[c['test_id']]='fail at '+step_id
    print(c['test_id'],step_id,type(e).__name__,str(e)[:290],flush=True)
    traceback.print_exc(limit=3)
   finally:engine.dispose()
   print(c['test_id'],results[c['test_id']],flush=True)

print(Counter(results.values()))
if cloud: print("Cloudflare usage", dict(usage))
sys.exit(0 if results and all(result == 'pass' for result in results.values()) else 1)
