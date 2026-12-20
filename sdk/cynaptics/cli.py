import argparse
import json
import sys
from zipfile import BadZipFile

from .client import Client, Error


def main():
    parser = argparse.ArgumentParser(prog="cynaptics")
    parser.add_argument("--url", help="Competition API origin (or set CYNAPTICS_URL)")
    sub = parser.add_subparsers(required=True, dest="command")
    for action in ("login", "logout", "history", "me"):
        sub.add_parser(action)
    for action in ("download", "validate", "submit", "status", "leaderboard"):
        p = sub.add_parser(action)
        if action in ("validate", "submit", "download"):
            p.add_argument(
                "path",
                nargs="?",
                default="./dataset" if action == "download" else "./solution",
            )
        if action in ("status", "submit"):
            p.add_argument("--watch", action="store_true")
        if action == "status":
            p.add_argument("sid", type=int, nargs="?")
        if action == "leaderboard":
            p.add_argument("--top", type=int, default=10)
        if action in ("download", "validate"):
            p.add_argument(
                "--update" if action == "download" else "--offline", action="store_true"
            )
    args = vars(parser.parse_args())
    try:
        client = Client(args.pop("url"))
        command = args.pop("command")
        value = getattr(client, command)(**args)
        if command == "login":
            value = {"signed_in": value["email"]}
        print(json.dumps(value, indent=2, default=str))
    except (Error, OSError, ValueError, BadZipFile) as e:
        print(str(e), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped locally. Accepted jobs stay in the queue.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
