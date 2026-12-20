"""Run only disposable tests. Stop between stages on a configured key or runtime/STOP."""
import os
import subprocess
import sys
import time
from datetime import datetime
from dotenv import dotenv_values
import local

runtime = local.RUNTIME
python = [sys.executable, "-B"]
coverage = [*python, "-m", "coverage"]
source = f"--source={local.BACKEND/'app'},{local.SOURCE/'shared'}"
os.environ.update(HYPOTHESIS_STORAGE_DIRECTORY=str(runtime/"hypothesis"),
                  COVERAGE_FILE=str(runtime/".coverage"))
stages = [
    ("api", local.ROOT, [*coverage,"run",source,"check_portal.py"]),
    ("unit", local.BACKEND, [*coverage,"run",source,"-m","pytest","-q","-p","no:cacheprovider","--tb=short"]),
    ("auth", local.ROOT, [*coverage,"run",source,"check_auth_config.py"]),
    ("combine",local.ROOT,[*coverage,"combine","--keep",str(runtime)]),
    ("lines",local.ROOT,[*coverage,"report","-m"]),
    ("ui",local.ROOT,[*python,"test_ui.py"]),
]

def stop():
    if (runtime/"STOP").exists():
        return True
    values = dotenv_values(local.ROOT/".env", interpolate=False, encoding="utf-8-sig")
    return bool((values.get("VITE_FIREBASE_API_KEY") or "").strip())

def status(message):
    (runtime/"checks-status.txt").write_text(f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}\n")

def main():
    cycle = 0
    while not stop():
        cycle += 1
        for name,cwd,cmd in stages:
            if stop():
                break
            status(f"Round {cycle} running {name}")
            env = os.environ.copy()
            if name in ("unit","api","auth"):
                env["COVERAGE_FILE"] += "." + name
            with (runtime/f"checks-{name}.log").open("w",encoding="utf8") as log:
                result = subprocess.run(cmd,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=240)
            if result.returncode:
                status(f"Round {cycle} failed at {name}. See checks-{name}.log")
                return 1
        else:
            status(f"Round {cycle} passed. Waiting for next round.")
            for _ in range(30):
                if stop():
                    break
                time.sleep(2)
    status("Stopped at Firebase configuration or local stop signal")
    return 0

if __name__=="__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        status(f"Stopped after {type(exc).__name__}")
        raise
