"""Offline wheel-only installation in a disposable sandbox with a read-only wheelhouse."""
from pathlib import Path
import subprocess
import sys

from packaging.requirements import Requirement
from importlib.metadata import version, PackageNotFoundError

packages = []
for line in Path("/submission/requirements.txt").read_text("utf-8-sig").splitlines():
    line = line.partition("#")[0].strip()
    if not line:
        continue
    spec = Requirement(line)
    if spec.url or spec.marker or spec.extras:
        sys.exit("Use plain package names and version specifiers only")
    try:
        if spec.specifier.contains(version(spec.name),prereleases=True):
            continue
    except PackageNotFoundError:
        pass
    packages.append(str(spec))
target = "/job/venv"
subprocess.run(["uv","venv","--offline","--system-site-packages","--python",sys.executable,target],check=True)
if packages:
    subprocess.run(["uv","pip","install","--offline","--no-index","--no-cache","--only-binary",":all:",
                    "--find-links","/wheels","--python",target+"/bin/python",
                    "--constraints","/opt/runtime.lock",*packages],check=True)
