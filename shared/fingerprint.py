"""Deterministic submission identities. Call only on validated files in a limited process."""
import ast
import hashlib
import io
import json
import os
import re
import tokenize
import uuid
from pathlib import Path

from .validation import WEIGHTS

DEFAULT_NAMESPACE = "22c44d5b-8cca-4622-9d62-10c965b8b518"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(name: str, source: str, manifest: dict) -> bytes:
    if name == "manifest.yaml":
        return json.dumps({k:manifest[k] for k in ("schema_version","framework","weights","input_size")},
                          sort_keys=True,separators=(",",":")).encode()
    lines = [s.rstrip() for s in source.replace("\r\n","\n").replace("\r","\n").split("\n")]
    if name == "requirements.txt":
        lines = [re.sub(r"^[\w.-]+",lambda m:m[0].lower(),s)
                 for line in lines if (s:=line.partition("#")[0].strip())]
        lines.sort()
    return ("\n".join(lines).rstrip("\n")+"\n").encode()


def code_hash(source: str) -> str:
    tree = ast.parse(source)
    identifiers = {}
    def rename(name):
        return identifiers.setdefault(name,"v"+str(len(identifiers)+1))
    for node in ast.walk(tree):
        if isinstance(node,(ast.Module,ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and ast.get_docstring(node) is not None:
            node.body.pop(0)
        if os.getenv("FINGERPRINT_RENAME_IDENTIFIERS","false").lower()=="true":
            if isinstance(node,ast.Name):
                node.id = rename(node.id)
            elif isinstance(node,ast.arg):
                node.arg = rename(node.arg)
            elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                node.name = rename(node.name)
    return sha(ast.dump(tree,annotate_fields=False,include_attributes=False).encode())


def winnow(source: str, k=25, window=40) -> set[str]:
    tokens = []
    for t in tokenize.generate_tokens(io.StringIO(source).readline):
        if t.type == tokenize.NAME:
            tokens.append("ID")
        elif t.type in (tokenize.NUMBER,tokenize.STRING):
            tokens.append("LIT")
        elif t.type == tokenize.OP:
            tokens.append(t.string)
    hashes = [sha("\0".join(tokens[i:i+k]).encode())[:16] for i in range(len(tokens)-k+1)]
    width = min(window,len(hashes))
    return {min(hashes[i:i+width]) for i in range(len(hashes)-width+1)} if hashes else set()


def fingerprint(root: Path, manifest: dict, *, grams=False) -> dict:
    ns = uuid.UUID(os.getenv("CYNAPTICS_NAMESPACE",DEFAULT_NAMESPACE))
    content = hashlib.sha256()
    weights,code = [],[]
    kgrams = set()
    for path in sorted((p for p in root.rglob("*") if p.is_file()),key=lambda p:p.relative_to(root).as_posix()):
        name = path.relative_to(root).as_posix()
        if path.suffix in WEIGHTS:
            with path.open("rb") as f:
                digest = hashlib.file_digest(f,"sha256").hexdigest()
            weights.append(digest)
        else:
            source = path.read_text("utf-8-sig")
            digest = sha(canonical(name,source,manifest))
            if path.suffix == ".py":
                code.append(code_hash(source))
                if grams:
                    kgrams.update(winnow(source))
        content.update(f"{name}\0{digest}\n".encode())
    def combined(items):
        return str(uuid.uuid5(ns,sha("".join(sorted(items)).encode())))
    return dict(content_hash=content.hexdigest(),submission_uuid=str(uuid.uuid5(ns,content.hexdigest())),
                weights_uuid=combined(weights),code_uuid=combined(code),kgrams=sorted(kgrams))
