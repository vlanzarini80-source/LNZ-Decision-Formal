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
