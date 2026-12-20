import datetime
import json
import math
from importlib import import_module

import pytest


@pytest.fixture
def app_env(monkeypatch):
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "demo-cynaptics")
    monkeypatch.setenv("SUPER_ADMIN_EMAIL", "owner@iiti.ac.in")


def test_portal_advertised_to_sdk(app_env):
    Settings = import_module("app.config").Settings

    def settings(**values):
        return Settings(_env_file=None, development=values.pop("development", False), **values)

    assert settings(development=True).portal is None
    assert settings(development=True, portal_url="http://127.0.0.1:8000/").portal == "http://127.0.0.1:8000"
    assert settings(frontend_origin="https://club.example").portal == "https://club.example"
    assert settings(frontend_origin="https://club.github.io",
                    portal_url="https://club.github.io/induction/").portal == "https://club.github.io/induction"


def test_json_matches_previous_encoder(app_env):
    dumps = import_module("app.main").dumps
    value = {"name": "Ishaan \u00e9", 1: [1.5, None, True],
             "at": datetime.datetime(2026, 1, 2, 3, 4, 5)}
    raw = dumps(value)
    assert raw == '{"name":"Ishaan \u00e9","1":[1.5,null,true],"at":"2026-01-02T03:04:05"}'.encode()
    assert json.loads(raw)["name"] == "Ishaan \u00e9"
    with pytest.raises(ValueError):
        dumps({"score": math.nan})
