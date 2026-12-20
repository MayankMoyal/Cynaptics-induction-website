"""One client for notebooks, Python scripts and the terminal."""

import os
import random
import sys
import time
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .transfers import Error, Transfers


def _safe(address, path=True):
    u = urlsplit(address)
    return bool(
        u.hostname
        and not (u.username or u.password or u.query or u.fragment)
        and (path or not u.path)
        and (
            u.scheme == "https"
            or u.scheme == "http"
            and u.hostname in {"localhost", "127.0.0.1"}
        )
    )


class Client(Transfers):
    def __init__(self, url=None, *, portal=None, state=None, http=None, progress=None):
        self.url = (url or os.getenv("CYNAPTICS_URL", "")).rstrip("/")
        explicit = (portal or os.getenv("CYNAPTICS_PORTAL") or "").rstrip("/")
        # Without an explicit portal, login uses the address the server advertises.
        self._portal_explicit = bool(explicit)
        self.portal = explicit or self.url
        for origin, path in ((self.url, False), (self.portal, True)):
            if origin and not _safe(origin, path):
                raise Error("Use an HTTPS origin or local loopback URL")
        self.http = http or httpx.Client(timeout=60, follow_redirects=False)
        self.state = Path(
            state or os.getenv("CYNAPTICS_STATE") or Path.home() / ".cynaptics"
        )
        self.progress = progress or (lambda message: print(message, file=sys.stderr))
        self._access = None
        self._secret = None
        self._loaded = False
        self._service = "Cynaptics " + self.url

    def close(self):
        self.http.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _store(self, action):
        try:
            if "google.colab" in sys.modules or os.getenv("COLAB_RELEASE_TAG"):
                if action == "read":
                    from google.colab import userdata

                    value = userdata.get("CYNAPTICS_SESSION")
                    origin, sep, secret = value.partition("|")
                    if sep and origin == self.url:
                        self._secret = secret
                return
            import keyring

            backend = keyring.get_keyring()
            if not type(backend).__module__.startswith(
                (
                    "keyring.backends.Windows",
                    "keyring.backends.macOS",
                    "keyring.backends.SecretService",
                    "keyring.backends.kwallet",
                )
            ):
                raise RuntimeError("No secure credential store")
            if action == "read":
                self._secret = backend.get_password(self._service, "student")
            elif action == "save":
                backend.set_password(self._service, "student", self._secret)
            else:
                backend.delete_password(self._service, "student")
        except Exception:
            if action == "save":
                self.progress(
                    "Secure storage unavailable. Login lasts for this process only."
                )

    def _load(self):
        if not self._loaded:
            self._loaded = True
            self._store("read")
        return self._secret

    def _refresh(self):
        if not self._load():
            raise Error("Run cynaptics login first.", 401)
        try:
            self._access = self._api(
                "sdk/refresh", "POST", auth=False, json={"secret": self._secret}
            )["access"]
        except Error as e:
            if e.status == 401:
                self._secret = self._access = None
                self._store("remove")
            raise

    def _api(self, path, method="GET", *, auth=True, retry=True, **kwargs):
        if not self.url:
            raise Error("Set CYNAPTICS_URL to the competition server origin.")
        refreshed = False
        for i in range(6):
            if auth and not self._access:
                self._refresh()
            headers = {"Authorization": "Bearer " + self._access} if auth else {}
            delay = 2**i + random.random()
            try:
                r = self.http.request(
                    method, self.url + "/api/v1/" + path, headers=headers, **kwargs
                )
            except httpx.TransportError:
                error = Error("Connection interrupted. Run the command again.")
            else:
                if r.is_success:
                    return r.json()
                if auth and r.status_code == 401 and not refreshed:
                    self._refresh()
                    refreshed = True
                    continue
                try:
                    message = r.json()["error"]["message"]
                except (KeyError, TypeError, ValueError):
                    message = f"Server returned HTTP {r.status_code}"
                error = Error(str(message), r.status_code)
                if message == "Submission limit reached" or (
                    r.status_code not in (429, 500, 502, 503, 504)
                    and message != "Already validating"
                ):
                    raise error
                wait = r.headers.get("Retry-After", "")
                if wait.isdigit():
                    delay = max(delay, int(wait))
            if not retry or i >= 5:
                raise error
            time.sleep(delay)
        raise Error("Retry limit reached")

    def login(self):
        if not self.url:
            raise Error("Set CYNAPTICS_URL first")
        if self._load():
            try:
                return self._api("me")
            except Error as exc:
                if exc.status != 401:
                    raise
        pair = self._api("sdk/start", "POST", auth=False, retry=False)
        advertised = (pair.get("portal") or "").rstrip("/")
        portal = (
            advertised
            if advertised and not self._portal_explicit and _safe(advertised)
            else self.portal
        )
        link = portal + "/?sdk=" + pair["code"] + "#info"
        self.progress(
            "Approve only your own sign-in. Match " + pair["code"] + " at " + link
        )
        if "google.colab" not in sys.modules and "ipykernel" not in sys.modules:
            webbrowser.open(link)
        end = time.monotonic() + 300
        while time.monotonic() < end:
            time.sleep(3)
            data = self._api(
                "sdk/exchange",
                "POST",
                auth=False,
                retry=False,
                json={"secret": pair["device"]},
            )
            if not data.get("pending"):
                self._secret = data["secret"]
                self._refresh()
                result = self._api("me")
                self._store("save")
                return result
        raise Error("Approval expired. Run login again.")

    def logout(self):
        if self._load():
            try:
                self._api("sdk/logout", "POST")
            except Error as e:
                if e.status != 401:
                    raise
            self._store("remove")
        self._access = self._secret = None
        return {"signed_out": True}

    def history(self) -> list[dict]:
        return self._api("submissions")

    def leaderboard(self, top=10) -> list[dict]:
        return self._api("leaderboard")[: max(0, int(top))]

    def me(self) -> dict:
        user = self._api("me")
        board = self._api("leaderboard/me") or {}
        rows = self.history()
        scores = [
            r["public_score"]
            for r in rows
            if r["public_score"] is not None and not r["held"]
        ]
        return dict(
            name=user["display_name"],
            email=user["email"],
            quota=self._api("quota"),
            submissions=len(rows),
            best_public_score=max(scores, default=None),
            rank=board.get("rank"),
            published_score=board.get("score"),
            mentor=user.get("mentor"),
        )

    def status(self, sid=None, watch=False) -> dict:
        if sid is None:
            rows = self.history()
            if not rows:
                return {"status": "No submissions"}
            sid = rows[0]["id"]
        while True:
            result = self._api(f"submissions/{int(sid)}")
            stage = result["status"]
            if stage == "QUEUED":
                job = self._api("me/status")
                if job and job["id"] == result["id"]:
                    result.update(ahead=job["ahead"], eta_s=job["eta_s"])
            if stage not in {
                "QUEUED",
                "FINGERPRINTING",
                "INSTALLING",
                "SMOKE_TEST",
                "RUNNING",
                "EVALUATING",
            }:
                row = next((r for r in self.history() if r["id"] == result["id"]), {})
                result["public_score"] = row.get("public_score")
                return result
            if not watch:
                return result
            self.progress(
                f"#{sid} {stage}"
                + (f" ({result['ahead']} ahead)" if "ahead" in result else "")
            )
            time.sleep(random.uniform(5, 10))
