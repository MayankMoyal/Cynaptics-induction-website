import sqlite3
from importlib import import_module

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient


def test_identity(tmp_path, monkeypatch):
    path = tmp_path / "identity.db"
    monkeypatch.delenv("RATE_LIMIT_DB",raising=False)
    owner = "owner@iiti.ac.in"
    student = "student@iiti.ac.in"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "demo-cynaptics")
    monkeypatch.setenv("SUPER_ADMIN_EMAIL", owner)
    monkeypatch.setenv("ADMIN_EMAILS", student)
    api = import_module("app.main")
    from sqlalchemy import URL
    from sqlalchemy.ext.asyncio import create_async_engine
    engine = create_async_engine(URL.create("sqlite+aiosqlite",database=str(path)))
    monkeypatch.setattr(api.cfg,"database_path",str(path))
    monkeypatch.setattr(api.cfg,"admin_emails",student)
    monkeypatch.setattr(api.cfg,"development",True)
    monkeypatch.setattr(api,"db",engine)
    monkeypatch.setattr(api.submissions,"db",engine)
    monkeypatch.setattr(api.submissions,"scratch",tmp_path/"scratch")
    command.upgrade(Config("alembic.ini"), "head")

    def verify(email, app):
        return dict(sub=email,email=email,email_verified=not email.startswith("unverified"),
                    firebase={"sign_in_provider":"password" if email.startswith("password") else "google.com"})

    with TestClient(api.app) as client:
        response = client.get("/api/v1/me", headers={"Authorization":"Bearer malformed"})
        assert response.status_code == 401
    monkeypatch.setattr(api.auth,"verify_id_token",verify)
    def headers(email):
        return {"Authorization":"Bearer "+email}

    url = "/api/v1/admin/admins"
    body = dict(email=student,reason="Committee change",confirmation=student)
    with TestClient(api.app) as c:
        assert c.get("/api/v1/me").status_code == 401
        for name in ["bad@evil-iiti.ac.in","unverified@iiti.ac.in","password@iiti.ac.in"]:
            assert c.get("/api/v1/me",headers=headers(name)).status_code == 403
        assert c.get(url,headers=headers(student)).status_code == 404
        assert c.get(url,headers=headers(owner)).status_code == 200
        assert c.put(url,json=body,headers=headers(student)).status_code == 403
        assert c.request("DELETE",url,json=dict(body,email=owner,confirmation=owner),headers=headers(owner)).status_code == 403
        assert c.request("DELETE",url,json=body,headers=headers(owner)).status_code == 200
        assert c.get(url,headers=headers(student)).status_code == 404
        from io import BytesIO
        from pathlib import Path
        from zipfile import ZipFile
        data = BytesIO()
        root = Path(__file__).resolve().parents[2]/"starter_kit"/"submission"
        # The validator starts a fresh interpreter outside pytest's pythonpath.
        monkeypatch.setenv("PYTHONPATH",str(root.parents[1]))
        with ZipFile(data,"w") as z:
            for p in root.rglob("*"):
                if p.is_file():
                    z.write(p,p.relative_to(root).as_posix())
        student_headers = headers(student)
        profile = dict(display_name="Tester",full_name="Student Tester",roll_number="EE1234")
        result=c.patch("/api/v1/me",headers=student_headers,json=profile)
        assert result.status_code==200 and not {"branch","year"}.intersection(result.json())
        bad=c.patch("/api/v1/me",headers=student_headers,json=dict(profile,display_name=" ",roll_number="12 3"))
        assert bad.status_code==422
        assert "pattern" not in bad.text and "display name" in bad.text and "roll number" in bad.text
        saved=c.patch("/api/v1/me",headers=student_headers,json=dict(profile,display_name=" Tester "))
        assert saved.status_code==200 and saved.json()["display_name"]=="Tester"
        uploads = "/api/v1/uploads/"
        key = c.post(uploads+"init",headers=student_headers,json={"size_bytes":len(data.getvalue())}).json()["id"]
        assert c.put(uploads+key+"/chunks/0",headers=student_headers,content=data.getvalue()).status_code==200
        result = c.post(uploads+key+"/complete",headers=student_headers)
        assert result.status_code==202, result.text
        # One job at a time: a second upload is refused before any bytes are sent.
        again = c.post(uploads+"init",headers=student_headers,json={"size_bytes":len(data.getvalue())})
        assert again.status_code==409 and "in progress" in again.text
        with sqlite3.connect(path) as writer:
            writer.execute("UPDATE submissions SET status='COMPLETED'")
            writer.execute("UPDATE users SET extra_submissions=-2 WHERE uid=?",(student,))
        # No quota left: also refused before the upload.
        spent = c.post(uploads+"init",headers=student_headers,json={"size_bytes":len(data.getvalue())})
        assert spent.status_code==429 and "limit reached" in spent.text
        with sqlite3.connect(path) as writer:
            writer.execute("UPDATE users SET extra_submissions=0 WHERE uid=?",(student,))
        assert c.get("/api/v1/quota",headers=student_headers).json()["remaining"]==2
        assert c.get("/api/v1/admin/overview",headers=student_headers).status_code==404
        board = c.get("/api/v1/leaderboard",headers=student_headers)
        with sqlite3.connect(path,timeout=1) as writer:
            writer.execute("BEGIN IMMEDIATE")
            assert c.get("/api/v1/me/status",headers=student_headers).status_code==200
            assert writer.execute("SELECT count(*) FROM buckets").fetchone()[0]==0
        with sqlite3.connect(str(path)+".limits.db") as limits:
            # Hourly upload limits persist across restarts; per-minute API limits live in worker memory.
            assert limits.execute("SELECT count(*) FROM buckets WHERE key=?",("upload:"+student,)).fetchone()[0]==1
            assert limits.execute("SELECT count(*) FROM buckets WHERE key=?",("uid:"+student,)).fetchone()[0]==0
        assert c.get("/api/v1/leaderboard",headers={**student_headers,"If-None-Match":board.headers["etag"]}).status_code==304
        assert c.post("/api/v1/admin/announcements",headers=headers(owner),json=dict(title="Notice",body_md="Hello",status="published")).status_code==200
        assert c.get("/api/v1/announcements",headers=student_headers).json()[0]["title"]=="Notice"
        assert c.post("/api/v1/admin/shortlists",headers=headers(owner),json=dict(name="First",top=5,minimum=0)).status_code==200
    with TestClient(api.app) as c:
        assert c.get(url,headers=headers(student)).status_code == 404
        assert c.put(url,json=body,headers=headers(owner)).status_code == 200
        assert c.get(url,headers=headers(student)).status_code == 404
        assert c.get("/api/v1/admin/overview",headers=headers(student)).status_code == 200
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT count(*) FROM audit_log").fetchone()[0] == 4
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM audit_log")
