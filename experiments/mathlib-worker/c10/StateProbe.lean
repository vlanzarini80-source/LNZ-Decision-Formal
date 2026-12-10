import Mathlib
open Lean Meta Elab Tactic

-- Candidate API: must compile in pinned Lean before use.
elab "c10_probe" : tactic => do
  let goals ← getGoals
  for g in goals do
    g.withContext do
      let t ← instantiateMVars (← g.getType)
      let mut heads := t.getUsedConstants.toList.map Name.toString
      let mut hypHeads : List String := []
      for d in ← getLCtx do
        unless d.isImplementationDetail do
          let ty ← instantiateMVars d.type
          heads := heads ++ ty.getUsedConstants.toList.map Name.toString
          hypHeads := hypHeads ++ [ty.getAppFn.constName?.getD Name.anonymous |>.toString]
      let target := t.getAppFn.constName?.getD Name.anonymous |>.toString
      logInfo ("C10STATE:" ++ (toJson ([("target", toJson target), ("heads", toJson heads), ("hypHeads", toJson hypHeads), ("goalCount", toJson goals.length)])).compress)
  throwError "C10_PROBE_ONLY"
