import Mathlib
import Lean

namespace AMS02b

/-- Conservative external cache key: an opaque snapshot ID is valid only
within its originating session and immutable environment. No claim of
structural equivalence between independently created Lean snapshots. -/
structure Key where
  session : Nat
  snapshot : Nat
  environment : Nat
  budget : Nat
  continuation : Nat
  deriving DecidableEq, BEq, Repr

def reusable (a b : Key) : Bool := decide (a = b)

theorem reusable_sound (a b : Key) (h : reusable a b = true) : a = b := by
  simpa [reusable] using h

open Lean Elab Tactic in
elab "ams_snapshot_probe" : tactic => do
  let before ← getGoals
  let saved ← Tactic.saveState
  evalTactic (← `(tactic| intro))
  saved.restore
  let after ← getGoals
  unless before == after do
    throwError "snapshot restore changed goal IDs"

example : ∀ n : Nat, n = n := by
  ams_snapshot_probe
  intro n
  rfl

def base : Key := ⟨1,2,3,4,5⟩
#eval reusable base base
#eval reusable base {base with session := 2}
#eval reusable base {base with snapshot := 3}
#eval reusable base {base with environment := 4}
#eval reusable base {base with budget := 5}
#eval reusable base {base with continuation := 6}

#print axioms reusable_sound
end AMS02b

namespace AMS02c
open Lean Meta Elab Tactic

-- Deliberately conservative: only explicit immutable snapshot identity
-- authorizes reuse. Diagnostic observations below never authorize a merge.
def lookup (bucket : List AMS02b.Key) (k : AMS02b.Key) : Bool :=
  bucket.any (fun x => AMS02b.reusable x k)

example : lookup [AMS02b.base] {AMS02b.base with budget := 0} = false := by decide
example : lookup [AMS02b.base] {AMS02b.base with snapshot := 99} = false := by decide
example : lookup [AMS02b.base] AMS02b.base = true := by decide

elab "ams_real_mvars" : tactic => do
  let saved ← Tactic.saveState
  let goal ← getMainGoal
  goal.withContext do
    let a ← mkFreshExprMVar (some (mkConst ``Nat))
    let b ← mkFreshExprMVar (some (mkConst ``Nat))
    let ai := a.mvarId!
    let bi := b.mvarId!
    let m0 ← getMCtx
    unless (m0.decls.find? ai).isSome do
      throwError "missing declaration"
    unless !(← ai.isAssigned) do
      throwError "unexpected initial assignment"
    ai.assign (mkNatLit 17)
    unless (← ai.isAssigned) do
      throwError "assignment not recorded"
    let m1 ← getMCtx
    unless (m1.eAssignment.find? ai).isSome do
      throwError "expression assignment missing"
    let c ← mkFreshExprMVar (some (mkConst ``Nat))
    assignDelayedMVar c.mvarId! #[] bi
    let some d ← getDelayedMVarAssignment? c.mvarId! | throwError "delayed assignment missing"
    unless d.mvarIdPending == bi && d.fvars.isEmpty do
      throwError "delayed assignment mismatch"
    logInfo "AMS02c real declaration/expression/delayed assignment probes accepted"
  saved.restore

theorem real_probe : ∀ n : Nat, n = n := by
  intro n
  ams_real_mvars
  rfl

#print axioms real_probe
end AMS02c

namespace AMS02cExtended
open Lean Meta Elab Tactic

elab "ams_context_checks" : tactic => do
  let saved ← Tactic.saveState
  let g ← getMainGoal
  g.withContext do
    let before ← getMCtx
    let u ← mkFreshLevelMVar
    match u with
    | .mvar uid =>
      let mc ← getMCtx
      unless (mc.lDepth.find? uid).isSome do
        throwError "missing universe depth"
      assignLevelMVar uid .zero
      unless (← isLevelMVarAssigned uid) do
        throwError "missing universe assignment"
      unless ( (← getMCtx).lAssignment.find? uid).isSome do
        throwError "missing universe assignment table entry"
    | _ => throwError "expected fresh universe metavariable"
    let x ← mkFreshExprMVar (some (mkConst ``Nat)) (userName := `ams_probe_named)
    let after ← getMCtx
    unless after.mvarCounter > before.mvarCounter do
      throwError "counter did not advance"
    unless after.userNames.find? `ams_probe_named == some x.mvarId! do
      throwError "user name index mismatch"
    let localBefore ← getLCtx
    withLocalDeclD `ams_extra (mkConst ``Nat) fun f => do
      let localAfter ← getLCtx
      unless (localAfter.find? f.fvarId!).isSome do
        throwError "missing local declaration"
      unless (localBefore.find? f.fvarId!).isNone do
        throwError "local context failed to distinguish fresh variable"
  saved.restore

theorem context_probe (n : Nat) : n = n := by
  ams_context_checks
  rfl

#print axioms context_probe
end AMS02cExtended
