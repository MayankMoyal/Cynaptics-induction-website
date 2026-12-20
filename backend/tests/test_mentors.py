from importlib import import_module

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import URL
from sqlalchemy.ext.asyncio import create_async_engine

OWNER, ADMIN, STUDENT, OTHER = "owner@iiti.ac.in", "admin@iiti.ac.in", "cse001@iiti.ac.in", "ee002@iiti.ac.in"


def test_mentor_assignments(tmp_path, monkeypatch):
    path = tmp_path / "mentors.db"
    monkeypatch.delenv("RATE_LIMIT_DB", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(path))
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "demo-cynaptics")
    monkeypatch.setenv("SUPER_ADMIN_EMAIL", OWNER)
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
    h = lambda email: {"Authorization": "Bearer " + email}
    reason = "Mentor list from the club"

    with TestClient(api.app) as c:
        assert c.get("/api/v1/me", headers=h(STUDENT)).json()["mentor"] is None
        # Students cannot see or change assignments.
        assert c.get("/api/v1/admin/mentors/summary", headers=h(STUDENT)).status_code == 404

        bad = "student_email,roll_number,mentor_name,mentor_phone,mentor_email\n" \
              ",CSE001,Asha Rao,+91 98765 43210,\nx@gmail.com,,Ravi,,ravi@iiti.ac.in\n,CSE001,Dup,,d@iiti.ac.in\n"
        r = c.post("/api/v1/admin/mentors/import", json=dict(csv=bad, reason=reason), headers=h(ADMIN))
        assert r.status_code == 422
        assert [d["field"] for d in r.json()["error"]["details"]] == ["line 3", "line 4"]
        many_bad = "student_email,mentor_name,mentor_phone\n\n" + "bad email@iiti.ac.in,Asha,9876543210\n" * 101
        r = c.post("/api/v1/admin/mentors/import", json=dict(csv=many_bad, reason=reason), headers=h(ADMIN))
        assert r.status_code == 422
        assert [d["field"] for d in r.json()["error"]["details"]] == [f"line {i}" for i in range(3, 104)]
        assert c.get("/api/v1/admin/mentors/summary", headers=h(ADMIN)).json()["assigned"] == 0

        good = "\ufeffstudent_email,roll_number,mentor_name,mentor_phone,mentor_email\n" \
               ",CSE001,Asha  Rao,+91 98765 43210,ASHA@iiti.ac.in\n" + OTHER + ",,Ravi Kumar,,ravi@iiti.ac.in\n\n"
        r = c.post("/api/v1/admin/mentors/import", json=dict(csv=good, reason=reason), headers=h(ADMIN))
        assert r.status_code == 200 and r.json()["imported"] == 2
        assert set(r.json()["unmatched"]) == {"CSE001", OTHER}

        # A roll-number assignment reaches the student once they register, whatever the case.
        profile = dict(full_name="Cee Student", display_name="Cee", roll_number="cse001")
        saved = c.patch("/api/v1/me", json=profile, headers=h(STUDENT)).json()
        expected = {"name": "Asha Rao", "email": "asha@iiti.ac.in", "phone": "+91 98765 43210"}
        assert saved["mentor"] == expected
        assert c.get("/api/v1/me", headers=h(STUDENT)).json()["mentor"] == expected
        assert c.get("/api/v1/me", headers=h(OTHER)).json()["mentor"]["name"] == "Ravi Kumar"

        uid = c.get("/api/v1/me", headers=h(STUDENT)).json()["uid"]
        url = f"/api/v1/admin/mentors/user/{uid}"
        assert c.put(url, json=dict(name="X", phone="1"), headers=h(ADMIN)).status_code == 422
        r = c.put(url, json=dict(name="Meera Iyer", phone="9876543210"), headers=h(ADMIN))
        assert r.json()["mentor"] == {"name": "Meera Iyer", "email": None, "phone": "9876543210"}
        assert c.get(url, headers=h(OWNER)).json()["name"] == "Meera Iyer"
        assert c.get("/api/v1/me", headers=h(STUDENT)).json()["mentor"]["name"] == "Meera Iyer"
        summary = c.get("/api/v1/admin/mentors/summary", headers=h(ADMIN)).json()
        assert summary == {"assigned": 2, "waiting": 0, "without": 0}
        assert c.request("DELETE", url, headers=h(ADMIN)).status_code == 200
        assert c.get("/api/v1/me", headers=h(STUDENT)).json()["mentor"] is None

        # Replace clears the old list; the generic admin table lists assignments.
        r = c.post("/api/v1/admin/mentors/import", json=dict(csv="roll_number,mentor_name,mentor_email\nCSE001,Asha Rao,a@iiti.ac.in\n",
                                                         replace=True, reason=reason), headers=h(OWNER))
        assert r.json() == {"imported": 1, "unmatched": []}
        assert [m["roll_number"] for m in c.get("/api/v1/admin/data/mentors", headers=h(ADMIN)).json()] == ["CSE001"]
        assert c.get("/api/v1/me", headers=h(OTHER)).json()["mentor"] is None
        audit = c.get("/api/v1/admin/data/audit", headers=h(OWNER)).json()
        assert {a["action"] for a in audit if a["target_type"] in ("mentor", "mentors")} == {"import", "assign", "remove", "replace"}
