"""Check resolved Compose settings without printing their values."""
import csv
import json
import re
import sys
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def cores(value):
    result = set()
    for part in value.split(","):
        require(re.fullmatch(r"\d{1,5}(-\d{1,5})?", part), "Invalid CPU list")
        a, b = int(part.split("-")[0]), int(part.split("-")[-1])
        require(a <= b, "Reversed CPU range")
        result.update(range(a, b + 1))
    return result


def dataset(images, truth, classes, private):
    require(images.is_absolute() and truth.is_absolute() and images.is_dir()
            and truth.is_file(), "Check TEST_DATA_DIR and GROUND_TRUTH")
    require(images.resolve() == images and truth.resolve() == truth
            and images not in truth.parents and images.parent != images,
            "Use separate canonical paths for hidden images and labels")
    names = set()
    for p in images.iterdir():
        require(not p.is_symlink() and p.is_file() and p.stat().st_nlink == 1
                and p.stat().st_size and p.suffix.lower() in {".png",".jpg",".jpeg",".webp",".bmp"},
                "Hidden directory must contain only nonempty, unlinked image files")
        names.add(p.name)
    require(len(names) >= (2 if private else 1), "Too few hidden images")
    with truth.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        require(next(reader, None) == ["image_id","label"], "Expected image_id,label header")
        for row in reader:
            require(len(row) == 2 and row[0] in names and row[1] in classes,
                    f"Invalid class, duplicate or unknown image at CSV line {reader.line_num}")
            names.remove(row[0])
    require(not names, "Missing labels for hidden images")


def check(services):
    api = services["api"]
    env = api["environment"]
    worker = services["dispatcher"]["environment"]
    scorer = services["evaluator"]["environment"]
    require(not env["FIREBASE_PROJECT_ID"].startswith("demo-"), "Set production FIREBASE_PROJECT_ID")
    require(env["SUPER_ADMIN_EMAIL"].lower() != "owner@iiti.ac.in", "Replace sample SUPER_ADMIN_EMAIL")
    for address in [env["SUPER_ADMIN_EMAIL"], *filter(None, env["ADMIN_EMAILS"].split(","))]:
        suffix = r"iiti\.ac\.in" if env["ALLOW_NON_INSTITUTE_ADMINS"].lower() != "true" else r"[^@\s]+"
        require(re.fullmatch(r"[^@\s]+@" + suffix, address.strip().lower()), "Invalid administrator email")
    require(re.fullmatch(r"https://[\w.-]+\.[a-zA-Z]+(:\d+)?", env["FRONTEND_ORIGIN"]),
            "Use an HTTPS FRONTEND_ORIGIN without path or trailing slash")
    portal = env.get("PORTAL_URL", "")
    require(not portal or (portal.rstrip("/") + "/").startswith(env["FRONTEND_ORIGIN"] + "/") and "?" not in portal and "#" not in portal,
            "PORTAL_URL must be a page on FRONTEND_ORIGIN, for example FRONTEND_ORIGIN/repo/")
    require(0 < int(env["COMPETITION_START"]) < int(env["COMPETITION_END"]) < 10**10,
            "Set ordered competition timestamps in Unix seconds")
    require(env["PRIMARY_METRIC"] in {"accuracy","macro_f1","weighted_f1"}, "Invalid primary metric")
    require(scorer["SPLIT_SEED"] != "demo", "Replace sample SPLIT_SEED")
    require(not cores(api["cpuset"]) & cores(worker["STUDENT_CORES"]), "Overlapping web and student CPUs")
    require(re.fullmatch(r"\d+(,\d+)*", worker["GPU_DEVICES"]), "Specify GPU indices")
    require(("tunnel" in services) != ("caddy" in services), "Select exactly one ingress profile")
    ingress = "tunnel" if "tunnel" in services else "caddy"
    require(env.get("PUBLIC_ACCESS_MODE", ingress) == ingress,
            "PUBLIC_ACCESS_MODE must match the ingress profile so client addresses are read correctly")
    if "tunnel" in services:
        require(services["tunnel"]["environment"]["TUNNEL_TOKEN"].strip(), "Missing tunnel token")
    else:
        require(re.fullmatch(r"[a-zA-Z0-9.-]+\.[a-zA-Z]+", services["caddy"]["environment"]["DOMAIN"]),
                "Set the Caddy API domain")
    labels = json.loads(env["CLASSES"])
    require(isinstance(labels, list) and 2 <= len(labels) <= 256
            and all(isinstance(x,str) and x.strip() == x and x for x in labels)
            and len(set(labels)) == len(labels), "Set distinct nonempty CLASSES")
    dataset(Path(worker["TEST_DATA_DIR"]), Path(scorer["GROUND_TRUTH"]), labels,
            env["ENABLE_PRIVATE_LEADERBOARD"].lower() != "false")


if __name__ == "__main__":
    try:
        check(json.load(sys.stdin)["services"])
    except (KeyError, TypeError, OSError, csv.Error, UnicodeError, json.JSONDecodeError):
        sys.exit("Preflight failed. Check Compose fields, JSON and dataset read permissions.")
    except ValueError as error:
        sys.exit("Preflight failed. " + str(error))
    print("Production settings and dataset index checked.")
