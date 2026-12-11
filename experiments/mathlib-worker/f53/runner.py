"""F5.2 closed proposition graph; only reuse certified proofs, never prune open states."""
import json,sys,time,subprocess
from pathlib import Path
p=Path(__file__).parent
sys.path.insert(0,str(p.parent/'c9'))
from runner import ask,sample,axioms,dep_cmd,accepted,canon,sha
data=json.loads((p/'corpus.json').read_text())
def close_statement(s):
 depth=0
 for i,c in enumerate(s):
  if c in '([{':depth+=1
  elif c in ')]}':depth-=1
  elif c==':' and depth==0:
   binders=s[:i].strip()
   return ('∀ '+binders+', ' if binders else '')+s[i+1:].strip()
 raise ValueError(s)
data['goals']+= [close_statement(x['statement']) for x in data['public']]
def similarity(a,b):
 return len(a&b)/max(1,len(a|b))
def choose(i,solved,index):
 ranked=sorted(((similarity(index[i],index[j]),j) for j in solved),reverse=True)
 return ranked[0][1] if ranked and ranked[0][0]>=0.85 else None
POOL=('intros; simp','intros; omega','intros; ring','intros; linarith','intros; nlinarith','intros; norm_num','intros; aesop','intros; tauto','rfl','simp','omega','ring','aesop')
EDGES=('rfl','constructor <;> intro h <;> tauto','constructor <;> intro h <;> (intro a b; symm; exact h a b)','constructor <;> intro h <;> (intro a b hab; symm; exact h a b hab)')
BUDGET=24
CPU=5.0
def valid(v):
    return type(v.get('env')) is int and not v.get('sorries') and not any(m['severity']=='error' or 'sorry' in str(m['data']).lower() for m in v.get('messages',[]))
def main():
 out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=False)
 results=[];edges=[];cache={};negative_cache=set();setup=[]
 for rep in range(2):
  for mode in (('baseline','graph') if rep==0 else ('graph','baseline')):
   with (out/f'{rep}-{mode}.jsonl').open('w') as log,(out/f'{rep}-{mode}.stderr').open('w') as err:
    proc=subprocess.Popen([sys.argv[1]],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True)
    records=[]
    def call(c):
     u=sample(proc.pid);t=time.monotonic();v=ask(proc,c);z=sample(proc.pid)
     rec=dict(seq=len(records),command=c,response=v,commandHash=sha(canon(c).encode()),responseHash=sha(canon(v).encode()),seconds=time.monotonic()-t,cpuSeconds=z[0]-u[0],peakKiB=z[1])
     records.append(rec);log.write(canon(rec)+'\n');log.flush();return v
    def audit(n,e,allowed):
     ax=axioms(call({'cmd':'#print axioms '+n,'env':e}),n)
     d=call(dep_cmd(n,e));assert accepted(d),d
     ds=[m['data'] for m in d.get('messages',[]) if m['data'].startswith('C9DEPS:')]
     assert len(ds)==1
     deps=json.loads(ds[0][7:])
     assert not any('sorryAx' in x for x in deps)
     assert all(any(x==k or x.startswith(k+'.') for k in allowed+[n]) for x in deps if x.startswith('f53_')),deps
     return dict(axioms=ax,dependencies=deps)
    try:
     v=call({'cmd':'import Mathlib'});assert accepted(v);env=v['env'];v=call({'cmd':'open BigOperators Real Nat Topology Rat','env':env});assert accepted(v);env=v['env'];index={}
     setup_start=len(records)
     for i,g in enumerate(data['goals']+data['negative']):
      n=f'f53_goal_{i}'
      v=call({'cmd':f'set_option linter.unusedVariables false in\ndef {n} : Prop := {g}','env':env});assert accepted(v),v;env=v['env']
      v=call({'cmd':f'''open Lean in
run_cmd do
  let some c := (← getEnv).find? {chr(96)}{n} | throwError "missing"
  let some e := c.value? | throwError "missing value"
  if e.hasMVar || e.hasFVar then throwError "open expression"
  logInfo ("F53_INDEX:" ++ (toJson (e.getUsedConstants.toList.map Name.toString)).compress)
''','env':env})
      assert accepted(v) and any(m['data'].startswith('F53_INDEX:') for m in v.get('messages',[])),v
      index[i]=set(json.loads(next(m['data'][10:] for m in v['messages'] if m['data'].startswith('F53_INDEX:'))))
     setup.append(dict(rep=rep,mode=mode,definitionAndIndexCPU=sum(x['cpuSeconds'] for x in records[setup_start:]),definitionAndIndexSeconds=sum(x['seconds'] for x in records[setup_start:]),calls=len(records)-setup_start))
     (out/'setup.json').write_text(json.dumps(setup,indent=2))
     n=len(data['goals'])
     for t in EDGES:
      v=call({'cmd':f'theorem f53_negative : f53_goal_{n} ↔ f53_goal_{n+1} := by\n  unfold f53_goal_{n} f53_goal_{n+1}\n  {t}','env':env})
      assert not valid(v),v
     solved={}
     for i,g in enumerate(data['goals']):
      start=len(records);wall=time.monotonic();units=0;attempts=0;proof=None;kind=None
      name=f'f53_proof_{i}';goal=f'f53_goal_{i}'
      def budget(k):
       return units+k<=BUDGET and sum(x['cpuSeconds'] for x in records[start:])<CPU
      # Strong fallback is shared. Only graph gets candidate edge attempts, charged to same budget.
      # Candidate retrieval by elaborated constant sets; no equality claim from index.
      # Reserve at least 18 estimated units for direct search. Cache replay is checked again by Lean.
      j=choose(i,solved,index) if mode=='graph' else None
      if j is not None and (j,i) not in negative_cache:
       old=f'f53_goal_{j}';edge=f'f53_edge_{j}_{i}'
       for t in ([cache[(j,i)]] if (j,i) in cache else ['constructor <;> intro h <;> simpa only [eq_comm] using h']):
        k=5
        if not budget(k+1):break
        units+=k;attempts+=1
        v=call({'cmd':f'set_option maxHeartbeats 100000 in\ntheorem {edge} : {old} ↔ {goal} := by\n  unfold {old} {goal}\n  {t}','env':env})
        if not valid(v):negative_cache.add((j,i));continue
        ea=audit(edge,v['env'],[old,goal]);ee=v['env']
        if not budget(1):break
        units+=1;attempts+=1
        z=call({'cmd':f'theorem {name} : {goal} := {edge}.mp f53_proof_{j}','env':ee})
        if not valid(z):continue
        proof=audit(name,z['env'],[old,goal,edge,f'f53_proof_{j}']);env=z['env'];kind='transport'
        cache[(j,i)]=t;edges.append(dict(rep=rep,source=j,target=i,certificate=ea,transport=proof));break
      if proof is None:
       for t in POOL:
        k=1+t.count(';')
        if not budget(k):break
        units+=k;attempts+=1
        v=call({'cmd':f'set_option maxHeartbeats 100000 in\ntheorem {name} : {goal} := by\n  unfold {goal}\n  {t}','env':env})
        if not valid(v):continue
        proof=audit(name,v['env'],[goal]);env=v['env'];kind='direct';break
      if proof is not None:solved[i]=name
      results.append(dict(rep=rep,mode=mode,problem=i,split='synthetic' if i<8 else 'public',solved=proof is not None,kind=kind,units=units,attempts=attempts,searchCPU=sum(x['cpuSeconds'] for x in records[start:]),searchSeconds=time.monotonic()-wall,peakKiB=max((x['peakKiB'] or 0 for x in records[start:]),default=0),audit=proof))
      (out/'cases.json').write_text(json.dumps(results,indent=2))
      (out/'edges.json').write_text(json.dumps(edges,indent=2))
      (out/'cache.json').write_text(json.dumps({'positive':[[j,i,t] for (j,i),t in cache.items()],'negative':[list(x) for x in sorted(negative_cache)]},indent=2))
    finally:
     proc.stdin.close();proc.wait(timeout=20)
    assert proc.returncode==0
 assert len(results)==4*len(data['goals'])
 print(json.dumps(results))
if __name__=='__main__':main()
