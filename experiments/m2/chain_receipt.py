"""Chain receipt pilot. Trust key must be obtained independently of receipt."""
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

def canonical(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()

def sha(b):
    return hashlib.sha256(b).hexdigest()

def payload(plan, node, source, proof, dependencies, manifest, log):
    return {"protocol":"LNZ-M2-CHAIN-1","planHash":sha(plan),"node":node,
            "sourceHash":sha(source),"proofHash":sha(proof),
            "dependencies":dependencies,"manifestHash":sha(manifest),
            "logHash":sha(log),"status":"ACCEPTED","certified":False}

def sign(p, private_key):
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/"payload"
        f.write_bytes(canonical(p))
        sig=subprocess.check_output(["openssl","pkeyutl","-sign","-rawin","-inkey",str(private_key),"-in",str(f)])
    return {"payload":p,"signature":sig.hex()}

def verify(receipt, expected, trusted_public_key):
    if set(receipt)!={"payload","signature"} or receipt["payload"]!=expected:
        raise ValueError("BINDING")
    if len(receipt["signature"])!=128:
        raise ValueError("SIGNATURE")
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/"payload"; s=Path(d)/"signature"
        f.write_bytes(canonical(expected)); s.write_bytes(bytes.fromhex(receipt["signature"]))
        r=subprocess.run(["openssl","pkeyutl","-verify","-rawin","-pubin","-inkey",str(trusted_public_key),"-in",str(f),"-sigfile",str(s)],capture_output=True)
        if r.returncode:
            raise ValueError("SIGNATURE")
    return True
