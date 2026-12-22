"""Multiple owners and the owner-controlled leaderboard switch."""
import sqlite3
import time
from importlib import import_module

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import URL
from sqlalchemy.ext.asyncio import create_async_engine

PRIMARY, SECOND, ADMIN, STUDENT = "owner@iiti.ac.in", "second@iiti.ac.in", "admin@iiti.ac.in", "cse001@iiti.ac.in"
REASON = "Organiser team change"


def start(tmp_path, monkeypatch):
    path = tmp_path / "roles.db"
    monkeypatch.delenv("RATE_LIMIT_DB", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(path))
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "demo-cynaptics")
    monkeypatch.setenv("SUPER_ADMIN_EMAIL", PRIMARY)
    api = import_module("app.main")
    engine = create_async_engine(URL.create("sqlite+aiosqlite", database=str(path)))
    monkeypatch.setattr(api.cfg, "database_path", str(path))
    monkeypatch.setattr(api.cfg, "admin_emails", ADMIN)
    monkeypatch.setattr(api.cfg, "development", True)
    monkeypatch.setattr(api, "db", engine)
    monkeypatch.setattr(api.submissions, "db", engine)
    monkeypatch.setattr(api.submissions, "scratch", tmp_path / "scratch")
    command.upgrade(Config("alembic.ini"), "head")
    monkeypatch.setattr(api.auth, "verify_id_token", lambda email, app: dict(
        sub=email, email=email, email_verified=True, firebase={"sign_in_provider": "google.com"}))
    return api, path


def h(email):
    return {"Authorization": "Bearer " + email}


def grant(c, actor, email, role, method="PUT"):
    body = dict(email=email, reason=REASON, confirmation=email, role=role)
    return c.request(method, "/api/v1/admin/admins", json=body, headers=h(actor))


def test_primary_owner_grants_owner(tmp_path, monkeypatch):
    api, path = start(tmp_path, monkeypatch)
    with TestClient(api.app) as c:
        assert c.get("/api/v1/me", headers=h(SECOND)).json()["role"] == "student"
        # Admins cannot change access at all.
        assert grant(c, ADMIN, SECOND, "owner").status_code == 403
        assert grant(c, PRIMARY, SECOND, "owner").status_code == 200
        assert c.get("/api/v1/me", headers=h(SECOND)).json()["role"] == "super_admin"
        listing = c.get("/api/v1/admin/admins", headers=h(PRIMARY)).json()
        assert listing["locked"] == PRIMARY and listing["owners"] == [SECOND] and listing["manage_owners"]
        assert c.get("/api/v1/admin/admins", headers=h(SECOND)).json()["manage_owners"] is False

        # A second owner has owner powers and can manage admins, but not owners.
        assert grant(c, SECOND, "new.admin@iiti.ac.in", "admin").status_code == 200
        assert grant(c, SECOND, "third@iiti.ac.in", "owner").status_code == 403
        assert grant(c, SECOND, PRIMARY, "admin", "DELETE").status_code == 403
        assert grant(c, SECOND, SECOND, "admin").status_code == 403
        r = c.post("/api/v1/admin/action/settings/quota/set", headers=h(SECOND),
                   json=dict(reason=REASON, confirmation="quota", value="4"))
        assert r.status_code == 200

        # Admins see owners only as "Admin" and cannot act on them.
        users = c.get("/api/v1/admin/data/users", headers=h(ADMIN)).json()
        assert SECOND not in {u["email"] for u in users}
        audit = c.get("/api/v1/admin/data/audit", headers=h(ADMIN)).json()
        assert all(SECOND not in str(row) and PRIMARY not in str(row) for row in audit)
        uid = c.get("/api/v1/me", headers=h(SECOND)).json()["uid"]
        r = c.post(f"/api/v1/admin/action/users/{uid}/ban", headers=h(PRIMARY),
                   json=dict(reason=REASON, confirmation=uid))
        assert r.status_code == 422

        # Removing Owner takes effect on the next request and is audited with the real actor.
        assert grant(c, PRIMARY, SECOND, "admin", "DELETE").status_code == 200
        assert c.get("/api/v1/me", headers=h(SECOND)).json()["role"] == "student"
        assert grant(c, PRIMARY, SECOND, "admin", "DELETE").status_code == 409
    with sqlite3.connect(path) as db:
        rows = db.execute("""SELECT actor_email,action,after_json FROM audit_log
            WHERE target_type='admin' AND target_id=? ORDER BY id""", (SECOND,)).fetchall()
        assert rows == [(PRIMARY, "add", '{"role":"owner"}'), (PRIMARY, "remove", '{"role":"student"}')]
        assert db.execute("SELECT role FROM users WHERE email=?", (SECOND,)).fetchone() == ("student",)


def test_leaderboard_switch(tmp_path, monkeypatch):
    api, path = start(tmp_path, monkeypatch)

    def setting(c, actor, key, value):
        return c.post(f"/api/v1/admin/action/settings/{key}/set", headers=h(actor),
                      json=dict(reason=REASON, confirmation=key, value=value))

    with TestClient(api.app) as c:
        uid = c.get("/api/v1/me", headers=h(STUDENT)).json()["uid"]
        assert c.patch("/api/v1/me", headers=h(STUDENT), json=dict(
            display_name="Asha", full_name="Asha Rao", roll_number="CSE001")).status_code == 200
        with sqlite3.connect(path) as db:
            db.execute("""INSERT INTO submissions(id,user_id,zip_sha256,submission_uuid,code_uuid,weights_uuid,status,finished_at)
                VALUES(1,?,'z','s','c','w','COMPLETED',unixepoch())""", (uid,))
            db.execute("INSERT INTO evaluations(submission_id,public_score,public_f1) VALUES(1,0.9,0.8)")
        assert setting(c, PRIMARY, "leaderboard", "1").status_code == 200  # also rebuilds the board
        assert c.get("/api/v1/leaderboard", headers=h(STUDENT)).json()[0]["display_name"] == "Asha"
        assert c.get("/api/v1/competition", headers=h(STUDENT)).json()["leaderboard"] == {"open": True, "opens_at": 0}

        # Admins cannot change it; owners can.
        assert setting(c, ADMIN, "leaderboard", "0").status_code == 403
        assert setting(c, PRIMARY, "leaderboard_opens", "400").status_code == 422
        before = time.time()
        assert setting(c, PRIMARY, "leaderboard_opens", "3").status_code == 200
        state = c.get("/api/v1/competition", headers=h(STUDENT)).json()["leaderboard"]
        assert state["open"] is False and before + 3 * 86400 - 5 <= state["opens_at"] <= time.time() + 3 * 86400
        assert c.get("/api/v1/competition/stats").json()["leaderboard"] == state
        assert c.get("/api/v1/leaderboard", headers=h(STUDENT)).json() == []
        assert c.get("/api/v1/leaderboard/me", headers=h(STUDENT)).json() is None
        closed_tag = c.get("/api/v1/leaderboard", headers=h(STUDENT)).headers["etag"]
        assert len(c.get("/api/v1/leaderboard", headers=h(ADMIN)).json()) == 1

        # The schedule opens it by itself once the time has passed.
        with sqlite3.connect(path) as db:
            db.execute("UPDATE settings SET value=CAST(unixepoch()-1 AS TEXT) WHERE key='leaderboard_opens'")
        assert c.get("/api/v1/competition", headers=h(STUDENT)).json()["leaderboard"]["open"] is True
        assert c.get("/api/v1/leaderboard/me", headers=h(STUDENT)).json()["rank"] == 1
        # A browser that cached the closed reply gets the rankings, not a 304.
        assert len(c.get("/api/v1/leaderboard", headers={**h(STUDENT), "If-None-Match": closed_tag}).json()) == 1
        # Entering 0 after it opened clears the schedule and leaves it open.
        assert setting(c, PRIMARY, "leaderboard_opens", "0").status_code == 200
        assert c.get("/api/v1/competition", headers=h(STUDENT)).json()["leaderboard"] == {"open": True, "opens_at": 0}

        # Turning it off again drops the past schedule, with no opening date.
        assert setting(c, PRIMARY, "leaderboard", "0").status_code == 200
        assert c.get("/api/v1/competition", headers=h(STUDENT)).json()["leaderboard"] == {"open": False, "opens_at": 0}
        assert c.get("/api/v1/leaderboard", headers=h(STUDENT)).json() == []
        assert setting(c, PRIMARY, "leaderboard", "1").status_code == 200
        overview = c.get("/api/v1/admin/overview", headers=h(ADMIN)).json()
        assert overview["users"] == overview["active"] == 1  # organisers are not counted as students
        assert c.get("/api/v1/admin/data/submissions", headers=h(ADMIN)).json()[0]["student"] == "Asha"
        assert len(c.get("/api/v1/leaderboard", headers=h(STUDENT)).json()) == 1
