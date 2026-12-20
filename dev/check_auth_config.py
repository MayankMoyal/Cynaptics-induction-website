"""Check live-mode wiring using fictional config, without any Google requests."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import firebase_portal as portal
import local
import os

with tempfile.TemporaryDirectory(dir=local.RUNTIME/"tmp") as folder:
    root=Path(folder)
    path=root/"test.env"
    path.write_text("VITE_FIREBASE_PROJECT_ID=test-portal-x\nVITE_FIREBASE_API_KEY=test-key\n"
                    "VITE_FIREBASE_AUTH_DOMAIN=test-portal-x.firebaseapp.com\nVITE_FIREBASE_APP_ID=test-app\nSUPER_ADMIN_EMAIL=\n")
    settings=portal.live_settings(path)
    assert settings[1]==""
    with patch.object(portal,"live_settings",return_value=settings):
        app=portal.create(root,True,8002)
    from app.main import cfg
    assert not cfg.owner and not cfg.admin_emails and "FIREBASE_AUTH_EMULATOR_HOST" not in os.environ
    with TestClient(app) as client:
        assert "test-portal-x" in client.get("/").text
        assert client.get("/.env").status_code==404
        assert client.post("/local/login").status_code in (404,405)
        def identity(*args):
            return dict(sub="synthetic",email="owner@iiti.ac.in",email_verified=True,firebase={"sign_in_provider":"google.com"})
        app.state.development_verifier=identity
        headers={"Authorization":"Bearer test"}
        assert client.get("/api/v1/me",headers=headers).json()["role"]=="student"
        assert client.get("/api/v1/admin/overview",headers=headers).status_code==404
    print("PASS .env inaccessible, demo owner has only student rights")
    cfg.development=False
    try:
        with TestClient(app):
            raise AssertionError("Production started with blank owner")
    except RuntimeError as exc:
        assert "super administrator" in str(exc)
    print("PASS production refuses blank owner")
