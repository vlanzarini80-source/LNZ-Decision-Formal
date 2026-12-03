import os, sys, json, hashlib, pathlib, subprocess, signal, re, time
out=pathlib.Path(os.environ["RUNNER_TEMP"])/"lnz-evidence"
journal=out/"graph.jsonl"
def canon(x): return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def digest(x): return hashlib.sha256(canon(x)).hexdigest()
nodes=[
("tri",[], "theorem tri (n : ℕ) : 2 * (∑ i ∈ Finset.range (n+1), i) = n * (n+1) := by\n  induction n\n  · norm_num [Finset.sum_range_succ]\n  · rw [Finset.sum_range_succ, Nat.mul_add]\n    nlinarith"),
("cubeStep",[], "theorem cubeStep (n : ℕ) : (∑ i ∈ Finset.range ((n+1)+1), i^3) = (∑ i ∈ Finset.range (n+1), i^3) + (n+1)^3 := by\n  rw [Finset.sum_range_succ]"),
("squareStep",["tri"], "theorem squareStep (n : ℕ) : (∑ i ∈ Finset.range ((n+1)+1), i)^2 = (∑ i ∈ Finset.range (n+1), i)^2 + (n+1)^3 := by\n  rw [Finset.sum_range_succ]\n  have h := tri n\n  zify at h ⊢\n  linear_combination n * h + h"),
("cubeSum",["cubeStep","squareStep"], "theorem cubeSum (n : ℕ) : (∑ i ∈ Finset.range (n+1), i^3) = (∑ i ∈ Finset.range (n+1), i)^2 := by\n  induction n with\n  | zero => norm_num\n  | succ n ih =>\n    rw [cubeStep, squareStep, ih]")]
def append(path,obj):
    with path.open("ab") as f:
        f.write(canon(obj)+b"\n");f.flush();os.fsync(f.fileno())
def event(**obj): append(out/"graph-events.jsonl",obj)
def validate(records,head):
    seen=set();prev="0"*64
    for i,r in enumerate(records):
        assert set(r)=={"payload","sha256"}
        x=r["payload"]; name,deps,source=nodes[i]
        assert x=={"id":name,"deps":deps,"source":source,"previous":prev}
        assert set(deps)<=seen and digest(x)==r["sha256"]
        prev=r["sha256"];seen.add(name)
    assert len(records)==len(nodes) and prev==head
def alarm(*a): raise TimeoutError("REPL timeout")
signal.signal(signal.SIGALRM,alarm)
def worker(mode):
    p=subprocess.Popen(["lake","env",str(pathlib.Path(os.environ["RUNNER_TEMP"])/"repl/.lake/build/bin/repl")],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=open(out/f"graph-{mode}.stderr","w"),text=True)
    trusted=set()
    def ask(cmd,env=None,negative=False,audit=None):
        if env is not None and env not in trusted:
            event(mode=mode,blocked=env);raise PermissionError("quarantine")
        q={"cmd":cmd}
        if env is not None:q["env"]=env
        signal.alarm(60)
        try:
            p.stdin.write(json.dumps(q)+"\n\n");p.stdin.flush();lines=[]
            while True:
                line=p.stdout.readline()
                if not line:raise RuntimeError("EOF")
                if not line.strip() and lines:break
                if line.strip():lines.append(line)
            r=json.loads("".join(lines))
        finally:signal.alarm(0)
        event(mode=mode,request=q,response=r)
        msgs=r.get("messages",[]);log="\n".join(m.get("data","") for m in msgs)
        eid=r.get("env")
        if negative:
            assert any(m.get("severity")=="error" for m in msgs)
            assert eid not in trusted
            return eid
        assert isinstance(eid,int) and not r.get("sorries") and not any(m.get("severity") in {"error","warning"} for m in msgs) and "sorryAx" not in log
        if audit:
            m=re.findall(r"'"+audit+r"' depends on axioms: \[([^\]]*)\]",log)
            assert (len(m)==1 and set(m[0].split(", "))<={"propext","Classical.choice","Quot.sound"}) or f"'{audit}' does not depend on any axioms" in log
        trusted.add(eid);return eid
    try:
        env=ask("import Mathlib");prev="0"*64
        records=[] if mode=="build" else [json.loads(l) for l in journal.read_text().splitlines()]
        if mode=="recover":validate(records,sys.argv[2])
        for name,deps,source in nodes:
            env=ask(source+"\n#print axioms "+name,env,audit=name)
            if mode=="build":
                x=dict(id=name,deps=deps,source=source,previous=prev);prev=digest(x)
                append(journal,dict(payload=x,sha256=prev))
        # Inspect actual kernel proof expressions, not tactic text.
        env=ask("""open Lean Elab Command in
run_cmd do
  let env ← getEnv
  for (name, deps) in [(`tri, []), (`cubeStep, []), (`squareStep, [`tri]), (`cubeSum, [`cubeStep, `squareStep])] do
    let some (.thmInfo info) := env.find? name | throwError "missing theorem"
    for candidate in [`tri, `cubeStep, `squareStep, `cubeSum] do
      let actual := (info.value.find? (fun e => e.isConstOf candidate)).isSome
      unless actual == deps.contains candidate do
        throwError "dependency mismatch {name} {candidate}"
    logInfo m!"GRAPH_DEPENDENCY_OK {name}"
""",env)
        bad=ask("theorem invalidGraph : (0 : Nat) = 1 := by omega",env,negative=True)
        if bad is not None:
            try:ask("#check cubeSum",bad)
            except PermissionError:pass
            else:raise AssertionError("quarantine failed")
        else:event(mode=mode,no_rejected_handle=True)
        ask("#print axioms cubeSum",env,audit="cubeSum")
        if mode=="build":
            # Kill supervisor and its worker together; parent retains committed journal head.
            event(mode=mode,committed_head=prev)
            os.killpg(os.getpgrp(),signal.SIGKILL)
        p.stdin.close();p.wait(timeout=10);assert p.returncode==0
    finally:
        if p.poll() is None:p.kill();p.wait()
if len(sys.argv)>1:worker(sys.argv[1]);sys.exit(0)
assert not journal.exists()
def launch(*args):
    return subprocess.run([sys.executable,__file__,*args],start_new_session=True,timeout=240).returncode
rc=launch("build");event(supervisor_exit=rc);assert rc==-9
records=[json.loads(l) for l in journal.read_text().splitlines()]
events=[json.loads(l) for l in (out/"graph-events.jsonl").read_text().splitlines()]
head=[e["committed_head"] for e in events if "committed_head" in e][0]
validate(records,head)
import copy
for label in ["source","dependency","hash","order","truncate","rehash"]:
    r=copy.deepcopy(records)
    if label=="source":r[0]["payload"]["source"]+=" "
    elif label=="dependency":r[2]["payload"]["deps"]=[]
    elif label=="hash":r[0]["sha256"]="0"*64
    elif label=="order":r[0],r[1]=r[1],r[0]
    elif label=="truncate":r.pop()
    else:
        r[0]["payload"]["source"]+=" "
        prev="0"*64
        for item in r:
            item["payload"]["previous"]=prev;prev=digest(item["payload"]);item["sha256"]=prev
    try:validate(r,head)
    except AssertionError:event(tamper=label,rejected=True)
    else:raise AssertionError("tamper accepted: "+label)
rc=launch("recover",head);event(recovery_exit=rc);assert rc==0
event(result="REPL06_GRAPH_RECOVERY_PASS",head=head)
print("REPL06_GRAPH_RECOVERY_PASS")
