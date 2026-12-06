import urllib.request, urllib.parse, urllib.error, time
import os,json,hashlib,subprocess,signal,pathlib,base64,socket
from concurrent.futures import ThreadPoolExecutor
def canon(x): return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def digest(x): return hashlib.sha256(x.encode()).hexdigest()
def kill(proc):
    os.killpg(proc.pid,signal.SIGKILL)
    proc.wait(timeout=10)
    assert proc.returncode == -9
    print("SIGKILL_VERIFIED",proc.pid,proc.returncode,flush=True)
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

p=pathlib.Path(os.environ["RUNNER_TEMP"])/"lnz-evidence"
events=[]
import threading
lock=threading.Lock()
def token(aud):
    q=urllib.request.Request(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"]+"&audience="+urllib.parse.quote(aud,safe=""),headers={"Authorization":"Bearer "+os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]})
    with urllib.request.urlopen(q,timeout=15) as f:return json.load(f)["value"]
t=token("lnz:discovery").split(".")[1]
job=str(json.loads(base64.urlsafe_b64decode(t+"="*(-len(t)%4)))["check_run_id"])
prefix="stage-oidc-"+os.environ["GITHUB_RUN_ID"]+"-"+os.environ["GITHUB_RUN_ATTEMPT"]+"-"
sid=prefix+job
def post(ep,s,body,expected=None):
    q=urllib.request.Request(os.environ["LNZ_URL"]+ep,data=canon(dict(body,sessionId=s)).encode(),headers={"Authorization":"Bearer "+token("lnz:"+s),"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(q,timeout=20) as f: status=f.status; result=json.load(f)
    except urllib.error.HTTPError as e:status=e.code;result=json.load(e)
    with lock:
        events.append(dict(endpoint=ep,session=s,status=status,action=body.get("action"),generation=body.get("generation"),at=time.time(),receipt=result if ep=="lnz112c3c_race" else None))
        (p/"transfer-events.json").write_text(canon(events))
    if expected is not None:assert status==expected,(ep,status,expected)
    return status,result
def journal(s,i,c,g,response=None,replay=None,expected=200):
    raw=canon(c);body=dict(seq=i,command=raw,commandHash=digest(raw),generation=g)
    if response is not None:body.update(response=canon(response),responseHash=digest(canon(response)))
    if replay is not None:body["replay"]=replay
    return post("lnz112c_journal",s,body,expected)
def peers():
    q=urllib.request.Request(os.environ["GITHUB_API_URL"]+"/repos/"+os.environ["GITHUB_REPOSITORY"]+"/actions/runs/"+os.environ["GITHUB_RUN_ID"]+"/jobs",headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"]})
    with urllib.request.urlopen(q,timeout=15) as f:return json.load(f)["jobs"]

role=os.environ["ROLE"]
for _ in range(90):
    jobs={j["name"]:str(j["id"]) for j in peers()}
    if all("worker ("+x+")" in jobs for x in "ABC"):break
    time.sleep(2)
ids={x:jobs["worker ("+x+")"] for x in "ABC"}
assert len(set(ids.values()))==3 and ids[role]==job
target=prefix+ids["A"]
proc=start()
try:
    if role=="A":
        # Wait for both peers to admit before starting the owner's lease.
        for _ in range(120):
            status,_=post("lnz112c3c_ready",sid,{"peers":[ids["B"],ids["C"]]})
            if status==200:break
            time.sleep(1)
        else:raise RuntimeError("barrier timeout")
    post("lnz112c_oidc",sid,{"admissionOnly":True},200)
    if role=="A":
        cmds=[{"cmd":"import Mathlib"},{"cmd":"theorem lnz_transfer_a (n : Nat) : n + 0 = n := by omega","env":0},{"cmd":"#print axioms lnz_transfer_a","env":1}]
        for i,c in enumerate(cmds):
            journal(sid,i,c,1);rr=ask(proc,c)
            if i==2:audit(rr,"lnz_transfer_a")
            journal(sid,i,c,1,rr)
        pending={"cmd":"theorem lnz_transfer_b (n : Nat) : n + 0 + 0 = n := by exact (lnz_transfer_a (n + 0)).trans (lnz_transfer_a n)","env":1}
        journal(sid,3,pending,1);ask(proc,pending);kill(proc)
        for _ in range(120):
            status,receipt=post("lnz112c3c_race",sid,{"action":"probe","generation":2})
            if receipt.get("outcome")=="FENCED" and receipt["observedGeneration"]==2:break
            time.sleep(1)
        else:raise RuntimeError("no fenced receipt")
        assert receipt["observedAt"]<receipt["leaseUntil"]
        journal(sid,3,pending,2,expected=403)
    else:
        for _ in range(120):
            status,receipt=post("lnz112c3c_race",target,{"action":"race","generation":1})
            if receipt.get("outcome") in ("ACQUIRED","CONFLICT"):break
            time.sleep(1)
        else:raise RuntimeError("race timeout")
        if receipt["outcome"]=="CONFLICT":
            assert status==403 and receipt["observedAt"]<receipt["leaseUntil"]
            _,probe=post("lnz112c3c_race",target,{"action":"probe","generation":2},403)
            assert probe["outcome"]=="FENCED" and probe["observedAt"]<probe["leaseUntil"]
            post("lnz112c_transfer",target,{"action":"read","generation":2},403)
        else:
            assert status==200
            _,result=post("lnz112c_transfer",target,{"action":"read","generation":2},200)
            rows=result["rows"];assert len(rows)==4
            replay=[]
            for i,row in enumerate(rows):
                assert row["seq"]==i and digest(row["command"])==row["commandHash"]
                c=json.loads(row["command"]);rr=ask(proc,c)
                if row["response"] is not None:
                    assert digest(row["response"])==row["responseHash"] and canon(rr)==row["response"]
                    replay.append(dict(seq=i,command=row["command"],response=canon(rr)))
                    if i==2:audit(rr,"lnz_transfer_a")
                else:
                    assert i==3
                    journal(target,i,c,2,rr,expected=403)
                    bad=[dict(x) for x in replay];bad[0]["response"]="tampered"
                    journal(target,i,c,2,rr,bad,403)
                    journal(target,i,c,2,rr,replay)
            c={"cmd":"#print axioms lnz_transfer_b","env":rr["env"]}
            journal(target,4,c,2);rr=ask(proc,c);audit(rr,"lnz_transfer_b");journal(target,4,c,2,rr)
            (p/"final-audit.json").write_text(canon(rr))
            (p/"postgres-replay.json").write_text(canon(rows))
    print("ROLE_COMPLETED",role,job,socket.gethostname(),flush=True)
finally:
    if proc.poll() is None:kill(proc)
