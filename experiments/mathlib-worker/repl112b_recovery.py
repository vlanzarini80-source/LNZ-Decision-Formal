import os,json,hashlib,sqlite3,subprocess,signal,pathlib
p=pathlib.Path(os.environ["RUNNER_TEMP"])/"lnz-evidence"
db=sqlite3.connect(p/"recovery.sqlite")
db.executescript("CREATE TABLE meta(generation INTEGER,calls INTEGER); INSERT INTO meta VALUES(1,1); CREATE TABLE journal(seq INTEGER PRIMARY KEY,cmd TEXT,hash TEXT,status TEXT,response TEXT);")
def canon(x): return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def digest(x): return hashlib.sha256(x.encode()).hexdigest()
def start():
    return subprocess.Popen(["lake","env",os.environ["RUNNER_TEMP"]+"/repl/.lake/build/bin/repl"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,start_new_session=True)
def ask(proc,cmd):
    proc.stdin.write(canon(cmd)+"\n\n");proc.stdin.flush()
    buf=""
    while True:
        line=proc.stdout.readline()
        if not line: raise RuntimeError("EOF")
        buf+=line
        try: r=json.loads(buf);break
        except json.JSONDecodeError: pass
    assert isinstance(r.get("env"),int) and not r.get("sorries")
    assert not any(m["severity"] in ("error","warning") for m in r.get("messages",[])),r
    return r
def audit(r,name):
    import re
    msgs=[m["data"] for m in r.get("messages",[]) if m["severity"]=="info"]
    assert len(msgs)==1,msgs
    if msgs[0]==f"'{name}' does not depend on any axioms":return
    m=re.fullmatch(re.escape("'"+name+"'")+" depends on axioms: \\[([^\\]]*)\\]",msgs[0])
    assert m and set(x.strip() for x in m[1].split(","))<= {"propext","Classical.choice","Quot.sound"},msgs
def reserve(i,c):
    raw=canon(c)
    with db: db.execute("INSERT INTO journal VALUES(?,?,?,'SENT',NULL)",(i,raw,digest(raw)))
def complete(i,r,g):
    with db:
        assert db.execute("SELECT generation FROM meta").fetchone()[0]==g,"FENCE"
        assert db.execute("UPDATE journal SET status='DONE',response=? WHERE seq=? AND status='SENT'",(canon(r),i)).rowcount==1
def kill(proc):
    os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=10)
    assert proc.returncode==-9
a=start()
try:
    cmds=[{"cmd":"import Mathlib"},{"cmd":"theorem lnz_recovery_a (n : Nat) : n + 0 = n := by omega","env":0},{"cmd":"#print axioms lnz_recovery_a","env":1},{"cmd":"theorem lnz_recovery_b (n : Nat) : n + 0 + 0 = n := by exact (lnz_recovery_a (n + 0)).trans (lnz_recovery_a n)","env":1}]
    for i,c in enumerate(cmds):
        reserve(i,c);r=ask(a,c)
        if i==2:audit(r,"lnz_recovery_a")
        if i<3:complete(i,r,1)
    kill(a)
    with db:db.execute("UPDATE meta SET generation=2")
    try:complete(3,r,1)
    except AssertionError as e:assert str(e)=="FENCE"
    else:raise AssertionError("stale accepted")
    b=start()
    try:
        assert b.pid!=a.pid
        for i,raw,h,status,response in db.execute("SELECT * FROM journal ORDER BY seq").fetchall():
            assert digest(raw)==h
            rr=ask(b,json.loads(raw))
            if status=="DONE":assert canon(rr)==response,(rr,response)
            else:complete(i,rr,2)
            if i==2:audit(rr,"lnz_recovery_a")
        c={"cmd":"#print axioms lnz_recovery_b","env":rr["env"]}
        reserve(4,c);rr=ask(b,c);audit(rr,"lnz_recovery_b");complete(4,rr,2)
        assert db.execute("SELECT calls FROM meta").fetchone()[0]==1
        (p/"recovery.json").write_text(canon({"old_pid":a.pid,"new_pid":b.pid,"exit":a.returncode,"rows":db.execute("SELECT * FROM journal ORDER BY seq").fetchall(),"meta":db.execute("SELECT * FROM meta").fetchall()}))
        print("REPL112B_LOCAL_RECOVERY_PASS")
    finally:kill(b)
finally:
    if a.poll() is None:kill(a)
