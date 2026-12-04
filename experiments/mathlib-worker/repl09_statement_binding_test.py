"""Read-only regression for the pinned REPL-09a adapter.
Usage: python check.py PATH_TO_ORIGINAL_FIXTURES PATH_TO_LEAN_4_24_0
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

original, lean = (Path(s).resolve() for s in sys.argv[1:])
version = subprocess.check_output([lean, '--version'], text=True).strip()
if "version 4.24.0," not in version:
    raise RuntimeError(f"Unexpected Lean version: {version}")
print(version)
adapter = original / 'repl09_adapter.py'
plan_file = 'repl08-plan.json'
root_file = 'repl08-root-candidates.json'
plan = json.loads((original / plan_file).read_bytes())
alt_root = '(x y : ℤ) : x + y = x + y'
alt_final = '(a b c : ℤ) : a + b + c = a + b + c'
binding_guard = 'assert r["planHash"]==h and r["node"]==n and not n["dependencies"]'

with tempfile.TemporaryDirectory(prefix='lnz-statement-binding-') as tmp:
    base = Path(tmp)
    def run(label, mutate=None):
        d = base / label
        shutil.copytree(original, d)
        (d/'lnz-evidence').mkdir()
        if mutate:
            mutate(d)
        p = subprocess.run([sys.executable, d/adapter.name], cwd=d,
                           env={**os.environ,'RUNNER_TEMP':str(d)},
                           text=True,capture_output=True,timeout=10)
        return p, d/'lnz-evidence'/'graph-input.json'
    def check_lean(name, statement, success):
        src = base / f'{name}.lean'
        src.write_text(f'import Init.Data.Int\nnotation "ℤ" => Int\ntheorem {name} {statement} := by rfl\n', encoding='utf-8')
        p = subprocess.run([lean,src.name], cwd=base,text=True,capture_output=True,timeout=20)
        if (p.returncode == 0) != success:
            raise RuntimeError(p.stdout + p.stderr)
        if not success and 'Tactic `rfl` failed' not in p.stdout+p.stderr:
            raise RuntimeError(p.stdout + p.stderr)
        print(name, 'Lean exit', p.returncode)
    def change_root(d):
        records=json.loads((d/root_file).read_bytes())
        record=next(x['response'] for x in records if x['nodeId']=='lnz_aux_1')
        record['node']['statement']=alt_root
        record['proof']='by rfl'
        record['source']=record['context']+'theorem lnz_aux_1 '+alt_root+' := by rfl\n'
        record['sourceHash']=hashlib.sha256(record['source'].encode()).hexdigest()
        (d/root_file).write_text(json.dumps(records,ensure_ascii=False),encoding='utf-8')
    def change_target(d):
        changed={**plan,'target':alt_final}
        (d/plan_file).write_text(json.dumps(changed,ensure_ascii=False),encoding='utf-8')
    check_lean('valid_other_lemma', alt_root, True)
    check_lean('valid_other_target', alt_final, True)
    check_lean('wrong_proof_for_original_target', plan['target'], False)
    p, graph = run('baseline')
    if p.returncode != 0:
        raise RuntimeError(p.stderr)
    nodes=json.loads(graph.read_bytes())
    original_proof=json.loads(json.loads((original/'repl09-final-candidate.json').read_bytes())['raw'])
    expected='theorem lnz_final '+plan['target']+' := by\n'+'\n'.join('  '+x for x in original_proof)
    assert len(nodes)==5 and nodes[-1][2]==expected
    print('ORIGINAL_ADAPTER_PASS: 5 nodes, pinned final statement and original candidate')
    for label, fn in [('valid_lemma_wrong_statement',change_root),('alternate_target_wrong_plan',change_target)]:
        p, graph = run(label,fn)
        assert p.returncode != 0 and 'AssertionError' in p.stderr and binding_guard in p.stderr
        assert not graph.exists()
        print(label,'adapter exit',p.returncode,'REJECTED before graph emission')
