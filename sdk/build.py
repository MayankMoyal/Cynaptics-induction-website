"""Stage the common validator from the server source in a clean wheel build."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(dir=root) as temp:
    stage = Path(temp)
    shutil.copy(root / "pyproject.toml", stage)
    dest = stage / "cynaptics"
    dest.mkdir()
    for path in (root / "cynaptics").glob("*.py"):
        shutil.copy(path, dest)
    for name in ("manifest.schema.json", "validation.py"):
        shutil.copy(root.parent / "shared" / name, dest)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            "--no-build-isolation",
            "--no-deps",
            "--no-index",
            "-w",
            str(root / "dist"),
            ".",
        ],
        cwd=stage,
        check=True,
    )
