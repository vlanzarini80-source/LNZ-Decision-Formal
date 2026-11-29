"""Bounded Mathlib source builder; context is selected from trusted registry."""
import hashlib
import re

CONTEXTS = {
    "base": "",
    "tree": """inductive T | leaf | node (l r : T)
def T.size : T → ℕ | .leaf => 1 | .node l r => 1 + l.size + r.size
def T.leaves : T → ℕ | .leaf => 1 | .node l r => l.leaves + r.leaves
""",
    "recurrence": """def a : ℕ → ℤ | 0 => 1 | 1 => 3 | (n+2) => 3 * a (n+1) - 2 * a n
""",
}
BLOCK = re.compile(r"\b(?:sorry|sorryAx|admit|axiom|unsafe|run_tac|native_decide|set_option|import|namespace|end|macro|syntax|elab|attribute|theorem|lemma|def|instance|opaque|example|open|section)\b")
IDENT = r"[A-Za-z_][A-Za-z0-9_'.]*"
SIMPLE = r"(?:rfl|omega|ring|ring_nf|norm_num|linarith|nlinarith|positivity|decide|assumption|constructor|trivial|simp|aesop)"
TACTIC = re.compile(r"(?:"+SIMPLE+r"|(?:intro|induction|cases|apply|exact|rw|refine) "+IDENT+r"(?: "+IDENT+r")*|(?:simp|rw|norm_num) \["+IDENT+r"(?:, "+IDENT+r")*\]|all_goals "+SIMPLE+r")")
def digest(s):
    return hashlib.sha256(s.encode("utf8")).hexdigest()

def build(context_id, statement, proof):
    if context_id not in CONTEXTS:
        raise ValueError("context")
    if not isinstance(statement,str) or not 1 <= len(statement) <= 12000 or not re.fullmatch(r"[\w {}():,.+\-*/%^=<>≤≥≠∀∃→↔∧∨¬∣∑ℕℤℝ×∈]+",statement):
        raise ValueError("statement grammar")
    if BLOCK.search(statement) or any(x in statement for x in (":=", "--", "/-", "-/")):
        raise ValueError("statement delimiter")
    if not isinstance(proof,str) or len(proof)>24000:
        raise ValueError("proof size")
    lines=proof.split("\n")
    if lines[0]!="by" or not 1<=len(lines)-1<=32:
        raise ValueError("proof structure")
    for line in lines[1:]:
        if not line.startswith("  ") or not TACTIC.fullmatch(line[2:]) or BLOCK.search(line):
            raise ValueError("tactic grammar")
    context="import Mathlib\nopen Finset\nset_option autoImplicit false\n"+CONTEXTS[context_id]
    prefix=context+"theorem lnz_candidate "+statement+" := by\n"
    source=prefix+proof[3:]+"\n#print axioms lnz_candidate\n"
    return source, {"contextHash":digest(context),"statementHash":digest(statement),"proofHash":digest(proof),"sourceHash":digest(source)}
