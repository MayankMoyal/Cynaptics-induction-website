"""Bundle the same validation source as the server without copying local caches."""
from pathlib import Path
import argparse
from zipfile import ZipFile, ZIP_DEFLATED

base = Path(__file__).resolve().parent
kit = base/"starter_kit"
parser=argparse.ArgumentParser()
parser.add_argument("--output",type=Path,default=base/"frontend"/"public"/"starter_kit.zip")
output = parser.parse_args().output
output.parent.mkdir(exist_ok=True)
with ZipFile(output,"w",ZIP_DEFLATED) as z:
    for name in ("INSTRUCTIONS.md","allowed_versions.json","check_submission.py","local_harness.py"):
        z.write(kit/name,name)
    for folder in ("submission","sample_data"):
        for file in sorted((kit/folder).rglob("*")):
            if file.is_file() and "__pycache__" not in file.parts:
                z.write(file,file.relative_to(kit))
    for name in ("__init__.py","manifest.schema.json","validation.py","fingerprint.py"):
        z.write(base/"shared"/name,"shared/"+name)
    z.write(base/"shared"/"manifest.schema.json","manifest.schema.json")
