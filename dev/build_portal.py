"""Build the redesigned student and admin portal without touching the local test build."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parent
portal = root.parent / "frontend"
output = root / "dist/portal"
kit = root.parent / "build_kit.py"


def build():
    for key in ("VITE_FIREBASE_PROJECT_ID", "VITE_FIREBASE_API_KEY",
                "VITE_FIREBASE_AUTH_DOMAIN", "VITE_FIREBASE_APP_ID"):
        if not os.getenv(key, "").strip():
            sys.exit(f"Missing {key}")
    if os.environ["VITE_FIREBASE_PROJECT_ID"].startswith("demo-"):
        sys.exit("Use the institute Firebase project for the release build.")
    if not re.fullmatch(r"https://[\w.-]+(:\d+)?/api/v1", os.getenv("VITE_API_BASE_URL", "")):
        sys.exit("VITE_API_BASE_URL must be an HTTPS URL ending in /api/v1")
    if not re.fullmatch(r"/([\w.-]+/)*", os.getenv("VITE_BASE", "/")):
        sys.exit("Set VITE_BASE to / or /repository-name/")
    npm = shutil.which("npm")
    if not npm:
        sys.exit("Install Node and npm first.")
    subprocess.run([npm, "run", "build", "--", "--outDir", str(output)], cwd=portal, check=True)
    subprocess.run([sys.executable, str(kit), "--output", str(output / "starter_kit.zip")], check=True)
    for name in ("index.html", "admin.html", "starter_kit.zip", "cynaptics.jpg", "favicon.png"):
        if not (output / name).is_file():
            sys.exit(f"Missing release file {name}")
    print(f"Portal built in {output}")


if __name__ == "__main__":
    build()
