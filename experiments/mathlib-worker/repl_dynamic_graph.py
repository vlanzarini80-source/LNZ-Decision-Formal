import os, sys, json, hashlib, pathlib, subprocess, signal, re, time
out=pathlib.Path(os.environ["RUNNER_TEMP"])/"lnz-evidence"
journal=out/"graph.jsonl"
def canon(x): return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def digest(x): return hashlib.sha256(canon(x)).hexdigest()
def topo(nodes):
    by={}
    for n,d,s in nodes:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*",n) or n in by or len(set(d))!=len(d): raise ValueError("invalid node")
        by[n]=(n,d,s)
    if any(x not in by for n,d,s in nodes for x in d): raise ValueError("missing dependency")
    done=set(); ordered=[]
    while len(done)<len(by):
        ready=[v for n,v in sorted(by.items()) if n not in done and set(v[1])<=done]
        if not ready: raise ValueError("cycle")
        for v in ready: ordered.append(v);done.add(v[0])
    return ordered
def sign(data):
    p=out/"sign-input.tmp";p.write_bytes(data)
    return subprocess.check_output(["openssl","pkeyutl","-sign","-rawin","-inkey",os.environ["GRAPH_KEY"],"-in",str(p)]).hex()
def verify(data,sig):
    p=out/"verify-input.tmp";q=out/"verify-signature.tmp"
    p.write_bytes(data);q.write_bytes(bytes.fromhex(sig))
    return subprocess.run(["openssl","pkeyutl","-verify","-rawin","-pubin","-inkey",str(out/"graph-public.pem"),"-in",str(p),"-sigfile",str(q)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
def append(path,obj):
    with path.open("ab") as f:
        f.write(canon(obj)+b"\n");f.flush();os.fsync(f.fileno())
def event(**obj): append(out/"graph-events.jsonl",obj)
def validate(records,head):
    prev="0"*64
    for r in records:
        assert set(r)=={"payload","sha256","signature"}
        x=r["payload"]
        assert x["previous"]==prev and digest(x)==r["sha256"]
        assert verify(canon(x),r["signature"])
        prev=r["sha256"]
    assert records and prev==head
    return topo([(r["payload"]["id"],r["payload"]["deps"],r["payload"]["source"]) for r in records])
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
        nodes=validate(records,sys.argv[2]) if mode=="recover" else topo(json.loads(pathlib.Path(sys.argv[2]).read_text()))
        for name,deps,source in nodes:
            env=ask(source+"\n#print axioms "+name,env,audit=name)
            if mode=="build":
                x=dict(id=name,deps=deps,source=source,previous=prev);prev=digest(x)
                append(journal,dict(payload=x,sha256=prev,signature=sign(canon(x))))
        # Inspect actual kernel proof expressions, not tactic text.
        pairs=", ".join("(`"+n+", ["+", ".join("`"+d for d in deps)+"])" for n,deps,s in nodes)
        names=", ".join("`"+n for n,d,s in nodes)
        env=ask("""open Lean Elab Command in
run_cmd do
  let env ← getEnv
  for (name, deps) in ["""+pairs+"""] do
    let some (.thmInfo info) := env.find? name | throwError "missing theorem"
    for candidate in ["""+names+"""] do
      let actual := (info.value.find? (fun e => e.isConstOf candidate)).isSome
      unless actual == deps.contains candidate do
        throwError "dependency mismatch {name} {candidate}"
    logInfo m!"GRAPH_DEPENDENCY_OK {name}"
""",env)
        bad=ask("theorem invalidGraph : (0 : Nat) = 1 := by omega",env,negative=True)
        if bad is not None:
            try:ask("#check "+nodes[-1][0],bad)
            except PermissionError:pass
            else:raise AssertionError("quarantine failed")
        else:event(mode=mode,no_rejected_handle=True)
        ask("#print axioms "+nodes[-1][0],env,audit=nodes[-1][0])
        if mode=="build":
            # Kill supervisor and its worker together; parent retains committed journal head.
            event(mode=mode,committed_head=prev)
            os.killpg(os.getpgrp(),signal.SIGKILL)
        p.stdin.close();p.wait(timeout=10);assert p.returncode==0
    finally:
        if p.poll() is None:p.kill();p.wait()
if len(sys.argv)>1 and sys.argv[1] in {"build","recover"}:worker(sys.argv[1]);sys.exit(0)
assert not journal.exists()
key=pathlib.Path(os.environ["RUNNER_TEMP"])/"graph-private.pem"
subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(key)],check=True)
key.chmod(0o600)
os.environ["GRAPH_KEY"]=str(key)
subprocess.run(["openssl","pkey","-in",str(key),"-pubout","-out",str(out/"graph-public.pem")],check=True)
def launch(*args):
    return subprocess.run([sys.executable,__file__,*args],start_new_session=True,timeout=240).returncode
rc=launch("build",sys.argv[1]);event(supervisor_exit=rc);assert rc==-9
records=[json.loads(l) for l in journal.read_text().splitlines()]
events=[json.loads(l) for l in (out/"graph-events.jsonl").read_text().splitlines()]
head=[e["committed_head"] for e in events if "committed_head" in e][0]
valid=validate(records,head)
for label,graph in [("cycle",[("a",["b"],""),("b",["a"],"")]),("missing",[("a",["b"],"")]),("duplicate",[("a",[],""),("a",[],"")])]:
    try:topo(graph)
    except ValueError:event(tamper=label,rejected=True)
    else:raise AssertionError(label)
import copy
for label in ["source","dependency","hash","order","truncate","rehash","signature"]:
    r=copy.deepcopy(records)
    if label=="source":r[0]["payload"]["source"]+=" "
    elif label=="dependency":r[2]["payload"]["deps"]=["tampered_missing_dependency"]
    elif label=="hash":r[0]["sha256"]="0"*64
    elif label=="order":r[0],r[1]=r[1],r[0]
    elif label=="truncate":r.pop()
    elif label=="signature":r[0]["signature"]="00"*64
    else:
        r[0]["payload"]["source"]+=" "
        prev="0"*64
        for item in r:
            item["payload"]["previous"]=prev;prev=digest(item["payload"]);item["sha256"]=prev
    try:validate(r,head)
    except AssertionError:event(tamper=label,rejected=True)
    else:raise AssertionError("tamper accepted: "+label)
rc=launch("recover",head);event(recovery_exit=rc);assert rc==0
event(result="REPL07_DYNAMIC_GRAPH_PASS",head=head)
print("REPL07_DYNAMIC_GRAPH_PASS")
