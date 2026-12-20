"""One client for notebooks, Python scripts and the terminal."""

import io
import json
import os
import random
import sys
import time
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from . import _defaults
from .transfers import Error, Transfers, unpack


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


_DONE = b"""<!doctype html><meta charset="utf-8"><title>Cynaptics CLI</title>
<body style="font:16px system-ui,sans-serif;background:#f3f6fb;color:#111a2e;display:grid;place-items:center;height:100vh;margin:0">
<div style="background:#fff;border:1px solid #d9e1ee;border-radius:16px;padding:32px 40px;max-width:440px">
<h1 style="font-size:22px;margin:0 0 8px">You are signed in to the Cynaptics CLI</h1>
<p style="margin:0;color:#5a6785">You can close this tab and go back to your terminal.</p></div>"""
_FAILED = b"""<!doctype html><meta charset="utf-8"><title>Cynaptics CLI</title>
<p style="font:16px system-ui,sans-serif">This sign-in link is not for this terminal. Run cynaptics login again.</p>"""


class _Callback:
    """One-shot listener on 127.0.0.1 that receives the browser's login grant.

    Only a browser on this computer can reach it, so a login link sent by someone else
    cannot sign their terminal in to your account."""

    def __init__(self):
        import secrets
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from urllib.parse import parse_qs

        self.state, self.grant, self.done = secrets.token_urlsafe(24), None, threading.Event()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                url = urlsplit(self.path)
                query = parse_qs(url.query)
                state, grant = query.get("state", [""])[0], query.get("grant", [""])[0]
                ok = url.path == "/callback" and grant and secrets.compare_digest(state, outer.state)
                self.send_response(200 if ok else 400)
                for header, value in (("Content-Type", "text/html; charset=utf-8"), ("Cache-Control", "no-store"),
                                      ("Referrer-Policy", "no-referrer")):
                    self.send_header(header, value)
                self.end_headers()
                self.wfile.write(_DONE if ok else _FAILED)
                if ok and not outer.done.is_set():
                    outer.grant = grant
                    outer.done.set()

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def wait(self, timeout):
        # Short slices keep Ctrl+C responsive on Windows.
        end = time.monotonic() + timeout
        while not self.done.wait(1) and time.monotonic() < end:
            pass
        return self.grant

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Client(Transfers):
    def __init__(self, url=None, *, portal=None, state=None, http=None, progress=None):
        self.url = (url or os.getenv("CYNAPTICS_URL") or _defaults.URL).rstrip("/")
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
        self._advertised = None

    def close(self):
        self.http.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _keyring(self):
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
        return backend

    @property
    def _file(self):
        return self.state / "credentials.json"

    def _saved(self):
        try:
            return json.loads(self._file.read_text())
        except (OSError, ValueError):
            return {}

    def _write(self, data):
        # Like gh: without an OS keychain the login lives in a file only this user can read.
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = self._file.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        os.replace(tmp, self._file)

    def _store(self, action):
        if action == "read" and ("google.colab" in sys.modules or os.getenv("COLAB_RELEASE_TAG")):
            try:
                from google.colab import userdata

                origin, sep, secret = (userdata.get("CYNAPTICS_SESSION") or "").partition("|")
                if sep and origin == self.url:
                    self._secret = secret
                    return
            except Exception:
                pass
        try:
            backend = self._keyring()
        except Exception:
            backend = None
        saved = self._saved()
        if action == "read":
            try:
                self._secret = backend and backend.get_password(self._service, "student")
            except Exception:
                self._secret = None
            self._secret = self._secret or saved.get(self.url)
        elif action == "save":
            try:
                backend.set_password(self._service, "student", self._secret)
                if saved.pop(self.url, None):
                    self._write(saved)
                return
            except Exception:
                pass
            try:
                self._write(dict(saved, **{self.url: self._secret}))
                where = str(self._file).replace(str(Path.home()), "~", 1)
                self.progress(f"Login saved for next time in {where} (only you can read it).")
            except OSError:
                self.progress("Could not save your login. It lasts for this process only.")
        else:
            try:
                backend.delete_password(self._service, "student")
            except Exception:
                pass
            if saved.pop(self.url, None) is not None:
                self._write(saved)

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
            raise Error("No server configured. Set CYNAPTICS_URL or reinstall the CLI from the portal.")
        refreshed = False
        # Uploads ride out a server restart; everything else reports trouble within seconds.
        attempts = 6 if path.startswith("uploads") else 4
        for i in range(attempts):
            if auth and not self._access:
                self._refresh()
            headers = {"Authorization": "Bearer " + self._access} if auth else {}
            delay = 2**i + random.random()
            try:
                r = self.http.request(
                    method, self.url + "/api/v1/" + path, headers=headers, **kwargs
                )
            except httpx.TransportError:
                error = Error(f"Cannot reach the Cynaptics server at {self.url}. Check your connection and try again.")
            else:
                if r.is_success:
                    return r.json()
                if auth and r.status_code == 401 and not refreshed:
                    self._refresh()
                    refreshed = True
                    continue
                try:
                    body = r.json()["error"]
                    message = body["message"]
                    # Validation errors carry one message per field; show them all.
                    hints = [d["message"] for d in body.get("details") or [] if isinstance(d, dict) and d.get("message")]
                    if len(set(hints)) > 1:
                        message = " ".join(dict.fromkeys(hints))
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
            if not retry or i >= attempts - 1:
                raise error
            self.progress(f"{error} Retrying in {delay:.0f}s...")
            time.sleep(delay)
        raise Error("Retry limit reached")

    def login(self, browser=True):
        """Sign in. With a browser this works like logging in to the website: the browser opens,
        you sign in, and the terminal continues by itself. browser=False prints a link and code
        to approve on any device (SSH sessions, servers, notebooks)."""
        if not self.url:
            raise Error("No server configured. Set CYNAPTICS_URL or reinstall the CLI from the portal.")
        if self._load():
            try:
                return self._api("me")
            except Error as exc:
                if exc.status != 401:
                    raise
        pair = self._api("sdk/start", "POST", auth=False, retry=False)
        # The start reply is the server's answer; an empty portal means the API origin serves it.
        portal = self._portal(pair.get("portal") or "")
        manual = portal + "/?sdk=" + pair["code"] + "#info"
        if browser and "google.colab" not in sys.modules and "ipykernel" not in sys.modules:
            try:
                callback = _Callback()
            except OSError:
                callback = None
            if callback:
                try:
                    link = f"{portal}/?sdk={pair['code']}&cli={callback.port}&state={callback.state}#info"
                    if webbrowser.open(link):
                        self._waiting("browser", link, pair["code"])
                        grant = callback.wait(300)
                        if not grant:
                            raise Error("Sign-in timed out. Run cynaptics login again.")
                        data = self._api("sdk/exchange", "POST", auth=False, retry=False,
                                         json={"secret": pair["device"], "grant": grant})
                        if data.get("pending"):
                            raise Error("The browser sign-in did not finish. Run cynaptics login again.")
                        return self._finish(data["secret"])
                finally:
                    callback.close()
        self._waiting("device", manual, pair["code"])
        end = time.monotonic() + 300
        while time.monotonic() < end:
            time.sleep(3)
            data = self._api("sdk/exchange", "POST", auth=False, retry=False, json={"secret": pair["device"]})
            if not data.get("pending"):
                return self._finish(data["secret"])
        raise Error("Approval expired. Run cynaptics login again.")

    def _waiting(self, kind, link, code):
        """Tell the user where to sign in. The CLI shows this with a spinner."""
        if kind == "browser":
            self.progress("Opened your browser. Sign in there and this terminal continues by itself.\n"
                          f"If no browser opened, visit: {link}\n"
                          "Signing in on another device? Press Ctrl+C and run: cynaptics login --no-browser")
        else:
            self.progress(f"Open this link on any device and sign in with your institute account:\n{link}\n"
                          f"Press Authorize if the page shows the code {code}. Waiting...")

    def _finish(self, secret):
        self._secret = secret
        self._refresh()
        result = self._api("me")
        self._store("save")
        return result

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

    def _portal(self, advertised=None):
        """The portal page: explicit setting, else what the server advertises, else the API origin."""
        if self._portal_explicit:
            return self.portal
        if advertised is None:
            if self._advertised is None:
                try:
                    self._advertised = self._api("competition/stats", auth=False, retry=False, timeout=10).get("portal") or ""
                except Error:
                    self._advertised = ""
            advertised = self._advertised
        advertised = (advertised or "").rstrip("/")
        return advertised if advertised and _safe(advertised) else self.portal

    def profile(self, full_name=None, display_name=None, roll_number=None) -> dict:
        """Show the profile, or update it when any field is given (unchanged fields are kept)."""
        user = self._api("me")
        if full_name is None and display_name is None and roll_number is None:
            return user
        body = dict(
            full_name=full_name if full_name is not None else user.get("full_name") or "",
            display_name=display_name if display_name is not None else user.get("display_name") or "",
            roll_number=roll_number if roll_number is not None else user.get("roll_number") or "",
        )
        missing = [k for k, v in body.items() if not str(v).strip()]
        if missing:
            flags = ", ".join("--" + k.replace("_", "-") for k in missing)
            raise Error(f"A new profile needs every field. Also give {flags} (or run cynaptics profile to be asked).")
        return self._api("me", "PATCH", json=body, retry=False)

    def competition(self) -> dict:
        return self._api("competition")

    def quota(self) -> dict:
        return self._api("quota")

    def report(self, sid) -> dict:
        return self._api(f"submissions/{int(sid)}/report")

    def logs(self, sid) -> dict:
        return self._api(f"submissions/{int(sid)}/logs")

    def announcements(self) -> list[dict]:
        return self._api("announcements")

    def notifications(self) -> list[dict]:
        return self._api("notifications")

    def results(self) -> list[dict]:
        return self._api("results")

    def mark_read(self, kind, item):
        if kind not in ("announcements", "notifications"):
            raise Error("Mark announcements or notifications as read")
        return self._api(f"{kind}/{int(item)}/read", "POST")

    def sessions(self) -> list[dict]:
        return self._api("sdk/sessions")

    def revoke(self, sid) -> dict:
        if not (isinstance(sid, str) and len(sid) == 32 and all(c in "0123456789abcdef" for c in sid)):
            raise Error("Use a session id from cynaptics sessions")
        return self._api(f"sdk/sessions/{sid}", "DELETE")

    def init(self, path="./cynaptics-starter") -> Path:
        """Download and unpack the public starter kit into a new folder."""
        dest = Path(path).resolve()
        if dest.exists():
            raise Error(f"{dest} already exists. Choose a new folder.")
        url = self._portal() + "/starter_kit.zip"
        try:
            r = httpx.get(url, timeout=60, follow_redirects=True)
        except httpx.HTTPError:
            raise Error("Could not download the starter kit. Check your connection.") from None
        if r.status_code != 200 or not r.content.startswith(b"PK"):
            raise Error(f"Starter kit unavailable at {url} (HTTP {r.status_code})")
        dest.parent.mkdir(parents=True, exist_ok=True)
        unpack(io.BytesIO(r.content), dest)
        return dest

    def history(self) -> list[dict]:
        return self._api("submissions")

    # Hooks for following a submission; the CLI animates its pipeline here.
    def _stage(self, result):
        self.progress(f"#{result['id']} {result['status']}" + (f" ({result['ahead']} ahead)" if "ahead" in result else ""))

    def _wait(self, seconds, result):
        time.sleep(seconds)

    def leaderboard(self, top=10) -> list[dict]:
        return self._api("leaderboard")[: max(0, int(top))]

    def me(self) -> dict:
        user = self._api("me")
        board = (self._api("leaderboard/me") or {}) if user.get("display_name") else {}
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
            profile_complete=bool(user.get("display_name")),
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
            self._stage(result)
            self._wait(random.uniform(5, 10), result)
