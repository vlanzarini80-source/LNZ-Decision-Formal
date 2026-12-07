import Mathlib
namespace LNZ
structure State where
  generation : Nat
  owner : Nat
  journal : List Nat
  deriving DecidableEq
def allowed (s : State) (g o : Nat) : Prop := g = s.generation ∧ o = s.owner
def takeover (s : State) (o : Nat) : State := { s with generation := s.generation + 1, owner := o }
def append (s : State) (g o v : Nat) : State :=
  if g = s.generation ∧ o = s.owner then { s with journal := s.journal ++ [v] } else s
def retry (s : State) (i v : Nat) : Option State :=
  if s.journal[i]? = some v then some s else none
theorem stale_fenced (s : State) (o v : Nat) :
    append (takeover s o) s.generation s.owner v = takeover s o := by
  simp [append, takeover]
theorem takeover_preserves (s : State) (o : Nat) :
    (takeover s o).journal = s.journal := rfl
theorem append_prefix (s : State) (v : Nat) :
    (append s s.generation s.owner v).journal = s.journal ++ [v] := by
  simp [append]
theorem retry_immutable (s t : State) (i v : Nat) (h : retry s i v = some t) : t = s := by
  unfold retry at h
  split at h <;> simp_all
theorem conflicting_retry (s : State) (i v : Nat) (h : s.journal[i]? ≠ some v) :
    retry s i v = none := by simp [retry, h]
#print axioms stale_fenced
#print axioms takeover_preserves
#print axioms append_prefix
#print axioms retry_immutable
#print axioms conflicting_retry
end LNZ
