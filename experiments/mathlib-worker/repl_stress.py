import os, pathlib, subprocess, json, time, re, math, signal, resource
out=pathlib.Path(os.environ["RUNNER_TEMP"])/"lnz-evidence"
rows=[]
def save():
    (out/"stress.json").write_text(json.dumps(rows,indent=2))
def memory(pid):
    # Sum RSS of process tree; shared pages may be counted repeatedly.
    total=0
    for q in [pid]+desc(pid):
        try: total+=int(re.search(r"VmRSS:\s+(\d+)",pathlib.Path(f"/proc/{q}/status").read_text())[1])
        except (FileNotFoundError,ProcessLookupError,TypeError): pass
    return total
def desc(pid):
    try: children=list(map(int,pathlib.Path(f"/proc/{pid}/task/{pid}/children").read_text().split()))
    except FileNotFoundError: return []
    return children+[x for c in children for x in desc(c)]
p=subprocess.Popen(["lake","env",str(pathlib.Path(os.environ["RUNNER_TEMP"])/"repl/.lake/build/bin/repl")],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=open(out/"stress.stderr","w"),text=True,start_new_session=True)
def alarm(sig,frame): raise TimeoutError("request timeout")
signal.signal(signal.SIGALRM,alarm)
def ask(label,obj,expected):
    t=time.monotonic()
    signal.alarm(60)
    try:
        p.stdin.write(json.dumps(obj)+"\n\n");p.stdin.flush()
        lines=[]
        while True:
            line=p.stdout.readline()
            if not line: raise RuntimeError("EOF")
            if not line.strip() and lines: break
            if line.strip(): lines.append(line)
        r=json.loads("".join(lines))
    finally: signal.alarm(0)
    elapsed=time.monotonic()-t
    errors=any(m.get("severity")=="error" for m in r.get("messages",[]))
    log="\n".join(m.get("data","") for m in r.get("messages",[]))
    ok=not errors and not r.get("sorries") and "sorryAx" not in log and "env" in r
    if expected=="audit":
        matches=re.findall(r"'lnz_stress' depends on axioms: \[([^\]]*)\]",log)
        ok=ok and (("'lnz_stress' does not depend on any axioms" in log) or (len(matches)==1 and set(x.strip() for x in matches[0].split(",") if x.strip())<={"propext","Classical.choice","Quot.sound"}))
    passed=bool(errors) if expected=="error" else bool(ok)
    rows.append(dict(label=label,request=obj,response=r,expected=expected,passed=passed,seconds=elapsed,tree_rss_kib=memory(p.pid)));save()
    return r
try:
    base=ask("import",{"cmd":"import Mathlib"},"ok")["env"]
    for i in range(30):
        a=ask("branch",{"cmd":f"theorem lnz_stress : ({i} : Nat) + 0 = {i} := by omega\n#print axioms lnz_stress","env":base},"audit")
        ask("isolation",{"cmd":"#check lnz_stress","env":base},"error")
        ask("invalid",{"cmd":"theorem lnz_bad : (0 : Nat) = 1 := by omega","env":base},"error")
        if "env" in a:
            ask("recovery",{"cmd":"#print axioms lnz_stress","env":a["env"]},"audit")
        else: raise RuntimeError("missing branch env")
finally:
    p.stdin.close()
    try: p.wait(timeout=10)
    except subprocess.TimeoutExpired: os.killpg(p.pid,signal.SIGKILL);p.wait()
    save()
def quantile(v,q): return sorted(v)[math.ceil(len(v)*q)-1]
v=[r["seconds"] for r in rows[1:]]
summary={"requests":len(rows)-1,"passed":sum(r["passed"] for r in rows[1:]),"startup_seconds":rows[0]["seconds"],"latency_seconds":{str(q):quantile(v,q) for q in [.5,.95,.99]},"initial_tree_rss_kib":rows[0]["tree_rss_kib"],"last_tree_rss_kib":rows[-1]["tree_rss_kib"],"max_sampled_tree_rss_kib":max(r["tree_rss_kib"] for r in rows),"exit_code":p.returncode}
(out/"stress-summary.json").write_text(json.dumps(summary,indent=2))
print(json.dumps(summary))
assert len(rows)==121 and all(r["passed"] for r in rows) and p.returncode==0
print("REPL04_STRESS_PASS")
