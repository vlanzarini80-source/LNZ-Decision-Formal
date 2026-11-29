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

