"""C8 evaluation, isolated local Lean processes; frozen selector and corpus."""
import json, hashlib, subprocess, time, sys, re, os, resource
from pathlib import Path
from selector import select
p=Path(__file__).parent
sha=lambda x: hashlib.sha256(x).hexdigest()
canon=lambda x: json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
d=json.loads((p/'holdout.json').read_text())
assert sha((p/'selector.py').read_bytes())==d['policySHA256']
assert sha((p/'holdout.json').read_bytes())=='0de37223211b81492a4e225bf75a5f74094346c181cd938abef6d7ab1e0acf65'
assert len(d['corpus'])==len(set(d['corpus']))==32 and d['budget']==3
def ask(proc,c):
 proc.stdin.write(canon(c)+'\n\n');proc.stdin.flush();s=''
 while True:
  line=proc.stdout.readline()
  if not line: raise RuntimeError('REPL EOF')
  s+=line
  try:return json.loads(s)
  except json.JSONDecodeError:pass
def accepted(v):return type(v.get('env')) is int and not v.get('sorries') and not any(m['severity'] in ('error','warning') for m in v.get('messages',[]))
def audit(v,name):
 assert accepted(v),v
 m=[x['data'] for x in v.get('messages',[]) if x['severity']=='info']
 if m==[f"'{name}' does not depend on any axioms"]:return []
 assert len(m)==1,m
 a=re.fullmatch(re.escape(f"'{name}'")+r' depends on axioms: \[([^\]]*)\]',m[0].strip());assert a,m
 axs=[x.strip() for x in a[1].split(',')];assert set(axs)<={'propext','Classical.choice','Quot.sound'},axs
 return axs
def usage(pid):
 stat=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()
 status=Path(f'/proc/{pid}/status').read_text()
 return dict(cpu=(int(stat[11])+int(stat[12]))/os.sysconf('SC_CLK_TCK'),peakKiB=int(re.search(r'^VmHWM:\s+(\d+)',status,re.M)[1]))
def main():
 if len(sys.argv)!=2:raise SystemExit('usage: python runner.py /absolute/path/to/repl')
 rp=sys.argv[1];out=p/'run-evidence';out.mkdir(exist_ok=False)
 records=[]
 for shard in range(8):
  with (out/f'shard-{shard}.jsonl').open('w') as log,(out/f'shard-{shard}.stderr').open('w') as err:
   proc=subprocess.Popen([rp],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True)
   seq=0
   def call(c):
    nonlocal seq
    u=usage(proc.pid);t=time.monotonic();v=ask(proc,c);elapsed=time.monotonic()-t;w=usage(proc.pid)
    log.write(canon(dict(seq=seq,command=c,response=v,commandHash=sha(canon(c).encode()),responseHash=sha(canon(v).encode()),seconds=elapsed,cpuSeconds=w['cpu']-u['cpu'],peakKiB=w['peakKiB']))+'\n');log.flush();seq+=1
    return v,elapsed,w['cpu']-u['cpu'],w['peakKiB']
   try:
    v,*_=call({'cmd':'import Mathlib'});assert accepted(v);base=v['env']
    for i in range(shard*4,shard*4+4):
     for mode in ('F0','F1','F2','F3')[i%4:]+('F0','F1','F2','F3')[:i%4]:
      name=f'c8_{i}_{mode}';prev=[];diag='';start=time.monotonic();axs=None;attempts=[]
      for _ in range(3):
       t=time.monotonic();g=time.process_time();tactic=select(d['corpus'][i],mode,prev,diag);gen=time.monotonic()-t;gc=time.process_time()-g;prev.append(tactic)
       cmd={'cmd':f'theorem {name} {d["corpus"][i]} := by\n  {tactic}','env':base};v,wall,cpu,mem=call(cmd)
       attempts.append(dict(tactic=tactic,accepted=accepted(v),generatorSeconds=gen,generatorCPU=gc,leanSeconds=wall,leanCPU=cpu,peakKiB=mem))
       if accepted(v):
        av,*_=call({'cmd':'#print axioms '+name,'env':v['env']});axs=audit(av,name);break
       diag='\n'.join(str(m['data']) for m in v.get('messages',[]))
      records.append(dict(problem=i,mode=mode,attempts=attempts,accepted=axs is not None,axioms=axs,seconds=time.monotonic()-start));(out/'cases.json').write_text(json.dumps(records,indent=2))
   finally:
    proc.stdin.close();proc.wait(timeout=20)
   assert proc.returncode==0
 assert len(records)==128 and sum(len(r['attempts']) for r in records)<=384
 summary={}
 for m in ('F0','F1','F2','F3'):
  rr=[r for r in records if r['mode']==m];aa=[a for r in rr for a in r['attempts']]
  n=sum(r['accepted'] for r in rr);wall=sum(r['seconds'] for r in rr)
  summary[m]=dict(solved=n,attempts=len(aa),wall=wall,wallPerAccepted=wall/n if n else None,leanCPU=sum(a['leanCPU'] for a in aa),generatorCPU=sum(a['generatorCPU'] for a in aa),peakKiB=max(a['peakKiB'] for a in aa))
 (out/'summary.json').write_text(json.dumps(summary,indent=2));print(summary)
if __name__=='__main__':main()
