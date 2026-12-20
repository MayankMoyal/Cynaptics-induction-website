import json
import sys
from pathlib import Path

if sys.platform == "linux":
    import resource
    resource.setrlimit(resource.RLIMIT_CPU,(25,26))
    resource.setrlimit(resource.RLIMIT_AS,(768*1024**2,)*2)
from shared.fingerprint import winnow

grams=set()
for path in Path(sys.argv[1]).rglob("*.py"):
    grams.update(winnow(path.read_text("utf-8-sig")))
print(json.dumps(sorted(grams)))
