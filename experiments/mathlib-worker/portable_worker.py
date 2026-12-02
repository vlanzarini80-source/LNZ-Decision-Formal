"""Local CLI pilot. No GitHub Actions runtime or network dispatch required."""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = "a7dffe9121423308f7d5688fad8a22262bd93a228911ca2aa76b9f030723880e"
LEAN_COMMIT = "797c613eb9b6d4ec95db23e3e00af9ac6657f24b"

def main():
    os.chdir(ROOT)
    if hashlib.sha256(Path("lake-manifest.json").read_bytes()).hexdigest() != MANIFEST:
        raise ValueError("manifest mismatch")
    lean = Path(os.environ["LNZ_LEAN_DIST"]).resolve(strict=True)
    version = subprocess.check_output([str(lean / "bin/lean"), "--version"], timeout=10).decode()
    if "4.24.0" not in version or LEAN_COMMIT[:12] not in version:
        raise ValueError("Lean version mismatch")
    image = os.environ["LNZ_IMAGE_ID"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise ValueError("immutable image ID required")
    subprocess.run(["docker", "image", "inspect", image], check=True, stdout=subprocess.DEVNULL, timeout=10)
    key = Path(os.environ["LNZ_SIGNING_KEY"]).resolve(strict=True)
    if not key.is_file() or key.stat().st_mode & 0o077:
        raise ValueError("private signing key permissions")
    if key.is_relative_to(ROOT) or key.is_relative_to(lean):
        raise ValueError("signing key must be outside mounted directories")
    os.environ["LNZ_SIGNING_KEY"] = str(key)
    if subprocess.check_output(["git","status","--porcelain","--untracked-files=no"],timeout=10).strip():
        raise ValueError("tracked source modified")
    os.environ["GITHUB_SHA"] = subprocess.check_output(["git","rev-parse","HEAD"],timeout=10).decode().strip()
    raw = sys.stdin.buffer.read(100001)
    if len(raw)>100000:
        raise ValueError("request limit")
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result:
                raise ValueError("duplicate key")
            result[k]=v
        return result
    from signed_trial import trial
    print(json.dumps(trial(json.loads(raw,object_pairs_hook=unique))))

if __name__ == "__main__":
    main()
