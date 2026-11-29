import json
import os
import re
import subprocess
import tempfile
import uuid
from pathlib import Path

root = Path.cwd().resolve()
lean = Path(os.environ["LNZ_LEAN_DIST"]).resolve(strict=True)
image = os.environ["LNZ_IMAGE_ID"]
assert re.fullmatch(r"sha256:[0-9a-f]{64}", image)
paths = []
for entry in (root / "lean-path.txt").read_text().strip().split(":"):
    p = Path(entry).resolve()
    if p.is_relative_to(root):
        paths.append("/project/" + str(p.relative_to(root)))
    elif p.is_relative_to(lean):
        paths.append("/opt/lean/" + str(p.relative_to(lean)))
    else:
        raise ValueError("unexpected LEAN_PATH: " + str(p))

allowed = {"propext", "Classical.choice", "Quot.sound"}
def accepted(rc, log):
    if rc != 0 or "sorry" in log.lower():
        return False
    m = re.findall(r"'lnz_candidate' depends on axioms: \[([^]]*)\]", log)
    if len(m) == 1:
        return set(x.strip() for x in m[0].split(",") if x.strip()) <= allowed
    return not m and "'lnz_candidate' does not depend on any axioms" in log

def execute(body, complete=False):
    name = "lnz-mathlib-" + uuid.uuid4().hex
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "Candidate.lean"
        source.write_text(body if complete else "import Mathlib\nset_option autoImplicit false\n" + body + "\n#print axioms lnz_candidate\n", encoding="utf8")
        source.chmod(0o644)
        cmd = ["docker", "run", "--pull=never", "--rm", "--name", name,
               "--network", "none", "--read-only", "--cap-drop", "ALL",
               "--security-opt", "no-new-privileges", "--pids-limit", "64",
               "--memory", "4g", "--memory-swap", "4g", "--cpus", "2",
               "--user", "65534:65534", "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
               "-v", str(root)+":/project:ro", "-v", str(lean)+":/opt/lean:ro",
               "-v", str(source)+":/input/Candidate.lean:ro",
               "-e", "LEAN_PATH="+":".join(paths), image,
               "/opt/lean/bin/lean", "/input/Candidate.lean"]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=120)
            return r.returncode, (r.stdout+r.stderr).decode("utf8", errors="replace")[:65536]
        except subprocess.TimeoutExpired:
            return 124, "timeout"
        finally:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=15)

# Trusted test fixtures only, never sent to the AI provider.
cases = [
    ("mathlib_positive", "theorem lnz_candidate (x : ℝ) : (x+1)^2 = x^2+2*x+1 := by ring", True),
    ("false_rejected", "theorem lnz_candidate : (0 : Nat) = 1 := by rfl", False),
    ("sorry_rejected", "theorem lnz_candidate : False := by sorry", False),
    ("axiom_rejected", "axiom injected : False\ntheorem lnz_candidate : False := injected", False),
]
results = []
for label, body, expected in cases:
    rc, log = execute(body)
    actual = accepted(rc, log)
    results.append(dict(label=label, exitCode=rc, log=log, accepted=actual, expected=expected))
    Path("preflight-results.json").write_text(json.dumps(results, indent=2))
    print(label, rc, actual, log, flush=True)
    if actual != expected or rc in (124, 125, 126, 127, 137):
        raise SystemExit("CONTROL_FAILED: " + label)
print("MATHLIB_PREFLIGHT_PASS")

from dynamic_source import build, digest
dynamic_cases = [
    ("dynamic_ring", "base", "(x : ℤ) : x + x = 2*x", "by\n  ring", True),
    ("dynamic_tree", "tree", "(t : T) : t.size = t.size", "by\n  rfl", True),
    ("dynamic_recurrence", "recurrence", "(n : ℕ) : a n = a n", "by\n  rfl", True),
    ("dynamic_false", "base", ": (1 : Nat) = 2", "by\n  rfl", False),
]
for label, context, statement, proof, expected in dynamic_cases:
    source, hashes = build(context, statement, proof)
    assert hashes["sourceHash"] == digest(source)
    rc, log = execute(source, complete=True)
    actual = accepted(rc, log)
    results.append(dict(label=label, exitCode=rc, log=log, accepted=actual, expected=expected, hashes=hashes))
    Path("preflight-results.json").write_text(json.dumps(results, indent=2))
    print(label, rc, actual, log, flush=True)
    if actual != expected or (not expected and (rc != 1 or "error:" not in log)):
        raise SystemExit("DYNAMIC_CONTROL_FAILED: " + label)
for proof in ["by\n  sorry", "by\n  native_decide", "by\n  rfl\naxiom injected : False"]:
    try:
        build("base", ": False", proof)
    except ValueError:
        continue
    raise SystemExit("FORBIDDEN_PROOF_ACCEPTED")
print("MATHLIB_DYNAMIC_PREFLIGHT_PASS")
