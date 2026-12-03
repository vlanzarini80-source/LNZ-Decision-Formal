import Mathlib
open Finset
set_option autoImplicit false
theorem lnz_aux_1 (n : ℕ) : (Nat.fib (n+2) : ℤ) = (Nat.fib (n+1) : ℤ) + (Nat.fib n : ℤ) := by
  simp [Nat.fib_add_two, Nat.cast_add, add_comm]
theorem lnz_aux_2 (n : ℕ) : (Nat.fib (n+3) : ℤ) * (Nat.fib (n+1) : ℤ) - (Nat.fib (n+2) : ℤ)^2 = -((Nat.fib (n+2) : ℤ) * (Nat.fib n : ℤ) - (Nat.fib (n+1) : ℤ)^2) := by
  rw [lnz_aux_1, lnz_aux_1]
  ring
#print axioms lnz_aux_1
#print axioms lnz_aux_2
