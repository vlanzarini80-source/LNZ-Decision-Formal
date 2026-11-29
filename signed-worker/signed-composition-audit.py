import json,os,tempfile,uuid,subprocess
from pathlib import Path
from lemma_registry import LemmaRegistry,sha
from signed_dynamic_execution import signed_dynamic_execution
from signed_composition import execute

events=[]
def save():
    Path("signed-composition-evidence.json").write_text(json.dumps(events,ensure_ascii=False,indent=2))
def check(ok,label):
    if not ok: raise AssertionError(label)
def verify(r):
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"p";s=Path(d)/"s"
        p.write_bytes(r["payload"].encode());s.write_bytes(bytes.fromhex(r["signature"]))
        return subprocess.run(["openssl","pkeyutl","-verify","-pubin","-inkey","worker-public.pem","-rawin","-in",str(p),"-sigfile",str(s)],capture_output=True,timeout=10).returncode==0
try:
    with tempfile.TemporaryDirectory() as d:
        reg=LemmaRegistry(str(Path(d)/"registry.db"),Path("worker-public.pem").read_bytes(),os.environ["LNZ_WORKER_COMMIT"],os.environ["LNZ_EXPECTED_VERSION"])
        s="(P Q : Prop) : P → Q → P"
        p="by\n  intro h\n  intro k\n  assumption"
        q=dict(protocol="LNZ-WORKER-1",requestId=str(uuid.uuid4()),statement=s,proof=p,statementHash=sha(s),proofHash=sha(p),timeoutSeconds=30)
        code,r=signed_dynamic_execution(json.dumps(q).encode(),"Bearer "+os.environ["LNZ_LEAN_WORKER_TOKEN"])
        events.append(dict(request=q,code=code,response=r));save()
        check(code==200,"lemma execution")
        key=reg.admit(s,p,json.dumps(r))
        try: reg.admit(s,p,json.dumps(dict(r,signature="0"*128)))
        except ValueError: pass
        else: raise AssertionError("forged receipt")
        root="(P Q : Prop) (h : P) : Q → P"
        graph={"ROOT":[key],key:[]}
        for label,proof,g,expected in [
            ("valid","by\n  apply lnz_lemma_0\n  assumption",graph,"ACCEPTED"),
            ("unused","by\n  intro\n  assumption",graph,"PLAN_MISMATCH"),
            ("cycle","by\n  assumption",{"ROOT":[key],key:["ROOT"]},"UNAVAILABLE"),
            ("missing","by\n  assumption",{"ROOT":["missing"],"missing":[]},"UNAVAILABLE"),
            ("invalid","by\n  rfl",graph,"UNAVAILABLE")]:
            rid=str(uuid.uuid4())
            result=execute(reg,root,proof,g,30,request_id=rid)
            events.append(dict(label=label,result=result));save()
            e=json.loads(result["payload"])
            check(verify(result),"signature")
            check(not verify(dict(result,payload=result["payload"]+" ")),"tamper")
            check(e["requestId"]==rid and e["status"]==expected,(label,e["status"],e.get("error"),e.get("exitCode"),e.get("log")))
        check(reg.db.execute("SELECT count(*) FROM attempts").fetchone()[0]==7,"persistent attempts")
        reg.close()
    print("SIGNED_COMPOSITION_REAL_LEAN_PASS")
finally: save()
