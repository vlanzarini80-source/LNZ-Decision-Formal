import Mathlib
namespace LNZ.DatabaseIntegrity
structure Row where
  command : Nat
  generation : Nat
  response : Option Nat
  completion : Option Nat
  deriving DecidableEq
def valid (r : Row) : Prop :=
  match r.response, r.completion with
  | none, none => True
  | some _, some g => r.generation ≤ g
  | _, _ => False
def finish (r : Row) (v g : Nat) : Row :=
  if r.response.isNone && decide (r.generation ≤ g) then
    {r with response := some v, completion := some g}
  else r
theorem preserves_valid (r : Row) (v g : Nat) (h : valid r) : valid (finish r v g) := by
  unfold finish
  split
  · rename_i hc
    have hg : r.generation ≤ g := by simpa using (Bool.and_eq_true.mp hc).2
    exact hg
  · exact h
theorem immutable (r : Row) (v g x : Nat) (h : r.response = some x) :
    finish r v g = r := by simp [finish, h]
theorem identity (r : Row) (v g : Nat) :
    (finish r v g).command = r.command ∧ (finish r v g).generation = r.generation := by
  unfold finish
  split <;> simp
#print axioms preserves_valid
#print axioms immutable
#print axioms identity
end LNZ.DatabaseIntegrity
