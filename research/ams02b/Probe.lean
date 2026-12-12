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
