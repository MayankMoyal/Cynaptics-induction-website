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
wheel = source / "sdk/dist/cynaptics-0.1.0-py3-none-any.whl"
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
            if name == "cynaptics/_defaults.py":
                # sdk/build.py --url bakes the server address into this one file.
                assert re.fullmatch(rb'(?s).*\nURL = ("|\x27)(https?://[^"\x27]*)?("|\x27)\n', data), data
                continue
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
        # The browser link also names the CLI's loopback listener; check it, then compare the rest.
        from urllib.parse import parse_qs, urlsplit
        u = urlsplit(opened[0])
        q = parse_qs(u.query)
        assert set(q) == {"sdk", "cli", "state"} and 1024 <= int(q["cli"][0]) <= 65535 and len(q["state"][0]) >= 16
        return f"{u.scheme}://{u.netloc}{u.path}?sdk={q['sdk'][0]}#{u.fragment}"

    code = "/?sdk=ABCDEF123456#info"
    assert login_link("https://example.org/repo/") == "https://example.org/repo" + code
    assert login_link(None) == "https://api.example.org" + code
    assert login_link("http://attacker.example") == "https://api.example.org" + code
    assert login_link("https://example.org/repo", portal="https://own.example") == "https://own.example" + code

    # Saved login without an OS keychain: a private file, read back by a new process, removed on logout.
    import os
    import stat
    from cynaptics import cli

    store = tmp / "store"
    with patch.object(Client, "_keyring", side_effect=RuntimeError("no keychain")):
        first = Client("https://api.example.org", state=store, progress=lambda m: None)
        first._secret = "s" * 40
        first._store("save")
        saved = store / "credentials.json"
        if os.name == "posix":
            assert stat.S_IMODE(saved.stat().st_mode) == 0o600
        second = Client("https://api.example.org", state=store, progress=lambda m: None)
        assert second._load() == "s" * 40
        assert Client("https://other.example.org", state=store, progress=lambda m: None)._load() is None
        second._store("remove")
        assert Client("https://api.example.org", state=store, progress=lambda m: None)._load() is None

    # Starter kit: downloaded from the advertised portal and unpacked safely into a new folder.
    kit = io.BytesIO()
    with ZipFile(kit, "w") as z:
        z.writestr("submission/predictor.py", "# starter")
    starter = Client("https://api.example.org", state=tmp / "kit", progress=lambda m: None)
    starter._advertised = "https://example.org/repo"
    with patch("httpx.get", return_value=httpx.Response(200, content=kit.getvalue())) as get:
        folder = starter.init(tmp / "starter")
    assert get.call_args.args[0] == "https://example.org/repo/starter_kit.zip"
    assert (folder / "submission/predictor.py").read_text() == "# starter"
    try:
        starter.init(tmp / "starter")
    except Error:
        pass
    else:
        raise AssertionError("init overwrote a folder")

    # Every command parses and has help; output is readable and ASCII-safe for old consoles.
    help_text = cli.parser().format_help()
    for name, _ in cli.COMMANDS:
        assert name in help_text
        from contextlib import redirect_stdout
        try:
            with redirect_stdout(io.StringIO()):
                cli.parser().parse_args([name, "--help"])
        except SystemExit as exc:
            assert exc.code == 0
    rows = [dict(id=7, status="COMPLETED", public_score=.9, public_f1=.88, created_at=1, error_code=None, held=0)]
    shown = "\n".join([cli.show_history(rows), cli.show_board([dict(rank=1, display_name="Aarav", score=.9, macro_f1=.8)]),
                       cli.show_me(dict(name="Aarav", email="a@iiti.ac.in", rank=1, best_public_score=.9, submissions=1,
                                        quota=dict(remaining=2, limit=3, hours=24), profile_complete=True,
                                        mentor=dict(name="Priya Verma", phone="+91 98765 43210", email=None)))])
    assert "90.00%" in shown and "Priya Verma" in shown and shown.isascii()
    starter.close()
print(
    "Wheel source parity, secret patterns, offline validation, traversal rejection, retry timing, portal discovery,"
    " saved login, starter kit and CLI commands passed"
)
