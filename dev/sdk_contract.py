"""Integration checks against temporary portal state. No real cloud account."""

import hashlib
import io
from unittest.mock import patch
from zipfile import ZipFile

import httpx


def check_sdk(call, client, root):
    import cynaptics
    from app import datasets
    from types import SimpleNamespace
    import sys

    def approve(link):
        code = link.split("sdk=")[1].split("#")[0]
        call("sdk/approve", method="POST", json=dict(code=code, approve=True))

    # Simulate the browser while exercising the installed client's login loop.
    interactive = cynaptics.Client(
        "http://127.0.0.1", http=client, state=root / "login"
    )
    interactive._loaded = True
    with (
        patch("webbrowser.open", side_effect=approve),
        patch.object(interactive, "_store"),
    ):
        assert interactive.login()["display_name"] == "Tester"
        interactive._access = "cyn_expired"
        assert interactive.me()["name"] == "Tester"
        interactive.logout()
    denied = call("sdk/start", None, "POST")
    call("sdk/approve", method="POST", json=dict(code=denied["code"], approve=False))
    call("sdk/exchange", None, "POST", 401, json=dict(secret=denied["device"]))
    saved = call("sdk/colab", method="POST")["secret"]
    colab = SimpleNamespace(
        userdata=SimpleNamespace(get=lambda k: "http://127.0.0.1|" + saved)
    )
    with patch.dict(sys.modules, {"google.colab": colab}):
        for _ in range(2):
            fresh = cynaptics.Client("http://127.0.0.1", http=client)
            assert fresh.login()["display_name"] == "Tester"
        fresh.logout()

    pair = call("sdk/start", None, "POST")
    payload = {"secret": pair["device"]}
    assert call("sdk/exchange", None, "POST", json=payload)["pending"]
    body = dict(code=pair["code"], approve=True)
    call("sdk/approve", "admin", "POST", 403, json=body)
    call("sdk/approve", method="POST", json=body)
    call("sdk/approve", method="POST", json=body, expected=409)
    secret = call("sdk/exchange", None, "POST", json=payload)
    call("sdk/exchange", None, "POST", 401, json=payload)
    sdk = cynaptics.Client("http://127.0.0.1", http=client, state=root / "recovery")
    sdk._loaded = True
    sdk._secret = secret["secret"]
    assert sdk.me()["name"] == "Tester"
    with patch("app.datasets.storage") as storage:
        call("sdk/dataset", expected=404)
        storage.assert_not_called()
    for path in ("admin/overview", "sdk/sessions"):
        try:
            sdk._api(path)
        except cynaptics.Error as exc:
            assert exc.status == 403
        else:
            raise AssertionError(path)
    assert sdk.history() == [] and sdk.leaderboard() == []
    call("admin/datasets", "admin", expected=403)
    call("admin/datasets", expected=404)
    blob = io.BytesIO()
    with ZipFile(blob, "w") as z:
        z.writestr("train/example.txt", "example")
    data = blob.getvalue()
    release = dict(version="v1", sha256=hashlib.sha256(data).hexdigest())
    call("admin/datasets", "admin", "POST", 403, json=release)
    with patch.object(
        datasets,
        "storage",
        return_value=(len(data), "test", "https://storage.invalid/file"),
    ):
        for v in ("v1", "v2", "v1"):
            call("admin/datasets", "owner", "POST", json=dict(release, version=v))
        assert call("admin/datasets", "owner")["active"] == "v1"
        assert call("sdk/dataset")["version"] == "v1"
        dest = root / "training"
        dest.mkdir()
        (dest / (".cynaptics-" + release["sha256"] + ".part")).write_bytes(data[:15])
        with patch("httpx.stream") as stream:
            stream.return_value.__enter__.return_value = httpx.Response(
                206,
                content=data[15:],
                headers={"Content-Range": f"bytes 15-{len(data) - 1}/{len(data)}"},
            )
            assert (sdk.download(dest) / "train/example.txt").read_text() == "example"
            assert stream.call_args.kwargs["headers"]["Range"] == "bytes=15-"
            assert sdk.download(dest).is_dir() and stream.call_count == 1
        call("admin/datasets", "owner", "POST", json={"version": ""})
        call("sdk/dataset", expected=404)
    colab = call("sdk/colab", method="POST")
    call("sdk/refresh", None, "POST", json=colab)
    sid = next(x["id"] for x in call("sdk/sessions") if x["label"] == "Colab Secrets")
    call("sdk/sessions/" + sid, method="DELETE")
    call("sdk/refresh", None, "POST", 401, json=colab)
    sdk.logout()
    call("sdk/refresh", None, "POST", 401, json=secret)
    print("SDK pairing, session scopes, revocation, R2 rollback and range recovery OK")


def check_recovery(call, client, root, data):
    import cynaptics
    from app import submissions

    source = root / "source"
    with ZipFile(io.BytesIO(data)) as z:
        z.extractall(source)
    source = next(source.rglob("predictor.py")).parent
    (source / ".env").write_text("EXCLUDED=1")
    with (source / "predictor.py").open("a") as stream:
        stream.write("\nraise Exception('test code must never execute')\n")
    secret = call("sdk/colab", method="POST")["secret"]

    def open_client():
        sdk = cynaptics.Client("http://127.0.0.1", http=client, state=root / "recovery")
        sdk._loaded = True
        sdk._secret = secret
        return sdk

    sdk = open_client()
    assert sdk.validate(source)["max_zip_mb"] == call("competition")["max_zip_mb"]
    count = len(sdk.history())
    attempts = call("quota")["remaining"]
    sent = []
    transport = client.request

    def disrupt(method, url, **kw):
        if url.endswith("/chunks/1") and sent == [0]:
            sent.append("interrupted")
            raise InterruptedError()
        if "/chunks/" in url:
            sent.append(int(url.split("/")[-1]))
        result = transport(method, url, **kw)
        if url.endswith("/complete"):
            assert result.status_code == 202, result.text
            raise InterruptedError()
        return result

    with (
        patch.object(submissions, "chunk_size", 256),
        patch.object(client, "request", side_effect=disrupt),
    ):
        for _ in range(2):
            try:
                open_client().submit(source)
            except InterruptedError:
                continue
            raise AssertionError("Expected interrupted process")
        receipt = open_client().submit(source)
    assert sent.count(0) == 1 and sent.count(1) == 1
    assert (
        len(sdk.history()) == count + 1 and call("quota")["remaining"] == attempts - 1
    )
    assert sdk.status(receipt["id"], watch=True)["status"] == "COMPLETED"
    assert sdk.leaderboard()[0]["rank"] == 1
    sdk.logout()
    print(
        "SDK upload recovered after restart and lost receipt, one job and one attempt"
    )
