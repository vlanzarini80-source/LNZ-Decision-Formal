import Mathlib
namespace LNZ.ExactlyOnce
structure Cell where
  response : Option Nat
  writes : Nat
  deriving DecidableEq
def complete (s : Cell) (v : Nat) : Cell :=
  match s.response with
  | none => ⟨some v, s.writes + 1⟩
  | some _ => s
def attempt (s : Cell) (v : Nat) (authorized commit : Bool) : Cell :=
  if authorized && commit then complete s v else s
theorem retry_immutable (s : Cell) (v w : Nat) :
    complete (complete s v) w = complete s v := by
  cases s with
  | mk r n => cases r <;> rfl
theorem rollback (s : Cell) (v : Nat) : attempt s v true false = s := by rfl
theorem unauthorized (s : Cell) (v : Nat) : attempt s v false true = s := by rfl
theorem first_commit (v : Nat) : complete ⟨none, 0⟩ v = ⟨some v, 1⟩ := by rfl
def run (s : Cell) (vs : List Nat) : Cell := vs.foldl complete s
theorem completed_absorbs (v n : Nat) (vs : List Nat) :
    run ⟨some v, n⟩ vs = ⟨some v, n⟩ := by
  induction vs with
  | nil => rfl
  | cons a rest ih => exact ih
theorem exactly_once (v : Nat) (vs : List Nat) :
    run ⟨none, 0⟩ (v :: vs) = ⟨some v, 1⟩ := by
  exact completed_absorbs v 1 vs
#print axioms retry_immutable
#print axioms rollback
#print axioms unauthorized
#print axioms first_commit
#print axioms completed_absorbs
#print axioms exactly_once
end LNZ.ExactlyOnce
