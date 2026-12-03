import os, pathlib, subprocess, json, time, re, math, signal, hashlib
out=pathlib.Path(os.environ["RUNNER_TEMP"])/"lnz-evidence"
events=open(out/"resilience.jsonl","w",buffering=1)
rows=[]; generation=0; p=None; trusted=set(); rejected=set()
def record(**r):
    rows.append(r); events.write(json.dumps(r)+"\n"); events.flush()
def memory():
    todo=[p.pid]; seen=set(); rss=pss=0
    while todo:
        pid=todo.pop()
        if pid in seen: continue
        seen.add(pid)
        d=pathlib.Path(f"/proc/{pid}")
        try:
            todo.extend(map(int,(d/f"task/{pid}/children").read_text().split()))
            s=(d/"smaps_rollup").read_text()
            rss+=int(re.search(r"^Rss:\s+(\d+)",s,re.M)[1])
            pss+=int(re.search(r"^Pss:\s+(\d+)",s,re.M)[1])
        except FileNotFoundError: continue
    return dict(rss_kib=rss,pss_kib=pss)
def alarm(*args): raise TimeoutError("REPL deadline")
signal.signal(signal.SIGALRM,alarm)
def start():
    global p,generation,trusted,rejected
    generation+=1; trusted=set(); rejected=set()
    p=subprocess.Popen(["lake","env",str(pathlib.Path(os.environ["RUNNER_TEMP"])/"repl/.lake/build/bin/repl")],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=open(out/f"repl-{generation}.stderr","w"),text=True,start_new_session=True)
def stop():
    if p and p.poll() is None:
        os.killpg(p.pid,signal.SIGKILL); p.wait(timeout=10)
def request(label,cmd,handle=None,kind="audit",deadline=60):
    if handle is not None and (handle[0]!=generation or handle[1] not in trusted or handle[1] in rejected):
        record(label=label,generation=generation,blocked=True,handle=handle)
        raise PermissionError("untrusted environment")
    obj={"cmd":cmd}
    if handle is not None: obj["env"]=handle[1]
    t=time.monotonic(); signal.alarm(deadline)
    try:
        p.stdin.write(json.dumps(obj)+"\n\n");p.stdin.flush()
        lines=[]
        while True:
            line=p.stdout.readline()
            if not line: raise RuntimeError("EOF")
            if not line.strip() and lines: break
            if line.strip(): lines.append(line)
        r=json.loads("".join(lines))
    except Exception as e:
        record(label=label,generation=generation,request=obj,exception=repr(e),seconds=time.monotonic()-t)
        raise
    finally: signal.alarm(0)
    elapsed=time.monotonic()-t
    msgs=r.get("messages",[])
    log="\n".join(m.get("data","") for m in msgs)
    errors=any(m.get("severity")=="error" for m in msgs)
    warnings=any(m.get("severity")=="warning" for m in msgs)
    valid=not errors and not warnings and not r.get("sorries") and "sorryAx" not in log and isinstance(r.get("env"),int)
    if kind=="audit":
        m=re.findall(r"'lnz_anchor' depends on axioms: \[([^\]]*)\]",log)
        valid=valid and (("'lnz_anchor' does not depend on any axioms" in log) or (len(m)==1 and set(x.strip() for x in m[0].split(",") if x.strip())<={"propext","Classical.choice","Quot.sound"}))
    passed=errors if kind=="error" else valid
    eid=r.get("env")
    if isinstance(eid,int):
        if valid and kind!="error": trusted.add(eid)
        else:
            assert eid not in trusted,"rejected ID aliases trusted environment"
            rejected.add(eid)
    record(label=label,generation=generation,request=obj,response=r,seconds=elapsed,passed=bool(passed),**memory())
    assert passed,(label,r)
    return (generation,eid)
def blocked(handle):
    try: request("quarantine_probe","#check lnz_anchor",handle)
    except PermissionError: return
    raise AssertionError("quarantine failed")
anchor="theorem lnz_anchor (n : Nat) : n + 0 = n := by omega\n#print axioms lnz_anchor"
def restore():
    start()
    b=request("import","import Mathlib",kind="ok")
    a=request("replay",anchor,b)
    return b,a
try:
    base,a=restore()
    for i in range(250):
        if i==125:
            old=a; stop()
            record(label="controlled_crash",generation=generation,exit_code=p.returncode)
            assert p.returncode==-9
            base,a=restore();blocked(old)
        b=request("branch",anchor,base)
        request("isolation","#check lnz_anchor",base,kind="error")
        bad=request("invalid","theorem lnz_bad : (0 : Nat) = 1 := by omega",base,kind="error")
        blocked(bad)
        request("recovery","#print axioms lnz_anchor",b)
    # Force a real transport timeout by stopping the entire worker process group.
    os.killpg(p.pid,signal.SIGSTOP)
    try:
        request("timeout_probe","#print axioms lnz_anchor",a,deadline=2)
    except TimeoutError: record(label="timeout_observed",generation=generation)
    else: raise AssertionError("timeout not observed")
    old=a;stop();base,a=restore();blocked(old)
    request("post_timeout_recovery","#print axioms lnz_anchor",a)
    p.stdin.close();p.wait(timeout=10);assert p.returncode==0
finally: stop();events.close()
samples=[r for r in rows if r.get("label") in {"branch","isolation","invalid","recovery"} and "response" in r]
assert len(samples)==1000 and all(r["passed"] for r in samples)
assert sum(r.get("blocked",False) for r in rows)==252
def quantile(v,q): return sorted(v)[math.ceil(len(v)*q)-1]
summary={"requests":len(samples),"latency_seconds":{str(q):quantile([r["seconds"] for r in samples],q) for q in [.5,.95,.99]},"memory_by_generation":{str(g):{k:[v[0],v[-1],max(v)] for k in ["rss_kib","pss_kib"] if (v:=[r[k] for r in rows if r.get("generation")==g and k in r])} for g in range(1,generation+1)},"blocked":252,"source_sha256":hashlib.sha256(anchor.encode()).hexdigest()}
(out/"resilience-summary.json").write_text(json.dumps(summary,indent=2))
print(json.dumps(summary));print("REPL05_RESILIENCE_PASS")
