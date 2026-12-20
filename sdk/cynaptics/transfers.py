import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from zipfile import BadZipFile, ZipFile, ZipInfo

import httpx
import jsonschema
import yaml
from filelock import FileLock

from .validation import IGNORE, MB, extract


class Error(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def checksum(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(MB), b""):
            h.update(block)
    return h.hexdigest()


def exclude(name):
    n = name.lower()
    return (
        name in IGNORE
        or n.startswith(
            (
                ".env",
                ".cynaptics",
                "service-account",
                "service_account",
                "credentials.",
                ".aws",
                "client_secret",
            )
        )
        or "firebase-adminsdk" in n
        or n.endswith((".pem", ".key", ".pyc"))
        or n
        in {
            ".venv",
            "venv",
            "node_modules",
            ".pytest_cache",
            ".ssh",
            "secrets.json",
            "secrets.yaml",
            ".git",
        }
    )


@contextmanager
def archive(source):
    try:
        source = Path(source).resolve(strict=True)
    except FileNotFoundError:
        raise Error(f"No folder or ZIP at {source}") from None
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        target = root / "solution.zip"
        if source.is_file():
            shutil.copyfile(source, target)
        else:
            with ZipFile(target, "w") as z:
                for here, dirs, files in os.walk(source):
                    dirs[:] = sorted(
                        d
                        for d in dirs
                        if not exclude(d)
                        and not (Path(here) / d).is_symlink()
                        and not (Path(here) / d / "pyvenv.cfg").exists()
                        and Path(here) / d != root
                    )
                    for name in sorted(files):
                        p = Path(here) / name
                        if exclude(name):
                            continue
                        if (
                            p.is_symlink()
                            or not p.is_file()
                            or not p.resolve().is_relative_to(source)
                        ):
                            raise Error("Unsupported file " + name)
                        # Fixed headers keep bytes identical when the student restarts.
                        info = ZipInfo(p.relative_to(source).as_posix())
                        info.create_system = 3
                        with p.open("rb") as src, z.open(info, "w") as out:
                            shutil.copyfileobj(src, out, MB)
        yield target


def check(path, limits):
    size = path.stat().st_size
    cap = limits.get("max_zip_mb")
    if cap and size > cap * MB:
        raise Error(f"ZIP is {size / MB:.2f} MB. Current limit is {cap} MB.")
    try:
        with ZipFile(path) as z:
            for entry in z.infolist():
                if any(
                    exclude(n) and n not in IGNORE
                    for n in entry.filename.replace("\\", "/").split("/")
                ):
                    raise Error(
                        "Remove local credentials or environment files from the ZIP."
                    )
        _, warnings = extract(
            path,
            path.parent / "checked",
            zip_mb=cap or size // MB + 1,
            unzipped_mb=limits.get("max_unzipped_mb", 1500),
        )
    except jsonschema.ValidationError as exc:
        raise Error("manifest.yaml: " + exc.message) from None
    except (ValueError, SyntaxError, BadZipFile, yaml.YAMLError, RuntimeError) as exc:
        raise Error(str(exc)) from None
    if not cap:
        warnings.append("Live ZIP limit unavailable. Recheck before submitting.")
    if "max_unzipped_mb" not in limits:
        warnings.append("Expanded size checked against the local safety limit only.")
    return dict(valid=True, size_bytes=size, max_zip_mb=cap, warnings=warnings)


def unpack(path, dest):
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder, ZipFile(path) as z:
        root = Path(folder) / "data"
        root.mkdir()
        total = 0
        for item in z.infolist():
            parts = item.orig_filename.replace("\\", "/").rstrip("/").split("/")
            total += item.file_size
            if (
                any(
                    p in ("", ".", "..")
                    or ":" in p
                    or "\0" in p
                    or p.endswith((" ", "."))
                    or Path(p).is_reserved()
                    for p in parts
                )
                or stat.S_IFMT(item.external_attr >> 16)
                not in (0, stat.S_IFREG, stat.S_IFDIR)
                or total > int(os.getenv("CYNAPTICS_DATA_MAX_GB", "50")) * 1024**3
            ):
                raise Error("Unsafe dataset entry or expanded dataset too large")
            if item.is_dir():
                continue
            out = root.joinpath(*parts)
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(item) as src, out.open("xb") as dst:
                shutil.copyfileobj(src, dst, MB)
        if dest.exists():
            raise Error("Destination exists. Choose another directory.")
        root.rename(dest)


class Transfers:
    # Progress hooks. The CLI draws bars and a live pipeline; the Python API prints plain lines.
    def _uploaded(self, sent, total):
        self.progress(f"Uploaded {sent}/{total} bytes")

    def _downloaded(self, done, total):
        if done // MB % 32 == 0 or done == total:
            self.progress(f"Downloaded {done}/{total} bytes")

    def _accepted(self, sid):
        self.progress(f"Accepted #{sid}")

    def validate(self, path="./solution", offline=False) -> dict:
        limits = {}
        if self.url and not offline:
            try:
                limits = self._api(
                    "competition/stats", auth=False, retry=False, timeout=5
                )
                # A saved login lets validate use the live limits, same as submit.
                if self._access or self._load():
                    limits = self._api("competition", retry=False, timeout=5)
            except Error:
                pass
        with archive(path) as z:
            return check(z, limits)

    def submit(self, path="./solution", watch=False) -> dict:
        user = self._api("me")
        if not user.get("display_name"):
            raise Error("Complete your profile first: run cynaptics profile")
        limits = self._api("competition")
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        with archive(path) as z:
            report = check(z, limits)
            for warning in report["warnings"]:
                self.progress(warning)
            key = hashlib.sha256(
                (self.url + "|" + user["uid"] + "|" + checksum(z)).encode()
            ).hexdigest()
            state = self.state / (key + ".json")
            with FileLock(str(state) + ".lock", timeout=2):
                receipt = self._send(z, state)
        self._accepted(receipt["id"])
        return self.status(receipt["id"], watch=True) if watch else receipt

    def _send(self, z, state):
        size = z.stat().st_size
        upload = None
        received = set()
        if state.exists():
            upload = json.loads(state.read_text())
            if not re.fullmatch("[a-f0-9]{32}", upload["id"]):
                raise Error("Invalid upload state")
            try:
                remote = self._api("uploads/" + upload["id"])
            except Error as exc:
                if exc.status != 404:
                    raise
                self.progress("Previous upload expired or unavailable. Starting again.")
                upload = None
            else:
                if remote["submission_id"]:
                    state.unlink()
                    return {"id": remote["submission_id"]}
                if (
                    remote["size_bytes"] != size
                    or remote["chunk_size"] != upload["chunk_size"]
                ):
                    raise Error("Upload metadata changed. Cannot resume safely.")
                received = set(remote["received"])
        if not upload:
            upload = self._api(
                "uploads/init", "POST", json={"size_bytes": size}, retry=False
            )
            tmp = state.with_suffix(".tmp")
            tmp.write_text(json.dumps(upload))
            tmp.replace(state)
        route = "uploads/" + upload["id"]
        step = upload["chunk_size"]
        with z.open("rb") as stream:
            for n, pos in enumerate(range(0, size, step)):
                if n not in received:
                    stream.seek(pos)
                    self._api(f"{route}/chunks/{n}", "PUT", content=stream.read(step))
                    self._uploaded(min(size, pos + step), size)
        receipt = self._api(route + "/complete", "POST", timeout=600)
        state.unlink(missing_ok=True)
        return receipt

    def download(self, path="./dataset", update=False) -> Path:
        dest = Path(path).resolve()
        dest.mkdir(parents=True, exist_ok=True)
        with FileLock(str(dest / ".cynaptics-download.lock"), timeout=2):
            return self._download(dest, update)

    def _download(self, dest, update):
        pointer = dest / ".cynaptics-version"
        current = pointer.read_text() if pointer.is_file() else None
        data = self._api("sdk/dataset")
        version = data["version"]
        if not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}", version):
            raise Error("Invalid dataset version")
        if current and current != version and not update:
            raise Error(
                "New release available. Use --update or update=True to download it."
            )
        final = dest / ("training-" + version)
        digest = data["sha256"]
        marker = dest / (".cynaptics-" + version + ".sha256")
        if final.is_dir() and marker.is_file() and marker.read_text() == digest:
            pointer.write_text(version)
            return final
        if final.exists() or not re.fullmatch("[a-f0-9]{64}", digest):
            raise Error(
                "Unverified dataset directory or metadata. Choose a fresh destination."
            )
        partial = dest / (".cynaptics-" + digest + ".part")
        for attempt in range(6):
            offset = partial.stat().st_size if partial.exists() else 0
            if offset == data["size"]:
                break
            if attempt:
                time.sleep(2 ** (attempt - 1))
                fresh = self._api("sdk/dataset")
                if any(fresh[k] != data[k] for k in ("sha256", "size", "version")):
                    raise Error("Dataset changed. Run download --update.")
                data = fresh
            if not data["url"].startswith("https://"):
                raise Error("Invalid storage URL")
            try:
                # A separate HTTP connection keeps portal credentials away from storage.
                with httpx.stream(
                    "GET",
                    data["url"],
                    headers={
                        "Range": f"bytes={offset}-",
                        "Accept-Encoding": "identity",
                    },
                    timeout=60,
                ) as r:
                    if r.status_code in (403, 429, 500, 502, 503, 504):
                        continue
                    if r.status_code == 206:
                        if not r.headers.get("Content-Range", "").startswith(
                            f"bytes {offset}-"
                        ):
                            raise Error("Storage returned the wrong byte range")
                    elif r.status_code == 200:
                        offset = 0
                    else:
                        raise Error(f"Storage returned HTTP {r.status_code}")
                    with partial.open("ab" if offset else "wb") as f:
                        for block in r.iter_bytes(MB):
                            if f.tell() + len(block) > data["size"]:
                                raise Error("Dataset exceeds advertised size")
                            f.write(block)
                            self._downloaded(f.tell(), data["size"])
            except httpx.HTTPError:
                continue
        if not partial.exists() or partial.stat().st_size != data["size"]:
            raise Error("Download interrupted. Run download again to resume.")
        if checksum(partial) != digest:
            partial.unlink()
            raise Error("Dataset checksum mismatch. Download again.")
        unpack(partial, final)
        marker.write_text(digest)
        pointer.write_text(version)
        partial.unlink()
        return final
