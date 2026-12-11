import Mathlib
theorem f51_swap_eq {α : Type} (a b : α) : (a = b) ↔ (b = a) := eq_comm
theorem f51_ring_shift (a b c : ℤ) : (a + c = b + c) ↔ (a = b) := by omega
theorem f51_poly_normal (a b : ℤ) : (a+b)*(a-b) = a^2-b^2 := by ring
#print axioms f51_swap_eq
#print axioms f51_ring_shift
#print axioms f51_poly_normal
