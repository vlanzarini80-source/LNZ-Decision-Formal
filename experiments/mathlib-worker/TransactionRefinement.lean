import ExactlyOnce
namespace LNZ.Refinement
open LNZ.ExactlyOnce
structure Row where
  response : Option Nat
  writes : Nat
  generation : Nat
  completion : Option Nat
  deriving DecidableEq
def project (r : Row) : Cell := ⟨r.response,r.writes⟩
def step (r : Row) (v g : Nat) (auth lease fresh commit : Bool) : Row :=
  if auth && lease && fresh && commit && decide (r.generation ≤ g) then
    match r.response with
    | none => {r with response := some v, writes := r.writes + 1, completion := some g}
    | some _ => r
  else r
theorem refinement (r : Row) (v g : Nat) (a l f c : Bool) :
    project (step r v g a l f c) =
      attempt (project r) v (a && l && f && decide (r.generation ≤ g)) c := by
  cases a <;> cases l <;> cases f <;> cases c <;>
    by_cases h : r.generation ≤ g <;>
    cases hr : r.response <;>
    simp [step, project, attempt, complete, h, hr]
theorem rollback (r : Row) (v g : Nat) (a l f : Bool) :
    step r v g a l f false = r := by
  simp [step]
theorem fenced (r : Row) (v g : Nat) (a f c : Bool) :
    step r v g a false f c = r := by simp [step]
theorem replay (r : Row) (v g : Nat) (a l c : Bool) :
    step r v g a l false c = r := by simp [step]
theorem completed_immutable (r : Row) (v g x : Nat) (a l f c : Bool)
    (h : r.response = some x) : step r v g a l f c = r := by
  simp [step, h]
#print axioms refinement
#print axioms rollback
#print axioms fenced
#print axioms replay
#print axioms completed_immutable
end LNZ.Refinement
