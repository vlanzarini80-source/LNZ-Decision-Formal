"""Experimental plan validator. Not a Lean verifier or AI provider."""
import hashlib
import json
import re

def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()

def validate_plan(plan, target):
    if not isinstance(plan, dict) or set(plan) != {"target", "strategy", "lemmas"}:
        raise ValueError("PLAN_SCHEMA")
    if plan["target"] != target:
        raise ValueError("TARGET_CHANGED")
    if not isinstance(plan["strategy"], str) or not 1 <= len(plan["strategy"]) <= 256:
        raise ValueError("STRATEGY")
    nodes = plan["lemmas"]
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= 6:
        raise ValueError("LEMMA_BUDGET")
    seen = set()
    for node in nodes:
        if not isinstance(node, dict) or set(node) != {"id", "statement", "dependencies"}:
            raise ValueError("NODE_SCHEMA")
        name, statement, deps = node["id"], node["statement"], node["dependencies"]
        if not isinstance(name, str) or not re.fullmatch(r"lnz_aux_[1-6]", name) or name in seen:
            raise ValueError("NODE_ID")
        if not isinstance(statement, str) or not 1 <= len(statement) <= 2000 or "\n" in statement or "\r" in statement:
            raise ValueError("STATEMENT")
        if statement.strip() == target.strip():
            raise ValueError("TARGET_AS_LEMMA")
        if not isinstance(deps, list) or any(not isinstance(d, str) or d not in seen for d in deps) or len(set(deps)) != len(deps):
            raise ValueError("DEPENDENCY_ORDER")
        seen.add(name)
    return digest(plan)

def ready_nodes(plan, target, accepted):
    """accepted is trusted verifier-adapter output, NOT model output.
    This pilot checks binding only; it does not authenticate receipts."""
    plan_hash = validate_plan(plan, target)
    verified = set()
    ready = []
    for node in plan["lemmas"]:
        name = node["id"]
        deps = node["dependencies"]
        if not set(deps) <= verified:
            continue
        evidence = accepted.get(name)
        if evidence is None:
            ready.append(name)
        elif evidence == {"planHash": plan_hash, "nodeHash": digest(node), "status": "ACCEPTED"}:
            verified.add(name)
        else:
            raise ValueError("EVIDENCE_MISMATCH")
    return {"ready": ready, "verified": sorted(verified),
            "compositionReady": len(verified) == len(plan["lemmas"])}
