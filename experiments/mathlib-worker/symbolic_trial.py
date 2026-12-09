import json, pathlib, subprocess, time, hashlib, re
root=pathlib.Path(__file__).parent
out=root/'symbolic-evidence'
out.mkdir(exist_ok=True)
rows=json.loads((root/'symbolic-corpus.json').read_text())
contexts=['variable {α : Type*} [Semigroup α]','variable {α : Type*} [Semigroup α]','variable {M : Type*} [Monoid M]','open Function\nvariable {n : ℕ}','', '', 'variable {α : Type*}', 'variable {R : Type*} [Ring R] [PartialOrder R] [IsOrderedRing R] {a b c : R}', 'variable {R : Type*} [Ring R] [PartialOrder R] [IsOrderedRing R] {a b c : R}', 'variable {R : Type*} [Ring R] [PartialOrder R] [IsOrderedRing R] {a b c : R}']
base=['rfl','simp','omega','ring','norm_num','linarith','aesop','tauto','constructor <;> aesop','intro <;> omega','intro <;> simp','intro <;> ring']
records=[]
for i,row in enumerate(rows):
 seen=set(); last=''
 for j in range(8):
  ranked=(['funext x <;> simp [Function.comp_def, mul_assoc]','classical tauto','linarith','nlinarith','constructor <;> aesop']+base) if re.search('unsolved goals|no goals|type mismatch|not definitionally equal|failed',last,re.I) else base
  tactic=next(t for t in ranked if t not in seen);seen.add(tactic)
  decl=re.sub(r'^(lemma|theorem) \w+',f'theorem lnz_trial_{i}',row['declaration'])
  src='import Mathlib\nset_option maxHeartbeats 100000\nset_option pp.proofs true\n'+contexts[i]+'\n'+decl+' := by\n  '+tactic+'\n#print axioms lnz_trial_'+str(i)+'\n#print lnz_trial_'+str(i)+'\n'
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
  ok=rc==0 and (bool(audit) or 'does not depend on any axioms' in last) and not re.search(r'warning:|error:|sorryAx',last) and set(axioms)<= {'propext','Classical.choice','Quot.sound'}
  records.append(dict(index=i,attempt=j,tactic=tactic,exit=rc,seconds=time.monotonic()-start,accepted=ok,axioms=axioms,source_sha256=hashlib.sha256(src.encode()).hexdigest()))
  (out/'results.json').write_text(json.dumps(records,indent=2))
  if ok:break
