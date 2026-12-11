"""F5 development experiment. No external generator; no frozen corpus changes."""
import json,sys,time,re,hashlib,subprocess
from pathlib import Path
p=Path(__file__).parent
sys.path.insert(0,str(p.parent/'c9'))
from runner import ask,sample,axioms,dep_cmd,accepted,canon,sha
# Synthetic development cases, not a held-out benchmark.
data=json.loads((p/"corpus.json").read_text())
DEV=data["development"]+data["holdout"]
assert len(DEV)==len(set(DEV))
POOL=("intro","constructor","rfl","simp","omega","ring","linarith","aesop","tauto","norm_num")
POOL=POOL+("intro; omega","constructor <;> ring","constructor <;> omega","constructor <;> simp","intro; simp","constructor <;> aesop","ring_nf")
MODES=("fixed_root","semantic_root","semantic_reuse","adaptive")
BUDGET=20
def ranking(features,goals):
    heads={h for f in features for h in f.get("heads",[])}
    targets={f.get("target") for f in features}
    if targets & {"And","Iff"}: first=("constructor <;> ring","constructor <;> omega","constructor","tauto","aesop")
    elif "Real" in heads: first=("ring","linarith","norm_num","ring_nf")
    elif heads & {"Nat","Int"}: first=("omega","intro; omega","simp","ring")
    else: first=("intro","tauto","aesop","simp")
    return tuple(dict.fromkeys(first+POOL))
def candidate(v):
    return type(v.get("env")) is int and not v.get("sorries") and not any(m["severity"]=="error" or "sorry" in str(m["data"]).lower() for m in v.get("messages",[]))
def main():
    out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=False)
    results=[]
    for i,statement in enumerate(DEV):
      for mode in MODES:
        with (out/f"{i}-{mode}.jsonl").open("w") as log,(out/f"{i}-{mode}.stderr").open("w") as err:
          proc=subprocess.Popen([sys.argv[1]],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True)
          calls=[];start=time.monotonic()
          def call(c):
            u=sample(proc.pid);t=time.monotonic();v=ask(proc,c);z=sample(proc.pid)
            q=dict(seq=len(calls),command=c,response=v,commandHash=sha(canon(c).encode()),responseHash=sha(canon(v).encode()),seconds=time.monotonic()-t,cpuSeconds=z[0]-u[0],peakKiB=z[1])
            calls.append(q);log.write(canon(q)+"\n");log.flush();return v
          try:
            v=call({"cmd":"import Mathlib"});assert accepted(v);base=v["env"];import_record=calls[-1];search_start=time.monotonic()
            # Install original instrument definitions in an isolated search environment.
            src="\n".join((p.parent/"c10"/f).read_text().split("import Mathlib",1)[1] for f in ("StateProbe.lean","Measure.lean"))
            src=src.replace('throwError "C10_PROBE_ONLY"','pure ()')
            v=call({"cmd":src,"env":base});assert accepted(v),v;instrumented=v["env"]
            name=f"f51_dev_{i}"
            prefix=f"set_option maxHeartbeats 100000 in\ntheorem {name} {statement} := by\n"
            v=call({"cmd":prefix+"  skip","env":instrumented,"rootGoals":True})
            roots=v.get("sorries",[])
            assert len(roots)==1 and type(roots[0].get("proofState")) is int,v
            root=roots[0]["proofState"]
            nodes=[(root,(),[roots[0]["goal"]])];visited=set();tried=0;solved=False;progress=[];audit=None;features_by_state={};reused=0;dedup=0;priority={root:0};cost={};last_root=False
            while nodes and tried<BUDGET and not solved:
              if mode=="adaptive":
                nodes.sort(key=lambda x:(int(bool(x[1]) != last_root),-priority.get(x[0],0),len(x[1]),x[0]))
              state,path,goals=nodes.pop(0)
              last_root=not bool(path)
              if state not in features_by_state:
                probe=call({"tactic":"c10_probe","proofState":state})
                features=[]
                for m in probe.get("messages",[]):
                  s=m.get("data","")
                  if s.startswith("C10STATE:"): features.append(dict(json.loads(s[9:])))
                assert features,probe
                features_by_state[state]=features
              features=features_by_state[state]
              order=ranking(features,goals) if "semantic" in mode or mode=="adaptive" else POOL
              remaining=[t for t in order if (state,t) not in visited]
              dedup+=len(order)-len(remaining)
              if not remaining:continue
              tac=min(remaining,key=lambda t:order.index(t)+min(3,cost.get(t,0)*5)) if mode=="adaptive" else remaining[0];visited.add((state,tac));tried+=1
              if path:reused+=1
              if len(remaining)>1:nodes.append((state,path,goals))
              v=call({"tactic":"c10_step ("+tac+")","proofState":state})
              cost[tac]=calls[-1]["cpuSeconds"]
              if type(v.get("proofState")) is not int or "goals" not in v or v.get("sorries") or any(m.get("severity")=="error" for m in v.get("messages",[])):continue
              measures=[dict(json.loads(m["data"][12:])) for m in v.get("messages",[]) if m["data"].startswith("C10PROGRESS:")]
              assert len(measures)==1,v
              new=v["goals"];chain=path+(tac,)
              progress.append(dict(before=len(goals),after=len(new),depth=len(chain),state=v["proofState"],measure=measures[0]))
              if not new:
                final=call({"cmd":prefix+"\n".join("  ("+x+")" for x in chain),"env":base})
                if not candidate(final):continue
                ax=axioms(call({"cmd":"#print axioms "+name,"env":final["env"]}),name)
                dv=call(dep_cmd(name,final["env"]));assert accepted(dv)
                ds=[m["data"] for m in dv.get("messages",[]) if m["data"].startswith("C9DEPS:")]
                assert len(ds)==1
                deps=json.loads(ds[0][7:]);assert not any("sorryAx" in x or ("f51_dev_" in x and not (x==name or x.startswith(name+"."))) for x in deps)
                audit=dict(axioms=ax,dependencies=deps,script=chain);solved=True;break
              if mode.endswith("reuse") or mode=="adaptive":
                # No printed-goal equality is used to prune states.
                # Prefer actual successor, then return to older alternatives.
                priority[v["proofState"]]=2*(len(goals)-len(new))+0.01*(sum(map(len,measures[0]["before"]))-sum(map(len,measures[0]["after"])))-0.25*len(chain)-cost[tac]
                nodes.insert(0,(v["proofState"],chain,new))
            results.append(dict(problem=i,split="development" if i<len(data["development"]) else "holdout",mode=mode,solved=solved,attempts=tried,reusedAttempts=reused,dedupSkips=dedup,progress=progress,audit=audit,seconds=time.monotonic()-start,importSeconds=import_record["seconds"],importCPU=import_record["cpuSeconds"],searchSeconds=time.monotonic()-search_start,searchCPU=sum(c["cpuSeconds"] for c in calls[1:]),cpuSeconds=sum(c["cpuSeconds"] for c in calls),peakKiB=max(c["peakKiB"] or 0 for c in calls),leanCalls=len(calls)))
            (out/"cases.json").write_text(json.dumps(results,indent=2))
          finally:
            proc.stdin.close();proc.wait(timeout=20)
          assert proc.returncode==0
    assert len(results)==len(DEV)*len(MODES)
    print(json.dumps(results))
if __name__=="__main__":main()
