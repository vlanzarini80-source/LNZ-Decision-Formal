import json, hashlib, pathlib, os
p=pathlib.Path(os.environ["RUNNER_TEMP"])/"lnz-evidence"
raw=pathlib.Path("repl08-plan.json").read_bytes()
plan=json.loads(raw)
h=hashlib.sha256(raw).hexdigest()
rows=json.loads(pathlib.Path("repl08-root-candidates.json").read_text())
nodes=[]
for row in rows:
    r=row["response"]
    n=next(n for n in plan["lemmas"] if n["id"]==row["nodeId"])
    assert r["planHash"]==h and r["node"]==n and not n["dependencies"]
    assert hashlib.sha256(r["source"].encode()).hexdigest()==r["sourceHash"]
    assert r["source"]==r["context"]+"theorem "+n["id"]+" "+n["statement"]+" := "+r["proof"]+"\n"
    nodes.append([n["id"],n["dependencies"],"theorem "+n["id"]+" "+n["statement"]+" := "+r["proof"]])
assert len(nodes)==3 and len({n[0] for n in nodes})==3
r=json.loads(pathlib.Path("repl08-dependent-candidate.json").read_text())
n=next(n for n in plan["lemmas"] if n["id"]=="lnz_aux_3")
assert r["planHash"]==h and r["node"]==n
assert hashlib.sha256(r["source"].encode()).hexdigest()==r["sourceHash"]
assert r["source"]==r["context"]+"theorem "+n["id"]+" "+n["statement"]+" := "+r["proof"]+"\n"
assert r["context"]==rows[0]["response"]["context"]+"\n".join(x[2] for x in nodes[:2])+"\n"
nodes.append([n["id"],n["dependencies"],"theorem "+n["id"]+" "+n["statement"]+" := "+r["proof"]])
(p/"dependent-candidate.json").write_text(json.dumps(r))
(p/"graph-input.json").write_text(json.dumps(nodes))
(p/"provider-plan.json").write_bytes(raw)
(p/"provider-candidates.json").write_text(json.dumps(rows))

import re
candidate=pathlib.Path("repl09-final-candidate.json").read_bytes()
assert hashlib.sha1(b"blob "+str(len(candidate)).encode()+b"\x00"+candidate).hexdigest()=="cd80f2919f6ad3907d5af0c739f3c3d60ccf0795"
a=json.loads(json.loads(candidate)["raw"])
assert isinstance(a,list) and 1<=len(a)<=32
arg=r"[A-Za-z][A-Za-z0-9_]{0,63}"
app=r"lnz_aux_[1-6](?: "+arg+r"){1,8}"
grammar=r"exact (?:"+app+r"|\("+app+r"\)\.trans \("+app+r"\))"
for t in a:
    assert isinstance(t,str) and re.fullmatch(grammar,t)
    assert not re.search(r"\b(?:sorry|sorryAx|admit|axiom|unsafe|run_tac|native_decide|set_option|import|namespace|end|macro|syntax|elab|attribute|theorem|lemma|def|instance|opaque|example|open|section)\b",t)
proof="by\n"+"\n".join("  "+t for t in a)
nodes.append(["lnz_final",["lnz_aux_3","lnz_aux_4"],"theorem lnz_final "+plan["target"]+" := "+proof])
(p/"final-candidate.json").write_bytes(candidate)
(p/"graph-input.json").write_text(json.dumps(nodes))
