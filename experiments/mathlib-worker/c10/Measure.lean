import Mathlib
open Lean Meta Elab Tactic

-- Instrument one tactic, preserving its actual proof obligations.
elab "c10_step " t:tactic : tactic => do
  let before ← getGoals
  let oldTypes ← before.mapM fun g => g.withContext do
    return (← ppExpr (← instantiateMVars (← g.getType))).pretty
  evalTactic t
  let after ← getGoals
  let newTypes ← after.mapM fun g => g.withContext do
    return (← ppExpr (← instantiateMVars (← g.getType))).pretty
  logInfo ("C10PROGRESS:" ++ (toJson ([("before", toJson oldTypes), ("after", toJson newTypes)])).compress)
