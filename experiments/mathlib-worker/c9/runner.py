"""C9 instrumentation; frozen policies are imported, never altered."""
import hashlib,json,os,re,resource,subprocess,sys,time
from pathlib import Path
from policy import choose,MODES,BUDGET,HEARTBEATS
p=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()
canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
expected={'selector.py':'7b82bbe30ec4396d68ddd55d9edc097977aa82d7d131f901a0bc84cf25a551e9','policy.py':'a2ca16ae1bcdc9e05ecb3efa4ac273fb4fe94e44d14b538fe62d50a37c3f8874','corpus.json':'00a008a03377c0416a05b9bd4ad4f591c8e3ab6c6e17f4f61740a26b8f204aba'}
for n,h in expected.items():assert sha((p/n).read_bytes())==h,n
data=json.loads((p/'corpus.json').read_text());rows=data['rows']
assert len(rows)==len({x['name'] for x in rows})==32 and not data['excluded']
assert BUDGET==3 and HEARTBEATS==100000 and data['budget']==3 and data['maxHeartbeats']==100000
for i,x in enumerate(rows):
 assert x['rank']==i+1 and sha(x['name'].encode())==x['rankHash']
 raw=x['source'].encode();assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==x['blob']
 m=re.fullmatch(r'(.*?)\btheorem\s+(\w+)\s+([\s\S]*?)\s*:=\s*by\s+sorry\s*',x['source'],re.S)
 assert m and m[2]==x['theorem'] and m[3]==x['statement']
 assert x['opens']==[y for y in m[1].splitlines() if y.startswith('open ')]
 assert all(not y.strip() or re.fullmatch(r'import Mathlib|set_option maxHeartbeats 0|open [\w ]+',y.strip()) for y in m[1].splitlines())
assert [x['rankHash'] for x in rows]==sorted(x['rankHash'] for x in rows)
def accepted(v):return type(v.get('env')) is int and not v.get('sorries') and not any(m['severity'] in ('error','warning') for m in v.get('messages',[]))
def ask(proc,c):
 proc.stdin.write(canon(c)+'\n\n');proc.stdin.flush();s=''
 while True:
  line=proc.stdout.readline()
  if not line:raise RuntimeError('REPL EOF')
  s+=line
  try:return json.loads(s)
  except json.JSONDecodeError:pass
def sample(pid):
 q=Path(f'/proc/{pid}');f=(q/'stat').read_text().rsplit(')',1)[1].split();s=(q/'status').read_text()
 h=re.search(r'^VmHWM:\s+(\d+)',s,re.M)
 return sum(int(f[i]) for i in (11,12,13,14))/os.sysconf('SC_CLK_TCK'),int(h[1]) if h else None
def axioms(v,n):
 assert accepted(v),v
 m=[x['data'].strip() for x in v.get('messages',[]) if x['severity']=='info']
 if m==[f"'{n}' does not depend on any axioms"]:return []
 assert len(m)==1,m
 a=re.fullmatch(re.escape(f"'{n}'")+r' depends on axioms: \[([^\]]*)\]',m[0]);assert a,m
 z=[x.strip() for x in a[1].split(',')];assert set(z)<={'propext','Classical.choice','Quot.sound'},z
 return z
def dep_cmd(n,env):
 return {'cmd':f'''open Lean in
run_cmd do
  let e ← getEnv
  let some c := e.find? `{n} | throwError "missing"
  let some v := c.value? | throwError "proof missing"
  logInfo ("C9DEPS:" ++ (toJson ((v.getUsedConstants.toList.map Name.toString).mergeSort ++ ["@@TYPE@@"] ++ (c.type.getUsedConstants.toList.map Name.toString).mergeSort)).compress)
''','env':env}
def main():
 repl=sys.argv[1];out=p/'run-evidence';out.mkdir(exist_ok=False)
 records=[];shards=[];start_all=time.monotonic()
 (out/'inputs.json').write_text(canon(expected))
 for shard in range(8):
  start_shard=time.monotonic()
  with (out/f'shard-{shard}.jsonl').open('w') as log,(out/f'shard-{shard}.stderr').open('w') as err:
   proc=subprocess.Popen([repl],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True)
   seq=0
   def call(c):
    nonlocal seq
    before=sample(proc.pid);t=time.monotonic();v=ask(proc,c);w=time.monotonic()-t;after=sample(proc.pid)
    rec=dict(seq=seq,command=c,response=v,commandHash=sha(canon(c).encode()),responseHash=sha(canon(v).encode()),seconds=w,cpuSeconds=after[0]-before[0],peakKiB=after[1])
    log.write(canon(rec)+'\n');log.flush();seq+=1
    return v,rec
   try:
    v,imp=call({'cmd':'import Mathlib'});assert accepted(v),v;base=v['env']
    if shard==0:
     for q in ['theorem c9_negative : (1:Nat)=2 := by rfl','theorem c9_negative : False := by sorry']:
      v,_=call({'cmd':q,'env':base});assert not accepted(v),v
    for i in range(shard*4,shard*4+4):
     row=rows[i];statement=row['statement']
     order=MODES[i%6:]+MODES[:i%6]
     for mode in order:
      n=f'c9_{i}_{mode}';prev=[];diag='';start=time.monotonic();axs=None;dep=None;attempts=[];calls=[]
      for _ in range(BUDGET):
       t=time.monotonic();g=time.process_time();tac=choose(statement,mode,prev,diag);gw=time.monotonic()-t;gc=time.process_time()-g
       assert tac not in prev and not re.search(r'\b(sorry|admit|sorryAx)\b',tac);prev.append(tac)
       cmd='\n'.join(row['opens'])+f'\nset_option maxHeartbeats {HEARTBEATS} in\ntheorem {n} {statement} := by\n  {tac}'
       v,c=call({'cmd':cmd,'env':base});calls.append(c)
       attempts.append(dict(tactic=tac,primitiveTokens=len(re.findall(r'\b(?:intros|intro|omega|ring|tauto|simp|aesop|linarith|positivity|norm_num|constructor|simp_all|assumption|apply|ext|nlinarith|induction|rfl)\b',tac)),accepted=accepted(v),generatorSeconds=gw,generatorCPU=gc,seq=c['seq']))
       if accepted(v):
        av,ac=call({'cmd':'#print axioms '+n,'env':v['env']});calls.append(ac);axs=axioms(av,n)
        dv,dc=call(dep_cmd(n,v['env']));calls.append(dc);assert accepted(dv),dv
        dd=[x['data'] for x in dv.get('messages',[]) if x['severity']=='info' and x['data'].startswith('C9DEPS:')]
        assert len(dd)==1,dv
        deps=json.loads(dd[0][7:]);cut=deps.index('@@TYPE@@');dep={'proof':deps[:cut],'statement':deps[cut+1:]}
        assert not [k for k in deps if re.search(r'(?:^|\.)c9_\d+_',k) and not re.search(r'(?:^|\.)'+n+r'(?:\.|$)',k)]
        break
       diag='\n'.join(str(m['data']) for m in v.get('messages',[]))
      records.append(dict(problem=i,mode=mode,attempts=attempts,accepted=axs is not None,axioms=axs,dependencies=dep,seconds=time.monotonic()-start,leanCPU=sum(c['cpuSeconds'] for c in calls),leanCalls=len(calls)))
      (out/'cases.json').write_text(json.dumps(records,indent=2))
    peak=sample(proc.pid)[1]
   finally:
    proc.stdin.close();proc.wait(timeout=20)
   assert proc.returncode==0
  shards.append(dict(shard=shard,seconds=time.monotonic()-start_shard,importSeconds=imp['seconds'],peakKiB=peak,rows=seq))
 assert len(records)==192 and sum(len(r['attempts']) for r in records)<=576
 summary={}
 for mode in MODES:
  rr=[r for r in records if r['mode']==mode];assert len(rr)==32
  solved=[r['problem'] for r in rr if r['accepted']];w=sum(r['seconds'] for r in rr)
  summary[mode]=dict(solved=len(solved),solvedIds=solved,attempts=sum(len(r['attempts']) for r in rr),leanCalls=sum(r['leanCalls'] for r in rr),seconds=w,secondsPerAccepted=w/len(solved) if solved else None,leanCPU=sum(r['leanCPU'] for r in rr),generatorCPU=sum(a['generatorCPU'] for r in rr for a in r['attempts']))
 result=dict(modes=summary,shards=shards,wholeWallSeconds=time.monotonic()-start_all,wholeChildCPUSeconds=sum(resource.getrusage(resource.RUSAGE_CHILDREN)[i] for i in (0,1)),rssChildMaxKiB=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
 (out/'summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
if __name__=='__main__':main()
