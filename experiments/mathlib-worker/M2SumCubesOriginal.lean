import Mathlib
open Finset
set_option autoImplicit false
theorem lnz_aux_1 (n : ℕ) : 2 * (∑ i ∈ range (n+1), i) = n * (n+1) := by
  induction n
  norm_num [Finset.sum_range_succ]
  rw [Finset.sum_range_succ, Nat.mul_add]
  nlinarith
theorem lnz_aux_3 (n : ℕ) : (∑ i ∈ range ((n+1)+1), i)^2 = (∑ i ∈ range (n+1), i)^2 + (n+1)^3 := by
  rw [Finset.sum_range_succ]
  have h := lnz_aux_1 n
  zify at h ⊢
  linear_combination n * h + h
#print axioms lnz_aux_1
#print axioms lnz_aux_3
