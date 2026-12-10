"""Separate C9 warning replay. Does not revise the historical C9 score."""
import json, hashlib, subprocess, sys, re, time
from pathlib import Path
p=Path(__file__).parent
sys.path.insert(0,str(p.parent/'c9'))
from runner import ask, sample, axioms, dep_cmd, accepted, canon, sha
rows=json.loads((p.parent/'c9/corpus.json').read_text())['rows']
w=p/'warning-cases.json'
assert hashlib.sha256(w.read_bytes()).hexdigest()=='750d51fb311607fb653735fc85c9ab223096f75173f2476d257f5836bffd69da'
entries=json.loads(w.read_text())['entries']
assert len(entries)==len(set(tuple(e) for e in entries))==44
out=p/'replay-evidence';out.mkdir(exist_ok=False)
results=[]
with (out/'journal.jsonl').open('w') as log,(out/'stderr.log').open('w') as err:
 proc=subprocess.Popen([sys.argv[1]],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True)
 seq=0
 def call(c):
  global seq
  u=sample(proc.pid);t=time.monotonic();v=ask(proc,c);w=time.monotonic()-t;z=sample(proc.pid)
  log.write(canon(dict(seq=seq,command=c,response=v,commandHash=sha(canon(c).encode()),responseHash=sha(canon(v).encode()),seconds=w,cpuSeconds=z[0]-u[0],peakKiB=z[1]))+'\n');log.flush();seq+=1
  return v
 def candidate(v):
  return type(v.get('env')) is int and not v.get('sorries') and not any(m['severity']=='error' or 'sorry' in str(m['data']).lower() for m in v.get('messages',[]))
 try:
  v=call({'cmd':'import Mathlib'});assert accepted(v);base=v['env']
  for cmd in ['theorem c10_bad : False := by sorry','theorem c10_bad : (1:Nat)=2 := by rfl']:
   assert not candidate(call({'cmd':cmd,'env':base}))
  for i,(problem,mode,original_seq,tactic) in enumerate(entries):
   row=rows[problem];n=f'c10_replay_{i}';start=seq
   assert not re.search(r'\b(sorry|admit|sorryAx)\b',tactic)
   cmd='\n'.join(row['opens'])+f'\nset_option maxHeartbeats 100000 in\ntheorem {n} {row["statement"]} := by\n  {tactic}'
   v=call({'cmd':cmd,'env':base});rec=dict(problem=problem,mode=mode,originalSeq=original_seq,tactic=tactic,seq=start,strict=accepted(v),certified=False,warnings=[m['data'] for m in v.get('messages',[]) if m['severity']=='warning'])
   if candidate(v):
    try:
     a=call({'cmd':'#print axioms '+n,'env':v['env']});rec['axioms']=axioms(a,n)
     d=call(dep_cmd(n,v['env']));assert accepted(d)
     ds=[m['data'] for m in d.get('messages',[]) if m['severity']=='info' and m['data'].startswith('C9DEPS:')]
     assert len(ds)==1
     deps=json.loads(ds[0][7:]);cut=deps.index('@@TYPE@@')
     assert not any('sorryAx' in k or ('c10_replay_' in k and not (k==n or k.startswith(n+'.'))) for k in deps)
     rec['dependencies']={'proof':deps[:cut],'statement':deps[cut+1:]};rec['certified']=True
    except (AssertionError,ValueError,KeyError) as e:
     rec['auditError']=repr(e)
   results.append(rec);(out/'cases.json').write_text(json.dumps(results,indent=2,ensure_ascii=False))
 finally:
  proc.stdin.close();proc.wait(timeout=20)
 assert proc.returncode==0
assert len(results)==44
summary={'cases':44,'certified':sum(x['certified'] for x in results),'strict':sum(x['strict'] and x['certified'] for x in results),'certifiedWithWarnings':sum(x['certified'] and not x['strict'] for x in results),'uniqueProblems':len({x['problem'] for x in results if x['certified']})}
(out/'summary.json').write_text(json.dumps(summary,indent=2));print(summary)
