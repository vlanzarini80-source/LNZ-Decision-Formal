import json, pathlib, subprocess, time, hashlib, re
root=pathlib.Path(__file__).parent
out=root/'symbolic-evidence'
out.mkdir(exist_ok=True)
rows=json.loads((root/'symbolic-corpus.json').read_text())
contexts=['variable {α : Type*} [Semigroup α]','variable {α : Type*} [Semigroup α]','variable {M : Type*} [Monoid M]','open Function\nvariable {n : ℕ}','', '', 'variable {α : Type*}', 'variable {R : Type*} [Ring R] [PartialOrder R] [IsOrderedRing R] {a b c : R}', 'variable {R : Type*} [Ring R] [PartialOrder R] [IsOrderedRing R] {a b c : R}', 'variable {R : Type*} [Ring R] [PartialOrder R] [IsOrderedRing R] {a b c : R}']
base=['rfl','simp','omega','ring','norm_num','linarith','aesop','tauto','constructor <;> aesop','intro <;> omega','intro <;> simp','intro <;> ring']
audit_code="open Lean in\npartial def lnzDeps (env : Environment) (todo : List Name) (seen : NameSet) : NameSet :=\n  match todo with\n  | [] => seen\n  | n :: rest =>\n    if seen.contains n then lnzDeps env rest seen else\n    let seen := seen.insert n\n    match env.find? n with\n    | none => lnzDeps env rest seen\n    | some ci =>\n      let deps := ci.type.getUsedConstants.toList ++ ((match ci with\n        | .opaqueInfo info => some info.value\n        | _ => ci.value?).map (fun (e : Expr) => e.getUsedConstants.toList)).getD []\n      lnzDeps env (deps ++ rest) seen\nopen Lean Elab Command in\nelab \"#lnz_audit \" root:ident \" against \" target:ident : command => do\n  let env ← getEnv\n  let deps := lnzDeps env [root.getId] {}\n  let hits := deps.toList.filter (fun n => n == target.getId || n.toString.endsWith (\".\" ++ target.getId.toString))\n  if !hits.isEmpty then throwError \"LNZ_TARGET_DEPENDENCY {hits}\"\n  logInfo \"LNZ_TRANSITIVE_CLEAR\"\n"
controls = [
 ('direct', 'theorem candidate : True := target', False),
 ('indirect', 'theorem bridge : True := target\ntheorem candidate : True := bridge', False),
 ('opaque', 'opaque bridge : True := target\ntheorem candidate : True := bridge', False),
 ('independent', 'theorem candidate : True := True.intro', True),
]
control_results=[]
fixture=out/'LNZImportedOpaque.lean'
fixture.write_text('import Mathlib\ntheorem importedTarget : True := True.intro\nopaque importedBridge : True := importedTarget\n')
q=subprocess.run(['lake','env','lean','-o',str(out/'LNZImportedOpaque.olean'),str(fixture)],cwd=root,capture_output=True,text=True,timeout=90)
(out/'imported-fixture.log').write_text(q.stdout+q.stderr)
if q.returncode: raise SystemExit('IMPORTED_FIXTURE_FAILED')
import os
os.environ['LEAN_PATH']=str(out)+os.pathsep+os.environ.get('LEAN_PATH','')
controls.append(('imported-opaque','theorem candidate : True := importedBridge',False))
for label, body, expected in controls:
 src='import Mathlib\ntheorem target : True := True.intro\n'+body+'\n'+audit_code+'\n#lnz_audit candidate against target\n'
 if label=='imported-opaque':
  src=src.replace('import Mathlib\n','import Mathlib\nimport LNZImportedOpaque\n',1).replace('against target','against importedTarget')
 p=out/('control-'+label+'.lean')
 p.write_text(src)
 q=subprocess.run(['lake','env','lean',str(p)],cwd=root,capture_output=True,text=True,timeout=90)
 log=q.stdout+q.stderr
 p.with_suffix('.log').write_text(log)
 passed=(q.returncode==0 and 'LNZ_TRANSITIVE_CLEAR' in log and 'error:' not in log) if expected else (q.returncode!=0 and 'error: LNZ_TARGET_DEPENDENCY' in log)
 control_results.append(dict(label=label,expected_clear=expected,passed=passed,exit=q.returncode))
 (out/'controls.json').write_text(json.dumps(control_results,indent=2))
if not all(x['passed'] for x in control_results):
 raise SystemExit('DEPENDENCY_CONTROLS_FAILED')

records=[]
for i,row in enumerate(rows):
 seen=set(); last=''
 for j in range(8):
  ranked=(['funext x <;> simp [Function.comp_def, mul_assoc]','classical tauto','linarith','nlinarith','constructor <;> aesop']+base) if re.search('unsolved goals|no goals|type mismatch|not definitionally equal|failed',last,re.I) else base
  tactic=next(t for t in ranked if t not in seen);seen.add(tactic)
  decl=re.sub(r'^(lemma|theorem) \w+',f'theorem lnz_trial_{i}',row['declaration'])
  src='import Mathlib\nset_option maxHeartbeats 100000\nset_option pp.proofs true\n'+contexts[i]+'\n'+decl+' := by\n  '+tactic+'\n#print axioms lnz_trial_'+str(i)+'\n#print lnz_trial_'+str(i)+'\n'
  target=row['declaration'].split()[1]
  src += audit_code + '\n#lnz_audit lnz_trial_'+str(i)+' against '+target+'\n'
  p=out/f'{i}-{j}.lean';p.write_text(src)
  start=time.monotonic()
  try:
   q=subprocess.run(['lake','env','lean',str(p)],cwd=root,capture_output=True,text=True,timeout=45)
   last=q.stdout+q.stderr; rc=q.returncode
  except subprocess.TimeoutExpired as e:
   last='TIMEOUT';rc=124
  p.with_suffix('.log').write_text(last)
  audit=re.search(r"depends on axioms: \[([^\]]*)\]",last)
  axioms=[x.strip() for x in audit.group(1).split(',')] if audit else []
  ok=rc==0 and 'LNZ_TRANSITIVE_CLEAR' in last and (bool(audit) or 'does not depend on any axioms' in last) and not re.search(r'warning:|error:|sorryAx',last) and set(axioms)<= {'propext','Classical.choice','Quot.sound'}
  records.append(dict(index=i,attempt=j,tactic=tactic,exit=rc,seconds=time.monotonic()-start,accepted=ok,axioms=axioms,source_sha256=hashlib.sha256(src.encode()).hexdigest()))
  (out/'results.json').write_text(json.dumps(records,indent=2))
  if ok:break
