import os,json,urllib.request,urllib.parse,subprocess,signal,pathlib,time
out=pathlib.Path(os.environ["RUNNER_TEMP"])/"lnz-evidence"
url="https://lnz-engine.floot.app/_api/lnz_repl10c_bridge"
def post(body,token):
    req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=20) as r:return json.load(r)
try:post({"sequence":0},"invalid")
except urllib.error.HTTPError as e:assert e.code==403
else:raise AssertionError("unauthenticated accepted")
req=urllib.request.Request(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"]+"&audience=lnz-repl10c",headers={"Authorization":"Bearer "+os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]})
with urllib.request.urlopen(req,timeout=15) as r:token=json.load(r)["value"]
p=subprocess.Popen(["lake","env",str(pathlib.Path(os.environ["RUNNER_TEMP"])/"repl/.lake/build/bin/repl")],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
def alarm(*a):raise TimeoutError("Lean")
signal.signal(signal.SIGALRM,alarm)
body={"sequence":0}
try:
    for i in range(5):
        reply=post(body,token)
        with (out/"bridge.jsonl").open("a") as f:
            f.write(json.dumps({"pid":p.pid,"request":body,"reply":reply})+"\n");f.flush();os.fsync(f.fileno())
        assert reply["sequence"]==i+1
        if reply["command"] is None:
            assert i==4
            break
        q={"cmd":reply["command"]}
        if i:q["env"]=body["response"]["env"]
        signal.alarm(45)
        try:
            p.stdin.write(json.dumps(q)+"\n\n");p.stdin.flush();lines=[]
            while True:
                line=p.stdout.readline()
                if not line:raise RuntimeError("EOF")
                if not line.strip() and lines:break
                if line.strip():lines.append(line)
            r=json.loads("".join(lines))
        finally:signal.alarm(0)
        with (out/"bridge-responses.jsonl").open("a") as f:
            f.write(json.dumps({"pid":p.pid,"command":q,"response":r})+"\n");f.flush();os.fsync(f.fileno())
        assert not r.get("sorries") and not any(m["severity"] in ("error","warning") for m in r.get("messages",[])), r
        body={"sequence":i+1,"response":r}
    try:post(body,token)
    except urllib.error.HTTPError as e:assert e.code==403
    else:raise AssertionError("replay accepted")
    print("BRIDGE_TRANSPORT_PASS")
finally:
    p.kill();p.wait()

# Real blocked read on the actual REPL pipe, with no command submitted.
p=subprocess.Popen(["lake","env",str(pathlib.Path(os.environ["RUNNER_TEMP"])/"repl/.lake/build/bin/repl")],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,start_new_session=True)
started=time.monotonic()
expired=False
try:
    signal.alarm(2)
    try:
        p.stdout.readline()
    except TimeoutError:
        expired=True
    finally:
        signal.alarm(0)
    elapsed=time.monotonic()-started
    assert expired and 1.8<=elapsed<=5, (expired,elapsed)
finally:
    os.killpg(p.pid,signal.SIGKILL)
    p.wait(timeout=5)
result={"expired":expired,"elapsed_seconds":elapsed,"pid":p.pid,"exit_code":p.returncode,"kind":"idle_real_repl_pipe_timeout"}
assert p.returncode==-9
(out/"timeout-test.json").write_text(json.dumps(result))
print("BRIDGE_TIMEOUT_PASS",json.dumps(result))
