"""Advisory checker for code you own. A venv is not a security sandbox."""
import argparse
import csv
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile

import psutil

BASE = Path(__file__).resolve().parent
if not (BASE/"shared").exists():
    sys.path.insert(0,str(BASE.parent))
from shared.validation import extract, WEIGHTS
from shared.fingerprint import fingerprint


def check(source: Path, reuse: bool, report: dict):
    warnings = report["warnings"]
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder)
        if source.is_dir():
            archive = temp/"submission.zip"
            with ZipFile(archive,"w") as z:
                for p in source.rglob("*"):
                    if p.is_symlink():
                        raise ValueError("Symlink rejected")
                    if p.is_file():
                        z.write(p,p.relative_to(source))
            source = archive
        root = temp/"submission"
        manifest, notes = extract(source,root)
        warnings.extend(notes)
        report["submission_uuid"] = fingerprint(root,manifest)["submission_uuid"]
        size = sum(p.stat().st_size for p in root.rglob("*") if p.suffix in WEIGHTS)
        report["weights_bytes"] = size
        for p in root.rglob("*.py"):
            for pattern in (r"cuda:0",r"requests\.|urllib\.|socket\.",r"subprocess|os\.system",r"""['"](?:/|[a-zA-Z]:\\)"""):
                if re.search(pattern,p.read_text("utf-8-sig")):
                    warnings.append(f"Review {p.name} for {pattern}")
        python = Path(sys.executable)
        if not reuse:
            env = temp/"env"
            subprocess.run(["uv","venv","--no-python-downloads","--python",str(python),str(env)],check=True)
            python = env/("Scripts/python.exe" if os.name=="nt" else "bin/python")
            subprocess.run(["uv","pip","install","--python",str(python),"-r","requirements.txt","pillow"],
                           cwd=root,check=True,timeout=600)
        versions = json.loads((BASE/"allowed_versions.json").read_text())
        actual = json.loads(subprocess.check_output([str(python),"-c",
            "import json,importlib.metadata as m;print(json.dumps({p.name.lower():p.version for p in m.distributions()}))"]))
        for pkg,allowed in versions.items():
            if pkg in actual and (not allowed or actual[pkg] not in allowed):
                warnings.append(f"{pkg} {actual[pkg]} has no confirmed server match")
        env = dict(os.environ,SUBMISSION_DIR=str(root),OUTPUT_DIR=str(temp),DEVICE="cpu",
                   TEST_DATA_DIR=str(BASE/"sample_data"),CHECK_LOCAL="1")
        with (temp/"run.log").open("w") as log, subprocess.Popen(
                [str(python),str(BASE/"local_harness.py")],env=env,
                stdout=log,stderr=subprocess.STDOUT) as proc:
            child = psutil.Process(proc.pid)
            peak = 0
            import time
            start = time.monotonic()
            while proc.poll() is None:
                if time.monotonic()-start > int(os.getenv("RUN_TIMEOUT_S",900)):
                    for descendant in child.children(recursive=True):
                        descendant.kill()
                    proc.kill()
                    raise TimeoutError("TIMEOUT")
                try:
                    peak = max(peak,sum(p.memory_info().rss for p in [child,*child.children(recursive=True)]))
                except psutil.NoSuchProcess:
                    break
                time.sleep(.05)
        output = (temp/"run.log").read_text(errors="replace").strip()
        if proc.returncode:
            raise ValueError(output[-500:])
        stats = json.loads(output.splitlines()[-1])
        with (temp/"predictions.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        expected = sorted(p.name for p in (BASE/"sample_data").glob("*.png"))
        if [r["image_id"] for r in rows]!=expected:
            raise ValueError("Unexpected prediction rows")
        seconds = stats["inference_s"]/len(rows)
        estimate = stats["load_s"]+seconds*int(os.getenv("TEST_IMAGE_COUNT","10000"))
        memory = (2*size+peak)/1024**2
        report.update(stats,peak_ram_mb=peak/1024**2,cpu_s_per_image=seconds,
                      estimated_gpu_mb=memory,estimated_runtime_s=estimate)
        if memory>float(os.getenv("GPU_LIMIT_MB",16384)) or estimate>float(os.getenv("RUN_TIMEOUT_S",900)):
            warnings.append("Estimate exceeds a configured limit")
        report["verdict"] = "Risky" if warnings else "Ready"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("--reuse-env",action="store_true",help="Skip dependency installation")
    parser.add_argument("--max-zip-mb",type=int,help="Current ZIP limit from the competition guide")
    args = parser.parse_args()
    if args.max_zip_mb is not None:
        if args.max_zip_mb < 1:
            parser.error("The ZIP limit must be a positive whole number")
        os.environ["MAX_ZIP_MB"] = str(args.max_zip_mb)
    report = {"warnings":[]}
    try:
        check(args.source.resolve(),args.reuse_env,report)
    except Exception as exc:
        report.update(verdict="Will fail",error=str(exc))
    body = json.dumps(report,indent=2)
    Path("check_report.json").write_text(body)
    color = {"Ready":32,"Risky":33,"Will fail":31}[report["verdict"]]
    print(f"\033[{color}m{body}\033[0m")
    sys.exit(int(color==31))
