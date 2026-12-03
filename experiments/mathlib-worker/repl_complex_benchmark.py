import os, json, time, subprocess, pathlib, re, hashlib, resource, random
out=pathlib.Path(os.environ["RUNNER_TEMP"])/"lnz-evidence"
cases=[
("sum_cubes","(n : ℕ) : (∑ i ∈ Finset.range (n+1), i^3) = (∑ i ∈ Finset.range (n+1), i)^2","\n  have tri (k : ℕ) : 2 * (∑ i ∈ Finset.range (k+1), i) = k * (k+1) := by\n    induction k\n    · norm_num [Finset.sum_range_succ]\n    · rw [Finset.sum_range_succ, Nat.mul_add]\n      nlinarith\n  induction n with\n  | zero => norm_num\n  | succ n ih =>\n    rw [Finset.sum_range_succ (f := fun i : ℕ => i^3), ih]\n    symm\n    rw [Finset.sum_range_succ]\n    have h := tri n\n    zify at h ⊢\n    linear_combination (n : ℤ) * h + h"),
("polynomial","(a b c : ℤ) : (a+b+c)^5 = (a+b+c)^2*(a+b+c)^3","ring"),
("matrix","(A B C : Matrix (Fin 3) (Fin 3) ℚ) : A*(B+C)=A*B+A*C","exact mul_add A B C"),
("bad_sum","(n : ℕ) : (∑ i ∈ Finset.range (n+1), i^3) = n^3","omega"),
("bad_polynomial","(a b : ℤ) : (a+b)^5=a^5+b^5","ring"),
("bad_matrix","(A B : Matrix (Fin 3) (Fin 3) ℚ) : A*B=B*A","rfl")]

allowed={"propext","Classical.choice","Quot.sound"}
def verdict(log, error, sorries=False):
    if error or sorries or "sorryAx" in log: return "REJECTED"
    m=re.findall(r"'lnz_candidate' depends on axioms: \[([^\]]*)\]",log)
    if "'lnz_candidate' does not depend on any axioms" in log: return "ACCEPTED"
    if len(m)==1 and set(x.strip() for x in m[0].split(",") if x.strip())<=allowed: return "ACCEPTED"
    return "UNCLASSIFIED"
def usage():
    r=resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime+r.ru_stime
def rss(pid):
    return int(re.search(r"VmHWM:\s+(\d+)",pathlib.Path(f"/proc/{pid}/status").read_text())[1])
rows=[]
def save():
    (out/"benchmark.json").write_text(json.dumps(rows,indent=2,ensure_ascii=False))
def cold(name,cmd,rep):
    p=out/"candidate.lean"
    p.write_text("import Mathlib\n"+cmd+"\n#print axioms lnz_candidate\n")
    t=time.monotonic(); cpu=usage()
    r=subprocess.run(["/usr/bin/time","-f","%M","-o",str(out/"rss.txt"),"lake","env","lean",str(p)],capture_output=True,text=True,timeout=90)
    log=r.stdout+r.stderr
    rows.append(dict(mode="fresh",case=name,rep=rep,seconds=time.monotonic()-t,cpu_seconds=usage()-cpu,peak_rss_kib=int((out/"rss.txt").read_text().splitlines()[-1]),verdict=verdict(log,r.returncode!=0),log=log,source_sha256=hashlib.sha256(cmd.encode()).hexdigest()))
    save()
def persistent(order,rep):
    t=time.monotonic(); cpu=usage()
    p=subprocess.Popen(["/usr/bin/time","-f","%M","-o",str(out/f"persistent-{rep}.rss"),"lake","env",str(pathlib.Path(os.environ["RUNNER_TEMP"])/"repl/.lake/build/bin/repl")],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=open(out/f"repl-{rep}.stderr","w"),text=True)
    def ask(obj):
        p.stdin.write(json.dumps(obj)+"\n\n");p.stdin.flush()
        lines=[]
        while True:
            line=p.stdout.readline()
            if not line: raise RuntimeError("REPL EOF")
            if not line.strip() and lines: return json.loads("".join(lines))
            if line.strip(): lines.append(line)
    try:
        base=ask({"cmd":"import Mathlib"})
        assert "env" in base and not base.get("sorries") and not any(m["severity"]=="error" for m in base.get("messages",[]))
        rows.append(dict(mode="persistent_init",rep=rep,seconds=time.monotonic()-t,launcher_peak_rss_kib=rss(p.pid),response=base));save()
        for name,cmd in order:
            t=time.monotonic()
            r=ask({"cmd":cmd+"\n#print axioms lnz_candidate","env":base["env"]})
            log="\n".join(m["data"] for m in r.get("messages",[]))
            rows.append(dict(mode="persistent",case=name,rep=rep,seconds=time.monotonic()-t,launcher_peak_rss_kib=rss(p.pid),verdict=verdict(log,any(m["severity"]=="error" for m in r.get("messages",[])),bool(r.get("sorries"))),response=r,source_sha256=hashlib.sha256(cmd.encode()).hexdigest()));save()
    finally:
        p.stdin.close()
        try: p.wait(timeout=10)
        except subprocess.TimeoutExpired: p.kill();p.wait()
        rows.append(dict(mode="persistent_total_cpu",rep=rep,cpu_seconds=usage()-cpu,peak_rss_kib=int((out/f"persistent-{rep}.rss").read_text().splitlines()[-1]),exit_code=p.returncode));save()
        assert p.returncode==0
# Preflight: preserve original sources and verdicts before timing repetitions.
import shutil
out.mkdir(exist_ok=True)
for name,statement,tactic in cases:
    cmd="theorem lnz_candidate "+statement+" := by "+tactic
    (out/f"original-{name}.lean").write_text("import Mathlib\n"+cmd+"\n#print axioms lnz_candidate\n")
    cold(name,cmd,-1)
shutil.copyfile(out/"benchmark.json",out/"preflight.json")
rows.clear()
save()
for rep in range(3):
    order=[(n,"theorem lnz_candidate "+s+" := by "+t) for n,s,t in cases]
    random.Random(20261203+rep).shuffle(order)
    if rep%2: persistent(order,rep)
    for name,cmd in order: cold(name,cmd,rep)
    if not rep%2: persistent(order,rep)
# Separate post-measurement control validation.
for rep in range(3):
    for name,_,_ in cases:
        pair=[r for r in rows if r.get("case")==name and r["rep"]==rep]
        assert len(pair)==2 and pair[0]["source_sha256"]==pair[1]["source_sha256"],pair
        assert pair[0]["verdict"]==pair[1]["verdict"] and pair[0]["verdict"]!="UNCLASSIFIED",pair
        if name.startswith("bad_"): assert all(r["verdict"]=="REJECTED" for r in pair),pair
print("REPL03_CONCORDANCE_AND_NEGATIVE_CONTROLS_PASS")
assert all(r["verdict"]=="ACCEPTED" for r in rows if r.get("case") and not r["case"].startswith("bad_")), "POSITIVE_CANDIDATE_FAILURE_PRESERVED"
