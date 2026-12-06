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
import urllib.request,urllib.parse,urllib.error,time
session="stage-oidc-"+os.environ["GITHUB_RUN_ID"]+"-"+os.environ["GITHUB_RUN_ATTEMPT"]
url=os.environ["LNZ_URL"]
def token():
    q=urllib.request.Request(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"]+"&audience="+urllib.parse.quote("lnz:"+session,safe=""),headers={"Authorization":"Bearer "+os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]})
    with urllib.request.urlopen(q,timeout=15) as f:return json.load(f)["value"]
def remote(endpoint,body,t=None,expected=200):
    q=urllib.request.Request(url+endpoint,data=canon(dict(body,sessionId=session)).encode(),headers={"Authorization":"Bearer "+(t or token()),"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(q,timeout=20) as f: status=f.status; result=json.load(f)
    except urllib.error.HTTPError as e:status=e.code;result={}
    assert status==expected,(endpoint,status,expected)
    return result
def journal(i,c,g,response=None,t=None,expected=200,replay=None):
    raw=canon(c); body=dict(seq=i,command=raw,commandHash=digest(raw),generation=g)
    if response is not None:body.update(response=canon(response),responseHash=digest(canon(response)))
    if replay is not None:body["replay"]=replay
    return remote("lnz112c_journal",body,t,expected)
from concurrent.futures import ThreadPoolExecutor
events=[]
def race(endpoint,body):
    tokens=[token(),token()]
    def attempt(t):
        try: remote(endpoint,body,t);return 200
        except AssertionError as e:
            assert e.args[0]==(endpoint,403,200),e
            return 403
    with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(attempt,tokens))
    events.append(dict(endpoint=endpoint,statuses=results))
    (p/"distributed.json").write_text(canon(events))
    assert sorted(results)==[200,403],results
race("lnz112c_oidc",{"admissionOnly":True})

a=start()
try:
    cmds=[{"cmd":"import Mathlib"},{"cmd":"theorem lnz_recovery_a (n : Nat) : n + 0 = n := by omega","env":0},{"cmd":"#print axioms lnz_recovery_a","env":1},{"cmd":"theorem lnz_recovery_b (n : Nat) : n + 0 + 0 = n := by exact (lnz_recovery_a (n + 0)).trans (lnz_recovery_a n)","env":1}]
    for i,c in enumerate(cmds):
        reserve(i,c);journal(i,c,1);r=ask(a,c)
        if i==2:audit(r,"lnz_recovery_a")
        if i<3:complete(i,r,1);journal(i,c,1,r)
    kill(a)
    time.sleep(31)
    race('lnz112c_recover',{'generation':1})
    journal(3,cmds[3],1,r,expected=403)
    with db:db.execute("UPDATE meta SET generation=2")
    try:complete(3,r,1)
    except AssertionError as e:assert str(e)=="FENCE"
    else:raise AssertionError("stale accepted")
    b=start()
    try:
        assert b.pid!=a.pid
        replay=[]
        for i,raw,h,status,response in db.execute("SELECT * FROM journal ORDER BY seq").fetchall():
            assert digest(raw)==h
            rr=ask(b,json.loads(raw))
            if status=="DONE":
                assert canon(rr)==response,(rr,response)
                replay.append(dict(seq=i,command=raw,response=canon(rr)))
            else:
                journal(i,json.loads(raw),2,rr,expected=403)
                bad=[dict(x) for x in replay];bad[0]["response"]="tampered"
                journal(i,json.loads(raw),2,rr,expected=403,replay=bad)
                journal(i,json.loads(raw),2,rr,replay=replay);complete(i,rr,2)
            if i==2:audit(rr,"lnz_recovery_a")
        c={"cmd":"#print axioms lnz_recovery_b","env":rr["env"]}
        reserve(4,c);journal(4,c,2);rr=ask(b,c);audit(rr,"lnz_recovery_b");complete(4,rr,2);journal(4,c,2,rr)
        t=token();journal(4,c,2,rr,t);journal(4,c,2,rr,t,403)
        with ThreadPoolExecutor(max_workers=2) as pool:
            duplicates=list(pool.map(lambda _:journal(4,c,2,rr),range(2)))
        assert duplicates[0]==duplicates[1]
        kill(b)
        time.sleep(31)
        race("lnz112c_recover",{"generation":2})
        journal(4,c,2,rr,expected=403)
        d=start()
        try:
            assert d.pid not in (a.pid,b.pid)
            for i,raw,h,status,response in db.execute("SELECT * FROM journal ORDER BY seq"):
                assert digest(raw)==h and canon(ask(d,json.loads(raw)))==response
            events.append(dict(pids=[a.pid,b.pid,d.pid],exits=[a.returncode,b.returncode],generation=3))
        finally:kill(d)
        (p/"distributed.json").write_text(canon(events))
        assert db.execute("SELECT calls FROM meta").fetchone()[0]==1
        (p/"recovery.json").write_text(canon({"old_pid":a.pid,"new_pid":b.pid,"exit":a.returncode,"rows":db.execute("SELECT * FROM journal ORDER BY seq").fetchall(),"meta":db.execute("SELECT * FROM meta").fetchall()}))
        print("REPL112C3_DISTRIBUTED_RECOVERY_PASS")
    finally:
        if b.poll() is None:kill(b)
finally:
    if a.poll() is None:kill(a)
