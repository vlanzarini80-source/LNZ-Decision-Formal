import copy
import json
import os
import subprocess
import tempfile
import uuid
from pathlib import Path
from dynamic_source import build
from signed_trial import trial, sha

results = []
def record(label):
    results.append(label)
    Path("signed-audit-results.json").write_text(json.dumps(results, indent=2))
    print(label, flush=True)

with tempfile.TemporaryDirectory() as tmp:
    key = Path(tmp)/"private.pem"
    pub = Path("mathlib-worker-public.pem").resolve()
    subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(key)],check=True)
    key.chmod(0o600)
    subprocess.run(["openssl","pkey","-in",str(key),"-pubout","-out",str(pub)],check=True)
    os.environ["LNZ_SIGNING_KEY"]=str(key)
    statement="(x : ℤ) : x * 3 = x + x + x"
    proof="by\n  ring"
    source, hashes=build("base",statement,proof)
    q=dict(requestId=str(uuid.uuid4()),context="base",statement=statement,proof=proof,manifestHash=sha(Path("lake-manifest.json").read_bytes()),**{k:v for k,v in hashes.items() if k!="sourceHash"})
    receipt=trial(q)
    Path("signed-mathlib-request.json").write_text(json.dumps(q,ensure_ascii=False))
    Path("signed-mathlib-receipt.json").write_text(json.dumps(receipt,ensure_ascii=False))
    def verify(r):
        p=Path(tmp)/"payload"
        s=Path(tmp)/"signature"
        p.write_bytes(r["payload"].encode())
        s.write_bytes(bytes.fromhex(r["signature"]))
        return subprocess.run(["openssl","pkeyutl","-verify","-rawin","-pubin","-inkey",str(pub),"-in",str(p),"-sigfile",str(s)],capture_output=True,timeout=10).returncode==0
    if not verify(receipt):
        raise RuntimeError("signature invalid")
    e=json.loads(receipt["payload"])
    expected=dict(protocol="LNZ-MATHLIB-1",requestId=q["requestId"],context=q["context"],**hashes,manifestHash=q["manifestHash"],workerCommit=os.environ["GITHUB_SHA"],imageId=os.environ["LNZ_IMAGE_ID"],certified=False,status="ACCEPTED",exitCode=0)
    if any(e.get(k)!=v for k,v in expected.items()) or e["logHash"]!=sha(e["log"].encode()):
        raise RuntimeError("receipt binding")
    record("SIGNED_REAL_MATHLIB_ACCEPTED")
    for field,value,error in [("statement","(x : ℤ) : x = x","binding statementHash"),("proof","by\n  rfl","binding proofHash"),("manifestHash","0"*64,"manifest binding"),("context","tree","binding contextHash")]:
        bad=dict(q,**{field:value})
        try:
            trial(bad)
        except ValueError as exc:
            if str(exc)!=error:
                raise
        else:
            raise RuntimeError("tampered request accepted: "+field)
        record("REQUEST_TAMPER_REJECTED_"+field)
    for field in ("statementHash","proofHash","manifestHash","contextHash"):
        bad=copy.deepcopy(receipt)
        payload=json.loads(bad["payload"])
        payload[field]="0"*64
        bad["payload"]=json.dumps(payload)
        if verify(bad):
            raise RuntimeError("tampered receipt accepted: "+field)
        record("RECEIPT_TAMPER_REJECTED_"+field)
    bad=dict(receipt,signature=("00" if receipt["signature"][:2]!="00" else "01")+receipt["signature"][2:])
    if verify(bad):
        raise RuntimeError("tampered signature accepted")
    record("SIGNATURE_TAMPER_REJECTED")
print("MATHLIB_SIGNED_AUDIT_PASS")
