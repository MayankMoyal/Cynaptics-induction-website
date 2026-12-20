"""Worker entry point. No student modules are imported."""
import hashlib
import json
import sys
from pathlib import Path

if sys.platform == "linux":
    import resource
    resource.setrlimit(resource.RLIMIT_CPU,(25,26))
    resource.setrlimit(resource.RLIMIT_AS,(768*1024**2,)*2)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))

from shared.validation import extract
from shared.fingerprint import fingerprint

archive, output = map(Path,sys.argv[1:])
try:
    manifest, warnings = extract(archive,output)
    result = fingerprint(output,manifest)
    # Only this subtree is exposed as a read-only bind mount.
    output.chmod(0o755)
    for item in output.rglob("*"):
        item.chmod(0o755 if item.is_dir() else 0o644)
    with archive.open("rb") as f:
        result["zip_sha256"] = hashlib.file_digest(f,"sha256").hexdigest()
    print(json.dumps(dict(result,warnings=warnings)))
except Exception as exc:
    print(json.dumps({"error":str(exc)[:200] if type(exc) is ValueError else "Invalid archive, code or manifest"}))
    sys.exit(1)
