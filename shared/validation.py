"""Validate untrusted archives inside the bounded validation worker."""
import ast
import json
import os
import shutil
import stat
import unicodedata
from pathlib import Path
from zipfile import ZipFile

import jsonschema
import yaml

WEIGHTS = set(".pt .pth .ckpt .safetensors .onnx .h5 .keras .bin".split())
TEXT = set(".py .txt .yaml .yml .json .md".split())
IGNORE = {".git", "__MACOSX", "__pycache__", ".ipynb_checkpoints", ".DS_Store", "Thumbs.db"}
SCHEMA = json.loads(Path(__file__).with_name("manifest.schema.json").read_text())
MB = 1024**2


def require(ok, message: str):
    if not ok:
        raise ValueError(message)


def extract(archive: Path, dest: Path, *, zip_mb=None, unzipped_mb=None) -> tuple[dict, list[str]]:
    """Destination must be new and private. Caller removes its parent on failure."""
    require(archive.stat().st_size <= (zip_mb if zip_mb is not None else int(os.getenv("MAX_ZIP_MB",300)))*MB, "Archive too large")
    dest.mkdir(mode=0o700)
    with ZipFile(archive) as z:
        entries = []
        total = weights = 0
        require(len(z.infolist()) <= int(os.getenv("MAX_FILES",200)), "Too many entries")
        for info in z.infolist():
            name = unicodedata.normalize("NFC",info.orig_filename.replace("\\","/"))
            parts = name.removesuffix("/").split("/")
            require(all(p not in ("",".","..") and ":" not in p and "\0" not in p
                        and not p.endswith((" ",".")) and not Path(p).is_reserved() for p in parts),
                    "Unsafe archive path")
            kind = stat.S_IFMT(info.external_attr >> 16)
            require(kind in (0,stat.S_IFDIR if info.is_dir() else stat.S_IFREG)
                    and not info.flag_bits & 1, "Encrypted or special entry")
            total += info.file_size
            require(total <= (unzipped_mb if unzipped_mb is not None else int(os.getenv("MAX_UNZIPPED_MB",1500)))*MB and
                    info.file_size <= max(1,info.compress_size)*int(os.getenv("MAX_ZIP_RATIO",200)),
                    "Unsafe compression or expanded size")
            if info.is_dir() or IGNORE.intersection(parts) or name.endswith(".pyc"):
                continue
            suffix = Path(name).suffix
            require(suffix in TEXT | WEIGHTS, "Unsupported file type: "+suffix)
            if suffix in WEIGHTS:
                weights += info.file_size
                require(weights <= int(os.getenv("MAX_WEIGHTS_MB",500))*MB,"Weights too large")
            entries.append((parts,info))
        strip = int(len({p[0] for p,_ in entries}) == 1 and all(len(p)>1 for p,_ in entries))
        seen = set()
        for parts,info in entries:
            rel = "/".join(parts[strip:])
            require(rel.casefold() not in seen,"Duplicate path")
            seen.add(rel.casefold())
            target = dest / rel
            target.parent.mkdir(parents=True,exist_ok=True)
            with z.open(info) as source, target.open("xb") as out:
                shutil.copyfileobj(source,out,MB)
    return validate(dest)


def validate(root: Path) -> tuple[dict,list[str]]:
    for name in ("manifest.yaml","predictor.py","requirements.txt"):
        require((root/name).is_file(), "Missing "+name)
    manifest = root/"manifest.yaml"
    require(manifest.stat().st_size <= 65536,"Manifest too large")
    data = yaml.safe_load(manifest.read_text("utf-8-sig"))
    jsonschema.validate(data, SCHEMA)
    w = data["weights"]
    require(all(p not in ("",".","..") for p in w.split("/")) and "\\" not in w and ":" not in w
            and Path(w).suffix in WEIGHTS and (root/w).is_file() and (root/w).stat().st_size,
            "Main weights file missing or invalid")
    for file in root.rglob("*.py"):
        require(file.stat().st_size <= int(os.getenv("MAX_PY_BYTES",2*MB)),"Python file too large")
        tree = ast.parse(file.read_text("utf-8-sig"))
        if file == root/"predictor.py":
            require(any(isinstance(c,ast.ClassDef) and c.name=="Predictor" and
                        {"__init__","predict"} <= {f.name for f in c.body if isinstance(f,ast.FunctionDef)}
                        for c in tree.body), "Predictor requires __init__ and predict")
    return data, ["Unknown manifest key: "+str(k) for k in data if k not in SCHEMA["properties"]]
