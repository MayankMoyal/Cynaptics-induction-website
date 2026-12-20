"""Wheel, retry and archive checks without real credentials or network requests."""

import io
from pathlib import Path
import re
import tempfile
from unittest.mock import patch
from zipfile import ZipFile

import httpx
from cynaptics import Client, Error
from cynaptics.transfers import archive, unpack

root = Path(__file__).resolve().parent
source = root.parent
wheel = source / "sdk/dist/cynaptics_sdk-0.1.0a1-py3-none-any.whl"
with ZipFile(wheel) as z:
    assert z.testzip() is None
    for name in z.namelist():
        assert ".env" not in name and (
            "dist-info/" in name or name.startswith("cynaptics/")
        )
        data = z.read(name)
        assert not re.search(
            rb"-----BEGIN [A-Z ]*PRIVATE KEY|AIza[\w-]{35}|X-Amz-Signature=|AKIA[A-Z0-9]{16}",
            data,
        )
        if name.startswith("cynaptics/"):
            p = source / "sdk" / name
            if not p.exists():
                p = source / "shared" / Path(name).name
            assert p.read_bytes() == data

(root / "runtime/tmp").mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(dir=root / "runtime/tmp") as folder:
    tmp = Path(folder)
    client = Client(
        "https://api.example.org", portal="https://example.org/portal", state=tmp
    )
    with ZipFile(root / "example-submission.zip") as z:
        z.extractall(tmp / "fixture")
    solution = next((tmp / "fixture").rglob("predictor.py")).parent
    (solution / ".env").write_text("must not be uploaded")
    with archive(solution) as path, ZipFile(path) as z:
        assert ".env" not in z.namelist()
    with patch.object(
        client.http, "request", side_effect=AssertionError("offline request")
    ):
        assert client.validate(solution, offline=True)["valid"]
    (solution / "predictor.py").write_text("def broken(")
    try:
        client.validate(solution, offline=True)
    except Error:
        pass
    else:
        raise AssertionError("Bad Python accepted")
    for name in ("../outside.txt", "/absolute.txt", "C:/drive.txt"):
        buf = io.BytesIO()
        with ZipFile(buf, "w") as z:
            z.writestr(name, "x")
        try:
            unpack(buf, tmp / "dataset")
        except Error:
            pass
        else:
            raise AssertionError(name)
    client._access = "dummy"
    with (
        patch("time.sleep") as sleep,
        patch.object(
            client.http,
            "request",
            side_effect=[
                httpx.ConnectError("test"),
                httpx.Response(429, headers={"Retry-After": "4"}),
                httpx.Response(200, json={"chunk": 1}),
            ],
        ) as send,
    ):
        assert client._api("uploads/test/chunks/1", "PUT", content=b"data") == {
            "chunk": 1
        }
        assert send.call_count == 3 and sleep.call_args.args[0] >= 4
    client.close()

    def login_link(advertised, **options):
        """Return the approval link login opens, stopping at the first exchange."""
        c = Client("https://api.example.org", state=tmp / "portal", progress=lambda m: None, **options)
        c._loaded = True
        replies = iter([
            httpx.Response(200, json={"device": "d" * 43, "code": "ABCDEF123456", "portal": advertised}),
            httpx.Response(401, json={"error": {"message": "Login denied"}}),
        ])
        opened = []
        with (
            patch.object(c.http, "request", side_effect=lambda *a, **k: next(replies)),
            patch("webbrowser.open", opened.append),
            patch("time.sleep"),
        ):
            try:
                c.login()
            except Error:
                pass
        c.close()
        return opened[0]

    code = "/?sdk=ABCDEF123456#info"
    assert login_link("https://example.org/repo/") == "https://example.org/repo" + code
    assert login_link(None) == "https://api.example.org" + code
    assert login_link("http://attacker.example") == "https://api.example.org" + code
    assert login_link("https://example.org/repo", portal="https://own.example") == "https://own.example" + code
print(
    "Wheel source parity, secret patterns, offline validation, traversal rejection, retry timing and portal discovery passed"
)
