import json
nodes=[
("tri",[], "theorem tri (n : ℕ) : 2 * (∑ i ∈ Finset.range (n+1), i) = n * (n+1) := by\n  induction n\n  · norm_num [Finset.sum_range_succ]\n  · rw [Finset.sum_range_succ, Nat.mul_add]\n    nlinarith"),
("cubeStep",[], "theorem cubeStep (n : ℕ) : (∑ i ∈ Finset.range ((n+1)+1), i^3) = (∑ i ∈ Finset.range (n+1), i^3) + (n+1)^3 := by\n  rw [Finset.sum_range_succ]"),
("squareStep",["tri"], "theorem squareStep (n : ℕ) : (∑ i ∈ Finset.range ((n+1)+1), i)^2 = (∑ i ∈ Finset.range (n+1), i)^2 + (n+1)^3 := by\n  rw [Finset.sum_range_succ]\n  have h := tri n\n  zify at h ⊢\n  linear_combination n * h + h"),
("cubeSum",["cubeStep","squareStep"], "theorem cubeSum (n : ℕ) : (∑ i ∈ Finset.range (n+1), i^3) = (∑ i ∈ Finset.range (n+1), i)^2 := by\n  induction n with\n  | zero => norm_num\n  | succ n ih =>\n    rw [cubeStep, squareStep, ih]")]

print(json.dumps(list(reversed(nodes))))
