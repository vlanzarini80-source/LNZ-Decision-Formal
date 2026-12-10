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
def ask(proc,cmd,allow_rejection=False):
    proc.stdin.write(canon(cmd)+"\n\n");proc.stdin.flush()
    buf=""
    while True:
        line=proc.stdout.readline()
        if not line: raise RuntimeError("EOF")
        buf+=line
        try: r=json.loads(buf);break
        except json.JSONDecodeError: pass
    if allow_rejection:return r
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
def post(ep,s,body,expected=None,jwt=None):
    q=urllib.request.Request(os.environ["LNZ_URL"]+ep,data=canon(dict(body,sessionId=s)).encode(),headers={"Authorization":"Bearer "+(jwt or token("lnz:"+s)),"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(q,timeout=20) as f: status=f.status; result=json.load(f)
    except urllib.error.HTTPError as e:status=e.code;result=json.load(e)
    with lock:
        events.append(dict(endpoint=ep,session=s,status=status,action=body.get("action"),generation=body.get("generation"),at=time.time(),receipt=result if ep=="lnz112c3c_race" else None))
        (p/"transfer-events.json").write_text(canon(events))
    if expected is not None:assert status==expected,(ep,status,expected)
    return status,result
def journal(s,i,c,g,response=None,replay=None,expected=200,fault=None):
    raw=canon(c);body=dict(seq=i,command=raw,commandHash=digest(raw),generation=g)
    if response is not None:body.update(response=canon(response),responseHash=digest(canon(response)))
    if replay is not None:body["replay"]=replay
    if fault is not None:body["fault"]=fault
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
def race(action,g,expected=None):
    return post("lnz112c3c_race",target,{"action":action,"generation":g},expected)
def wait_acquire(g):
    for _ in range(180):
        status,r=race("race",g)
        if status==200:
            assert r["outcome"]=="ACQUIRED" and r["resultingGeneration"]==g+1
            return
        time.sleep(1)
    raise RuntimeError("acquire timeout")
def renew(g):
    _,r=race("renew",g,200)
    assert r["outcome"]=="RENEWED" and r["resultingLeaseUntil"]>r["leaseUntil"]
def stale(g):
    for _ in range(180):
        _,r=race("renew",g,403)
        if r.get("outcome")=="FENCED" and r["observedGeneration"]==g:
            assert r["observedAt"]<r["leaseUntil"]
            return
        time.sleep(1)
    raise RuntimeError("fence timeout")
def replay(proc,g):
    _,result=post("lnz112c_transfer",target,{"action":"read","generation":g},200)
    rows=result["rows"];prefix_rows=[]
    for i,row in enumerate(rows):
        assert row["seq"]==i and digest(row["command"])==row["commandHash"]
        c=json.loads(row["command"]);rr=ask(proc,c)
        if row["response"] is not None:
            assert digest(row["response"])==row["responseHash"] and canon(rr)==row["response"]
            prefix_rows.append(dict(seq=i,command=row["command"],response=canon(rr)))
        else:
            assert i==len(rows)-1
            journal(target,i,c,g,rr,expected=403)
            bad=[dict(x) for x in prefix_rows];bad[0]["response"]="tampered"
            journal(target,i,c,g,rr,bad,403)
            journal(target,i,c,g,rr,prefix_rows)
    (p/"postgres-replay.json").write_text(canon(rows))
    return rr,len(rows)
def lose_worker(proc):
    # Kill the Lean process group, then the coordinator itself without notification.
    kill(proc)
    print("COORDINATOR_SELF_SIGKILL",os.getpid(),flush=True)
    os.kill(os.getpid(),signal.SIGKILL)
    raise RuntimeError("unreachable")
proc=start()
try:
    if role=="A":
        for _ in range(120):
            status,_=post("lnz112c3c_ready",sid,{"peers":[ids["B"],ids["C"]]})
            if status==200:break
            time.sleep(1)
        else:raise RuntimeError("barrier timeout")
    post("lnz112c_oidc",sid,{"admissionOnly":True},200)
    if role=="A":
        renew(1)
        cmds=[{"cmd":"import Mathlib"},{"cmd":"theorem lnz_transfer_a (n : Nat) : n + 0 = n := by omega","env":0},{"cmd":"#print axioms lnz_transfer_a","env":1}]
        for i,c in enumerate(cmds):
            journal(target,i,c,1);rr=ask(proc,c)
            if i==2:audit(rr,"lnz_transfer_a")
            journal(target,i,c,1,rr)
        pending={"cmd":"theorem lnz_transfer_b (n : Nat) : n + 0 + 0 = n := by exact (lnz_transfer_a (n + 0)).trans (lnz_transfer_a n)","env":1}
        journal(target,3,pending,1);ask(proc,pending);lose_worker(proc)
    elif role=="B":
        wait_acquire(1);renew(2)
        race("renew",1,403)
        rr,i=replay(proc,2);assert i==4
        c={"cmd":"#print axioms lnz_transfer_b","env":rr["env"]}
        journal(target,i,c,2);rr=ask(proc,c);audit(rr,"lnz_transfer_b");journal(target,i,c,2,rr)
        pending={"cmd":"theorem lnz_transfer_c (n : Nat) : n + 0 + 0 + 0 = n := by exact (lnz_transfer_b (n + 0)).trans (lnz_transfer_a n)","env":rr["env"]}
        journal(target,i+1,pending,2);ask(proc,pending);lose_worker(proc)
    else:
        wait_acquire(2);renew(3)
        race("renew",2,403)
        rr,i=replay(proc,3);assert i==6
        # Duplicate completion must not mutate the confirmed journal.
        _,snap=post("lnz112c_transfer",target,{"action":"read","generation":3},200)
        row=snap["rows"][-1]
        # Simulate lost application acknowledgement after server commit.
        t0=time.monotonic()
        journal(target,5,json.loads(row["command"]),3,json.loads(row["response"]),expected=200)
        # Discard response and retry concurrently with fresh OIDC tokens.
        def retry_case(k):
            start=time.monotonic()
            expected=200 if k%2==0 else 403
            journal(target,5,json.loads(row["command"]),3,json.loads(row["response"]) if k%2==0 else {"env":999999+k},expected=expected)
            return {"case":k,"status":expected,"seconds":time.monotonic()-start}
        with ThreadPoolExecutor(max_workers=4) as pool:
            measurements=list(pool.map(retry_case,range(12)))
        (p/"stress.json").write_text(canon({"cases":measurements,"elapsed":time.monotonic()-t0,"requests":13}))
        journal(target,5,json.loads(row["command"]),3,{"env":999999},expected=403)
        journal(target,5,json.loads(row["command"]),2,json.loads(row["response"]),expected=403)
        _,again=post("lnz112c_transfer",target,{"action":"read","generation":3},200)
        assert again["rows"]==snap["rows"]
        c={"cmd":"#print axioms lnz_transfer_c","env":rr["env"]}
        journal(target,i,c,3);rr=ask(proc,c);audit(rr,"lnz_transfer_c")
        _,before=post("lnz112c_transfer",target,{"action":"read","generation":3},200)
        journal(target,i,c,3,rr,expected=403,fault="rollback")
        _,after=post("lnz112c_transfer",target,{"action":"read","generation":3},200)
        assert before["rows"]==after["rows"] and after["rows"][-1]["response"] is None
        # Server delays its response only after the transaction commits.
        import http.client, ssl
        u=urllib.parse.urlsplit(os.environ["LNZ_URL"])
        raw=canon(c); response=canon(rr)
        body=dict(sessionId=target,seq=i,command=raw,commandHash=digest(raw),generation=3,response=response,responseHash=digest(response),fault="delayAfterCommit")
        jwt=token("lnz:"+target)
        conn=http.client.HTTPSConnection(u.hostname,u.port or 443,timeout=20,context=ssl.create_default_context())
        conn.connect()
        local=conn.sock.getsockname(); remote=conn.sock.getpeername()
        capture=p/"transport.pcap"
        cap=subprocess.Popen(["sudo","tcpdump","-i","any","-U","-n","-s","96","-w",str(capture),"tcp and host "+remote[0]+" and port "+str(local[1])+" and port "+str(remote[1])],stdout=subprocess.DEVNULL,stderr=open(p/"tcpdump.log","w"))
        time.sleep(1)
        assert cap.poll() is None
        conn.request("POST",u.path+"lnz112c_journal",body=canon(body),headers={"Authorization":"Bearer "+jwt,"Content-Type":"application/json"})
        try:
            for _ in range(30):
                _,observed=post("lnz112c_transfer",target,{"action":"read","generation":3},200)
                if observed["rows"][-1]["response"]==response:break
                time.sleep(.2)
            else:raise RuntimeError("commit not observed")
            assert conn.sock is not None
            import struct
            conn.sock.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack("ii",1,0))
        finally:
            conn.close()
            time.sleep(1)
            subprocess.run(["sudo","pkill","-INT","-f","^tcpdump -i any -U -n -s 96 -w "+str(capture)],check=True)
            cap.wait(timeout=10)
        (p/"transport-tuple.json").write_text(canon({"local":local,"remote":remote}))
        body.pop("fault")
        body.pop("sessionId")
        post("lnz112c_journal",target,body,403,jwt=jwt)
        post("lnz112c_journal",target,body,200)
        (p/"transport-fault.json").write_text(canon({"commitObservedBeforeClose":True,"clientSocketClosed":True,"sameJwt":403,"freshJwt":200,"observed":observed}))
        _,committed=post("lnz112c_transfer",target,{"action":"read","generation":3},200)
        assert committed["rows"][-1]["response"]==canon(rr)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _:journal(target,i,c,3,rr),range(8)))
        _,final=post("lnz112c_transfer",target,{"action":"read","generation":3},200)
        assert final["rows"]==committed["rows"]
        (p/"transaction-fault.json").write_text(canon({"before":before,"rollback":after,"committed":committed,"final":final}))
        (p/"final-audit.json").write_text(canon(rr))
        renew(3)
        corpus=[": ∀ n : Nat, n + 0 = n",": ∀ n : Nat, 0 + n = n",": ∀ a b : Nat, a + b = b + a",": ∀ p : Prop, p → p"]
        modes=["F0","F1","F2"]
        budget=3
        base_env=rr["env"]
        seq=i+1
        records=[]
        frozen={"corpus":corpus,"modes":modes,"budget":budget,"order":"problem-major","lean":"4.24.0","mathlib":"4.24.0","scope":"development pilot"}
        (p/"frozen-benchmark.json").write_text(canon(frozen))
        for problem,statement in enumerate(corpus):
            for mode in modes:
                name=f"lnz_bench_{problem}_{mode}"
                attempts=[]
                accepted=False
                start_case=time.monotonic()
                for _ in range(budget):
                    renew(3)
                    payload={"problem":problem,"mode":mode,"budget":budget,"generation":3,"sequence":seq}
                    tg=time.monotonic()
                    _,candidate=post("symbolic-core",target,payload,200)
                    gen_time=time.monotonic()-tg
                    assert candidate["statement"]==statement and candidate["statementHash"]==digest(statement)
                    assert candidate["name"]==name and candidate["mode"]==mode and candidate["sequence"]==seq
                    assert candidate["previousResponseHash"]==(digest(canon(attempts[-1]["response"])) if attempts else None)
                    diagnostic="\\n".join(str(m["data"]) for m in attempts[-1]["response"].get("messages",[])) if attempts and mode=="F1" else ""
                    # Compare exact diagnostic text from the prior authenticated response.
                    diagnostic=diagnostic.replace("\\n","\n")
                    assert candidate["diagnosticInputHash"]==digest(diagnostic)
                    c={"cmd":candidate["candidate"]["cmd"],"env":base_env}
                    assert c["cmd"].startswith("theorem "+name+" "+statement+" := by\n  ")
                    assert digest(c["cmd"])==candidate["candidate"]["commandHash"]
                    assert c not in [a["command"] for a in attempts]
                    tj=time.monotonic()
                    journal(target,seq,c,3)
                    jtime=time.monotonic()-tj
                    tl=time.monotonic()
                    v=ask(proc,c,allow_rejection=True)
                    ltime=time.monotonic()-tl
                    tj=time.monotonic()
                    journal(target,seq,c,3,v)
                    jtime+=time.monotonic()-tj
                    seq+=1
                    accepted=isinstance(v.get("env"),int) and not v.get("sorries") and not any(m["severity"] in ("error","warning") for m in v.get("messages",[]))
                    attempts.append({"command":c,"response":v,"candidate":candidate,"accepted":accepted,"generatorSeconds":gen_time,"leanSeconds":ltime,"journalSeconds":jtime})
                    (p/"benchmark-in-progress.json").write_text(canon({"completed":records,"problem":problem,"mode":mode,"attempts":attempts}))
                    if accepted:
                        ac={"cmd":"#print axioms "+name,"env":v["env"]}
                        journal(target,seq,ac,3)
                        av=ask(proc,ac);audit(av,name)
                        journal(target,seq,ac,3,av);seq+=1
                        break
                records.append({"problem":problem,"mode":mode,"accepted":accepted,"attempts":attempts,"axiomAudit":av if accepted else None,"wallSeconds":time.monotonic()-start_case})
                (p/"benchmark-results.json").write_text(canon(records))
        _,receipt=post("lnz112c_transfer",target,{"action":"read","generation":3},200)
        for k,row in enumerate(receipt["rows"]):
            assert row["seq"]==k and digest(row["command"])==row["commandHash"] and digest(row["response"])==row["responseHash"]
        (p/"benchmark-receipt.json").write_text(canon({"journal":receipt,"records":records,"independenceCertified":False}))

    print("ROLE_COMPLETED",role,job,socket.gethostname(),flush=True)
finally:
    if proc.poll() is None:kill(proc)
