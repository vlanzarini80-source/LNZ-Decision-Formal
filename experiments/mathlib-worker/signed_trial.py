import hashlib
import json
import os
import subprocess
import tempfile
import uuid
from pathlib import Path
from dynamic_source import build
from sandbox import execute, accepted

def sha(b):
    return hashlib.sha256(b).hexdigest()

def trial(q):
    required = {"requestId","context","statement","proof","contextHash","statementHash","proofHash","manifestHash"}
    if not isinstance(q,dict) or set(q)!=required:
        raise ValueError("request fields")
    if str(uuid.UUID(q["requestId"])) != q["requestId"]:
        raise ValueError("request ID")
    source, hashes = build(q["context"],q["statement"],q["proof"])
    for k in ("contextHash","statementHash","proofHash"):
        if q[k]!=hashes[k]:
            raise ValueError("binding "+k)
    manifest = sha(Path("lake-manifest.json").read_bytes())
    if manifest != q["manifestHash"]:
        raise ValueError("manifest binding")
    rc, log = execute(source, complete=True)
    status = "ACCEPTED" if accepted(rc,log) else "REJECTED" if rc==1 and "error:" in log else "UNAVAILABLE"
    key=os.environ["LNZ_SIGNING_KEY"]
    public=subprocess.check_output(["openssl","pkey","-in",key,"-pubout","-outform","DER"],timeout=10)
    version=subprocess.check_output([str(Path(os.environ["LNZ_LEAN_DIST"])/"bin/lean"),"--version"],timeout=10).decode().strip()
    evidence=dict(protocol="LNZ-MATHLIB-1",requestId=q["requestId"],context=q["context"],**hashes,manifestHash=manifest,workerCommit=os.environ["GITHUB_SHA"],imageId=os.environ["LNZ_IMAGE_ID"],leanVersion=version,worker=sha(public),status=status,exitCode=rc,log=log,logHash=sha(log.encode()),certified=False)
    payload=json.dumps(evidence,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/"payload"
        p.write_bytes(payload)
        sig=subprocess.check_output(["openssl","pkeyutl","-sign","-rawin","-inkey",key,"-in",str(p)],timeout=10)
    return {"payload":payload.decode(),"signature":sig.hex()}

if __name__=="__main__":
    import sys
    raw=sys.stdin.buffer.read(100001)
    if len(raw)>100000:
        raise ValueError("request limit")
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:
                raise ValueError("duplicate key")
            d[k]=v
        return d
    print(json.dumps(trial(json.loads(raw,object_pairs_hook=unique))))
