import copy
import json
import re
import subprocess
import tempfile
from pathlib import Path
from chain_receipt import canonical, sha, payload, sign, verify

root=Path(__file__).resolve().parents[1]/"mathlib-worker"
source=(root/"M2CassiniOriginal.lean").read_bytes()
assert sha(source)=="92598ee9bc1b87d911317e7ff312245864d5a60d72cb81e39c9d84e6f58deefa"
manifest=(root/"lake-manifest.json").read_bytes()
assert sha(manifest)=="a7dffe9121423308f7d5688fad8a22262bd93a228911ca2aa76b9f030723880e"
log=(root/"m2-original.log").read_bytes()
audit=(root/"m2-dependency.log").read_bytes()
assert b"M2_DEPENDENCY_PRESENT" in audit
assert b"sorry" not in (log+audit).lower()
nodes=[]
for name in ("lnz_aux_1","lnz_aux_2"):
    m=re.search(rb"theorem "+name.encode()+rb" (.*?) := (by\n.*?)(?=\ntheorem |\n#print)",source,re.S)
    assert m
    report=re.findall(rb"'"+name.encode()+rb"' depends on axioms: \[([^\]]*)\]",log)
    assert len(report)==1 and set(x.strip() for x in report[0].split(b",")) <= {b"propext",b"Quot.sound",b"Classical.choice"}
    nodes.append((name,m[1].decode(),m[2]))
# Replay descriptor, not the original AI-generated plan.
plan=canonical({"kind":"replay","nodes":[{"id":n,"statement":s,"dependencies":[] if i==0 else ["lnz_aux_1"]} for i,(n,s,p) in enumerate(nodes)]})
out=root/"m2-chain-evidence"
out.mkdir(exist_ok=True)
(out/"replay-plan.json").write_bytes(plan)
with tempfile.TemporaryDirectory() as d:
    key=Path(d)/"key.pem"; pub=out/"public.pem"
    subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(key)],check=True)
    subprocess.run(["openssl","pkey","-in",str(key),"-pubout","-out",str(pub)],check=True)
    deps=[]
    for name,statement,proof in nodes:
        expected=payload(plan,{"id":name,"statement":statement},source,proof,deps,manifest,log+audit)
        receipt=sign(expected,key)
        assert verify(receipt,expected,pub)
        (out/(name+".json")).write_bytes(canonical(receipt))
        for field in ("planHash","sourceHash","proofHash","dependencies","manifestHash","logHash","node","status"):
            bad=copy.deepcopy(receipt); bad["payload"][field]=None
            try: verify(bad,expected,pub)
            except ValueError: pass
            else: raise AssertionError("tamper accepted "+field)
        bad=copy.deepcopy(receipt); bad["signature"]="00"*64
        try: verify(bad,expected,pub)
        except ValueError: pass
        else: raise AssertionError("bad signature accepted")
        deps=[{"id":name,"receiptHash":sha(canonical(receipt)),"proofHash":sha(proof)}]
    print("M2_CHAIN_REPLAY_SIGNATURE_PASS")
    print("M2_CHAIN_TAMPER_REJECTION_PASS")
