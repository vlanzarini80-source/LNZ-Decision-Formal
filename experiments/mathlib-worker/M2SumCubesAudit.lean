import M2SumCubesOriginal
open Lean Elab Command
run_cmd do
  let env ← getEnv
  let some (.thmInfo info) := env.find? `lnz_aux_3 | throwError "missing theorem"
  unless info.value.find? (fun e => e.isConstOf `lnz_aux_1) |>.isSome do
    throwError "M2_DEPENDENCY_NOT_FOUND"
  logInfo "M2_DEPENDENCY_PRESENT"
#print axioms lnz_aux_1
#print axioms lnz_aux_3
