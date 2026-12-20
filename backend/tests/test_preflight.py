import json
import pytest
from deploy.preflight import check


@pytest.fixture
def services(tmp_path):
    images = tmp_path / "images"
    images.mkdir()
    for name in ["a.jpg", "b.png"]:
        (images / name).write_bytes(b"fixture")
    truth = tmp_path / "labels.csv"
    truth.write_text("image_id,label\na.jpg,x\nb.png,y\n")
    return {
        "api": {"cpuset":"0-1", "environment":dict(
            FIREBASE_PROJECT_ID="competition", SUPER_ADMIN_EMAIL="club@iiti.ac.in",
            ADMIN_EMAILS="", ALLOW_NON_INSTITUTE_ADMINS="false",
            FRONTEND_ORIGIN="https://example.org", COMPETITION_START="1",
            COMPETITION_END="2", PRIMARY_METRIC="accuracy", CLASSES=json.dumps(["x","y"]),
            ENABLE_PRIVATE_LEADERBOARD="true")},
        "dispatcher":{"environment":dict(GPU_DEVICES="0", STUDENT_CORES="2-3", TEST_DATA_DIR=str(images))},
        "evaluator":{"environment":dict(SPLIT_SEED="test",GROUND_TRUTH=str(truth))},
        "tunnel":{"environment":dict(TUNNEL_TOKEN="fixture")}
    }


def test_ingress(services):
    check(services)
    services["tunnel"]["environment"]["TUNNEL_TOKEN"] = ""
    with pytest.raises(ValueError, match="token"):
        check(services)
    del services["tunnel"]
    services["caddy"] = {"environment":{"DOMAIN":"api.example.org"}}
    check(services)


@pytest.mark.parametrize("key,value", [
    ("FIREBASE_PROJECT_ID","demo-local"), ("COMPETITION_END","1"),
    ("FRONTEND_ORIGIN","http://localhost"), ("CLASSES",'["x","x"]'),
    ("CLASSES",'["x","z"]'), ("SUPER_ADMIN_EMAIL","owner@iiti.ac.in"),
    ("PORTAL_URL","https://other.example/"), ("PORTAL_URL","https://example.org.evil/"),
    ("PORTAL_URL","https://example.org/?sdk=1"),
    ("PUBLIC_ACCESS_MODE", "api"),
])
def test_invalid_config(services,key,value):
    services["api"]["environment"][key] = value
    with pytest.raises(ValueError):
        check(services)


def test_labels_excluded_from_images(services,tmp_path):
    path = tmp_path / "images" / "labels.csv"
    (tmp_path / "labels.csv").rename(path)
    services["evaluator"]["environment"]["GROUND_TRUTH"] = str(path)
    with pytest.raises(ValueError,match="separate"):
        check(services)


def test_portal_url(services):
    for value in ("", "https://example.org", "https://example.org/induction/"):
        services["api"]["environment"]["PORTAL_URL"] = value
        check(services)


def test_ingress_mode_matches_profile(services):
    services["api"]["environment"]["PUBLIC_ACCESS_MODE"] = "tunnel"
    check(services)
    services["api"]["environment"]["PUBLIC_ACCESS_MODE"] = "caddy"
    with pytest.raises(ValueError, match="PUBLIC_ACCESS_MODE"):
        check(services)
