"""cynaptics: the Cynaptics induction portal from your terminal.

Everything a student can do on the website works here too. Run `cynaptics` for the home
screen or `cynaptics --help` for every command.
"""
import argparse
import json
import sys
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from zipfile import BadZipFile

from . import ui
from .client import Client, Error

ACTIVE = {"QUEUED", "FINGERPRINTING", "INSTALLING", "SMOKE_TEST", "RUNNING", "EVALUATING"}
PLAIN = ui.Term(plain=True)


def _version():
    try:
        return version("cynaptics")
    except PackageNotFoundError:
        return "source"


def when(ts):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "-"


def status_text(status):
    return ui.STATUS.get(status) or status.replace("_", " ").capitalize()


def board_closed(competition):
    """Text for a leaderboard the owners have disabled, or None while it is open."""
    lb = (competition or {}).get("leaderboard") or {}
    if lb.get("open", True):
        return None
    if lb.get("opens_at"):
        return f"opens in {ui.until(lb['opens_at'] - time.time())}, on {when(lb['opens_at'])}"
    return "opens when the organisers enable it"


def pct(value):
    return "-" if value is None else f"{100 * value:.2f}%"


def size(n):
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, round(n / 1024))} KB"


def mentor_text(m):
    if not m:
        return "Not assigned yet"
    contact = " / ".join(x for x in (m.get("phone"), m.get("email")) if x)
    return m["name"] + (f"  ({contact})" if contact else "")


def shown(path):
    """A path the way the user would type it: relative to here when possible."""
    import os

    try:
        rel = os.path.relpath(path)
        return rel if not rel.startswith("..") else str(path)
    except ValueError:
        return str(path)


def block(t, title, rows, tone=None):
    return t.panel(title, t.rows(rows), tone)


# ---------------------------------------------------------------- views
def show_me(v, t=PLAIN, competition=None):
    q = v["quota"]
    mentor = v.get("mentor")
    closed = board_closed(competition)
    rows = [
        ("Rank", "Leaderboard disabled", closed) if closed else
        ("Rank", f"#{v['rank']}" if v["rank"] else "Not ranked yet", "on the public leaderboard" if v["rank"] else ""),
        ("Best score", pct(v["best_public_score"]), ""),
        ("Submissions", v["submissions"], ""),
        ("Quota", f"{q['remaining']} of {q['limit']} left", f"rolling {q['hours']} h window"),
        ("Mentor", mentor["name"] if mentor else "Not assigned yet",
         " / ".join(x for x in (mentor.get("phone"), mentor.get("email")) if x) if mentor else ""),
    ]
    if competition and competition.get("end"):
        left = competition["end"] - time.time()
        rows.append(("Deadline", when(competition["end"]), f"{ui.ago(left)} left" if left > 0 else "closed"))
    lines = t.rows(rows)
    if t.fancy:
        # A quota meter under the quota line, aligned with the values.
        width = max(len(r[0]) for r in rows)
        lines.insert(4, "  " + " " * width + "  " + t.bar(q["remaining"] / max(1, q["limit"]), 20))
    out = t.panel(f"{v['name']}  {t.muted(v['email'])}" if t.fancy else f"{v['name']} ({v['email']})", lines)
    if not v.get("profile_complete"):
        out += "\n\n" + t.warn("Your profile is incomplete. Run: cynaptics profile")
    return out


def show_profile(u, t=PLAIN):
    return block(t, "Profile", [("Full name", u.get("full_name") or "-"), ("Leaderboard", u.get("display_name") or "-"),
                                ("Roll number", u.get("roll_number") or "-"), ("Email", u.get("email")),
                                ("Status", u.get("status")), ("Mentor", mentor_text(u.get("mentor")))])


def show_history(rows, t=PLAIN):
    if not rows:
        return "No submissions yet. Package your solution and run: cynaptics submit ./submission"
    return t.table(rows, [
        ("ID", lambda r: f"#{r['id']}", None),
        ("Status", lambda r: status_text(r["status"]), lambda r, s: t.status(r["status"], s)),
        ("Score", lambda r: pct(r["public_score"]), lambda r, s: t.cyan(s, True) if r["public_score"] is not None else t.muted(s)),
        ("Macro F1", lambda r: pct(r["public_f1"]), None),
        ("Submitted", lambda r: when(r["created_at"]), lambda r, s: t.muted(s)),
        ("Note", lambda r: r.get("error_code") or ("held for review" if r.get("held") else ""), lambda r, s: t.warn(s)),
    ])


def show_board(rows, t=PLAIN, me=None, competition=None):
    closed = board_closed(competition)
    if closed:
        return f"The leaderboard is disabled. It {closed}."
    if not rows:
        return "The leaderboard is empty so far."
    medal = {1: "1st", 2: "2nd", 3: "3rd"}

    def mine(r, s):
        return t.cyan(s, True) if me and r["display_name"] == me else t.white(s)
    return t.table(rows, [
        ("Rank", lambda r: medal.get(r["rank"], str(r["rank"])), lambda r, s: t.warn(s) if r["rank"] <= 3 else mine(r, s)),
        ("Name", lambda r: r["display_name"] + ("  < you" if me and r["display_name"] == me else ""), mine),
        ("Score", lambda r: pct(r["score"]), lambda r, s: t.cyan(s, True)),
        ("Macro F1", lambda r: pct(r["macro_f1"]), mine),
    ])


def show_status(r, t=PLAIN):
    if "id" not in r:
        return r.get("status", "")
    rows = [("Status", t.status(r["status"]) if t.color else status_text(r["status"]), "")]
    if "ahead" in r:
        rows.append(("Queue", f"{r['ahead']} ahead", f"about {max(1, r['eta_s'] // 60)} min"))
    if r.get("public_score") is not None:
        rows.append(("Public score", pct(r["public_score"]), "on the public split"))
    if r.get("error_code"):
        rows.append(("Error", r["error_code"], f"details: cynaptics logs {r['id']}"))
    tone = ui.GREEN if r["status"] == "COMPLETED" else ui.RED if r["status"].startswith("FAILED") else None
    return t.panel(f"Submission #{r['id']}", t.rows(rows), tone)


def show_report(r, t=PLAIN):
    def metrics(d):
        lines = []
        for k, v in (d or {}).items():
            if isinstance(v, (int, float)):
                bar = "  " + t.bar(v, 20) if t.fancy else ""
                lines.append("  " + t.muted(k.replace("_", " ").ljust(12)) + "  " + t.white(pct(v).rjust(7), True) + bar)
        return lines or ["  " + t.muted("No report yet")]
    lines = [t.white("  Public split", True), *metrics(r.get("report"))]
    if r.get("private"):
        lines += ["", t.white("  Private split", True), *metrics(r["private"])]
    return t.panel(f"Submission #{r['id']} - {status_text(r['status'])}", lines)


def show_logs(r, t=PLAIN):
    rows = [("Stage", status_text(r["stage"]), ""), ("Error", r.get("code"), "")]
    timings = r.get("timings")
    try:
        timings = json.loads(timings) if isinstance(timings, str) else timings
    except ValueError:
        timings = None
    if isinstance(timings, dict):
        for stage, value in timings.items():
            value = value if isinstance(value, dict) else {"seconds": value}
            parts = [f"{value['seconds']:.1f}s" if isinstance(value.get("seconds"), (int, float)) else "",
                     f"peak GPU {value['peak_gpu_mem_mb']:.0f} MB" if value.get("peak_gpu_mem_mb") else ""]
            rows.append((stage.replace("_", " ").title(), ", ".join(x for x in parts if x) or "done", ""))
    return block(t, "Logs", rows)


def show_info(c, t=PLAIN):
    now = time.time()
    state = ("paused" if c["paused"] or c["maintenance"] else "not started" if c["start"] > now
             else "closed" if c["end"] and c["end"] <= now else "open")
    return block(t, "Competition", [
        ("Submissions", state, f"closes in {ui.ago(c['end'] - now)}" if state == "open" and c["end"] else ""),
        ("Opens", when(c["start"])), ("Closes", when(c["end"])),
        ("Leaderboard", "disabled", board_closed(c)) if board_closed(c) else
        ("Leaderboard", "final (private split)" if c["revealed"] else "frozen" if c["frozen"] else "live (public split)"),
        ("Metric", c["metric"], "macro F1 breaks ties"), ("Classes", ", ".join(c["classes"])),
        ("Limits", f"{c['quota']} per {c['submission_window_hours']} h", f"ZIP up to {c['max_zip_mb']} MB")])


def show_messages(rows, kind, t=PLAIN):
    if not rows:
        return f"No {kind}."
    blocks = []
    for r in rows:
        tag = t.muted("read") if r.get("read_at") else t.cyan("NEW", True)
        body = [("  " + line) for line in ((r.get("body_md") or r.get("body") or "").strip().splitlines() or [""])]
        title = f"#{r['id']} {r['title']}"
        blocks.append(t.panel(f"{title}  {tag}" if t.fancy else f"[{'read' if r.get('read_at') else 'new'}] {title}",
                              [t.white(b) for b in body], None if r.get("read_at") else ui.CYAN))
    return "\n\n".join(blocks)


def show_results(rows, t=PLAIN):
    if not rows:
        return "No results have been published yet."
    out = []
    for r in rows:
        verdict = t.green("You are shortlisted.") if r["selected"] else t.muted("Not shortlisted this round.")
        lines = ["  " + verdict] + [("  " + t.white(x)) for x in (r.get("message_md") or "").strip().splitlines()]
        out.append(t.panel(r["name"], lines, ui.GREEN if r["selected"] else None) if t.fancy
                   else f"{r['name']}: {'You are shortlisted.' if r['selected'] else 'Not shortlisted this round.'}"
                   + ("\n" + r["message_md"].strip() if r.get("message_md") else ""))
    return "\n\n".join(out)


def show_sessions(rows, t=PLAIN):
    if not rows:
        return "No active sessions."
    return t.table(rows, [("ID", lambda r: r["id"], lambda r, s: t.muted(s)), ("Label", lambda r: r["label"], None),
                          ("Created", lambda r: when(r["created"]), None), ("Expires", lambda r: when(r["expires"]), None)])


# ---------------------------------------------------------------- live client
class Styled(Client):
    """Draws progress bars, spinners and the live pipeline while the client works."""

    def __init__(self, url, term):
        self.t = term
        self.spinner = None
        super().__init__(url, progress=lambda m: self.t.note(m))

    def _waiting(self, kind, link, code):
        t = self.t
        if kind == "browser":
            t.write(t.white("  Opened your browser.", True) + t.muted(" Sign in there, the same as on the website."))
            t.note(f"  No browser? Visit {link}")
            t.note("  Signing in on another device? Ctrl+C, then: cynaptics login --no-browser")
        else:
            t.write(t.white("  Open this link on any device and sign in:", True))
            t.write("  " + t.cyan(link))
            t.write(t.muted("  Press Authorize if the page shows ") + t.cyan(code, True))
        t.write()
        self.spinner = ui.Spinner(t, "Waiting for you to sign in...").__enter__()

    def _stop_spinner(self):
        if self.spinner:
            self.spinner.__exit__(None, None, None)
            self.spinner = None

    def _finish(self, secret):
        self._stop_spinner()
        return super()._finish(secret)

    def _uploaded(self, sent, total):
        t = self.t
        t.live("  " + t.white("Uploading ") + t.bar(sent / max(1, total)) + t.muted(f"  {100 * sent // max(1, total):3d}%  {size(sent)} / {size(total)}"))
        if sent >= total:
            t.end_live()
            t.ok(f"Uploaded {size(total)}")

    def _downloaded(self, done, total):
        t = self.t
        t.live("  " + t.white("Downloading ") + t.bar(done / max(1, total)) + t.muted(f"  {100 * done // max(1, total):3d}%  {size(done)} / {size(total)}"))
        if done >= total:
            t.end_live()

    def _accepted(self, sid):
        self.t.ok(f"Accepted as submission #{sid}")
        self.t.write()

    def _stage(self, result):
        self._result = result

    def _wait(self, seconds, result):
        t, end, i = self.t, time.monotonic() + seconds, 0
        frames = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏" if t.unicode else "|/-\\"
        extra = f"   {result['ahead']} ahead, about {max(1, result['eta_s'] // 60)} min" if "ahead" in result and result["ahead"] else ""
        if not t.tty:
            return super()._wait(seconds, result)
        while time.monotonic() < end:
            t.live(t.pipeline(result["status"], frames[i % len(frames)]) + t.muted(extra))
            i += 1
            time.sleep(0.1)

    def status(self, sid=None, watch=False):
        try:
            return super().status(sid, watch)
        finally:
            self.t.end_live()


# ---------------------------------------------------------------- commands
def ask(t, label, current=None):
    prompt = "  " + t.white(label) + (t.muted(f" [{current}]") if current else "") + t.cyan(" > ")
    try:
        value = input(prompt).strip()
    except EOFError:
        value = ""
    return value or current or ""


def complete_profile(client, user, t):
    if user.get("display_name") or not sys.stdin.isatty():
        return user
    t.write()
    t.write(t.white("  Finish your profile", True) + t.muted("  shown on the leaderboard and used for shortlists"))
    while True:
        try:
            return client.profile(full_name=ask(t, "Full name", user.get("full_name")),
                                  display_name=ask(t, "Leaderboard name", user.get("display_name")),
                                  roll_number=ask(t, "Roll number", user.get("roll_number")))
        except Error as e:
            t.write("  " + t.red(t.sym("✗ ", "Error: ")) + str(e))


COMMANDS = [
    ("login", "Sign in with your institute account in the browser, like the website"),
    ("logout", "Sign out on this computer"),
    ("whoami", "Your rank, best score, quota and mentor"),
    ("profile", "Show or edit your name, leaderboard name and roll number"),
    ("info", "Competition dates, rules and limits"),
    ("init", "Download the starter kit into a new folder"),
    ("download", "Download the training dataset"),
    ("validate", "Check a submission folder or ZIP before sending it"),
    ("submit", "Upload a submission and follow it until it is scored"),
    ("status", "Show where a submission is (latest by default)"),
    ("history", "List your submissions"),
    ("report", "Show the score report for a submission"),
    ("logs", "Show the stage and error for a submission"),
    ("leaderboard", "Show the leaderboard"),
    ("announcements", "Read announcements from the organisers"),
    ("notifications", "Read your private notifications"),
    ("results", "See published shortlists"),
    ("sessions", "List or revoke your signed-in devices"),
]


def parser():
    p = argparse.ArgumentParser(prog="cynaptics", description="The Cynaptics induction portal from your terminal.",
                                epilog="Run cynaptics on its own for your dashboard and the commands to use. Start with: cynaptics login")
    p.add_argument("--version", action="version", version=f"cynaptics {_version()}")
    p.add_argument("--url", help="API server origin (normally built in)")
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    sub = p.add_subparsers(dest="command", metavar="<command>")
    cmd = {name: sub.add_parser(name, help=text, description=text) for name, text in COMMANDS}
    sub.add_parser("me", help=argparse.SUPPRESS)
    for name in ("validate", "submit"):
        cmd[name].add_argument("path", nargs="?", default="./submission", help="submission folder or ZIP (default ./submission)")
    cmd["validate"].add_argument("--offline", action="store_true", help="skip fetching the live limits")
    cmd["submit"].add_argument("--no-watch", dest="watch", action="store_false", help="return once the upload is queued")
    cmd["status"].add_argument("sid", type=int, nargs="?", help="submission number (default: latest)")
    cmd["status"].add_argument("--watch", action="store_true", help="keep following until it finishes")
    for name in ("report", "logs"):
        cmd[name].add_argument("sid", type=int, help="submission number")
    cmd["leaderboard"].add_argument("--top", type=int, default=20, help="rows to show (default 20)")
    cmd["download"].add_argument("path", nargs="?", default="./dataset", help="destination folder (default ./dataset)")
    cmd["download"].add_argument("--update", action="store_true", help="switch to a newer release")
    cmd["init"].add_argument("path", nargs="?", default="./cynaptics-starter", help="new folder (default ./cynaptics-starter)")
    for name in ("announcements", "notifications"):
        cmd[name].add_argument("--read", action="store_true", help="mark everything shown as read")
    cmd["sessions"].add_argument("--revoke", metavar="ID", help="sign out that session")
    cmd["profile"].add_argument("--full-name")
    cmd["profile"].add_argument("--display-name", help="name on the leaderboard")
    cmd["profile"].add_argument("--roll-number")
    cmd["login"].add_argument("--no-browser", action="store_true",
                              help="print a link and code to approve on any device (SSH, servers)")
    return p


def welcome(user, t):
    name = (user.get("display_name") or user.get("email", "")).split("@")[0]
    return t.white(f"Welcome, {name}.", True) + t.muted("  Your induction dashboard is ready.")


def run(args, client, t):
    c = args.command
    if c == "login":
        if t.fancy:
            t.clear()
            t.banner()
            t.write()
        try:
            user = client.login(browser=not args.no_browser)
        finally:
            if isinstance(client, Styled):
                client._stop_spinner()
        user = complete_profile(client, user, t)
        if not t.fancy:
            return user, f"Logged in as {user['email']}" + ("" if user.get("display_name") else ". Run cynaptics profile to finish your profile.")
        t.ok(f"Signed in as {user['email']}")
        t.write()
        t.write(welcome(user, t))
        t.write()
        return user, t.panel("Next steps", t.rows([("Starter kit", "cynaptics init"), ("Submit", "cynaptics submit ./cynaptics-starter/submission"),
                                                   ("Dashboard", "cynaptics"), ("Every command", "cynaptics --help")]))
    if c == "logout":
        return client.logout(), (t.green(t.sym("✓ ", "")) + "Logged out on this computer.") if t.fancy else "Logged out on this computer."
    if c in ("whoami", "me"):
        v = client.me()
        comp = None if args.json else client.competition()
        return v, show_me(v, t, comp)
    if c == "profile":
        edits = dict(full_name=args.full_name, display_name=args.display_name, roll_number=args.roll_number)
        if any(v is not None for v in edits.values()):
            u = client.profile(**edits)
        else:
            u = client.profile()
            if not args.json and sys.stdin.isatty() and not u.get("display_name"):
                u = complete_profile(client, u, t)
        return u, show_profile(u, t)
    if c == "info":
        v = client.competition()
        return v, show_info(v, t)
    if c == "init":
        with ui.Spinner(t, "Downloading the starter kit..."):
            dest = client.init(args.path)
        sub = shown(dest / "submission")
        text = t.panel("Starter kit ready", t.rows([("Folder", shown(dest)), ("Edit", sub),
                                                    ("Check", f'cynaptics validate "{sub}"'), ("Submit", f'cynaptics submit "{sub}"')]))
        return {"path": str(dest)}, text
    if c == "download":
        dest = client.download(args.path, update=args.update)
        return {"path": str(dest)}, (t.green(t.sym("✓ ", "")) + f"Training data in {dest}") if t.fancy else f"Training data in {dest}"
    if c == "validate":
        with ui.Spinner(t, "Checking your submission..."):
            v = client.validate(args.path, offline=args.offline)
        if not t.fancy:
            return v, "\n".join([f"Valid submission ({size(v['size_bytes'])})", *("Warning: " + w for w in v["warnings"])])
        lines = t.rows([("Size", size(v["size_bytes"]), f"limit {v['max_zip_mb']} MB" if v.get("max_zip_mb") else "")])
        lines += ["  " + t.warn("! " + w) for w in v["warnings"]]
        return v, t.panel("Ready to submit", lines, ui.GREEN)
    if c == "submit":
        receipt = client.submit(args.path, watch=False)
        if not args.watch:
            return receipt, f"Queued as #{receipt['id']}. Follow it with: cynaptics status {receipt['id']} --watch"
        v = client.status(receipt["id"], watch=True)
        return v, show_status(v, t)
    if c == "status":
        v = client.status(args.sid, watch=args.watch)
        return v, show_status(v, t)
    if c == "history":
        v = client.history()
        return v, show_history(v, t)
    if c == "report":
        v = client.report(args.sid)
        return v, show_report(v, t)
    if c == "logs":
        v = client.logs(args.sid)
        return v, show_logs(v, t)
    if c == "leaderboard":
        v = client.leaderboard(args.top)
        comp = None if args.json else client.competition()
        me = None
        if t.fancy:
            try:
                me = client.profile().get("display_name")
            except Error:
                pass
        return v, show_board(v, t, me, comp)
    if c in ("announcements", "notifications"):
        v = getattr(client, c)()
        if args.read:
            for item in v:
                if not item.get("read_at"):
                    client.mark_read(c, item["id"])
        return v, show_messages(v, c, t)
    if c == "results":
        v = client.results()
        return v, show_results(v, t)
    if c == "sessions":
        if args.revoke:
            return client.revoke(args.revoke), f"Revoked session {args.revoke}."
        v = client.sessions()
        return v, show_sessions(v, t)
    raise Error(f"Unknown command {c}")


# ---------------------------------------------------------------- home screen
def default_submission():
    for candidate in ("submission", "cynaptics-starter/submission"):
        if Path(candidate).is_dir():
            return candidate
    return "./submission"


def home(client, t):
    """`cynaptics` on its own: banner, dashboard and every action with its command, like OpenGPU after SSH."""
    dashboard = None
    try:
        if client._load():
            dashboard = (client.me(), client.competition())
    except Error as e:
        if e.status != 401:
            raise
    t.clear()
    t.banner()
    t.write()
    if dashboard:
        me, comp = dashboard
        t.write(welcome(dict(display_name=me["name"], email=me["email"]), t))
        t.write()
        q = me["quota"]
        closed = board_closed(comp)
        for line in t.rows([
            ("rank", "leaderboard disabled", closed) if closed else
            ("rank", f"#{me['rank']}" if me["rank"] else "not ranked yet", f"best {pct(me['best_public_score'])}" if me["rank"] else ""),
            ("quota", f"{q['remaining']} of {q['limit']} left", f"rolling {q['hours']} h"),
            ("mentor", me["mentor"]["name"] if me.get("mentor") else "not assigned yet",
             (me["mentor"].get("phone") or me["mentor"].get("email") or "") if me.get("mentor") else ""),
            ("deadline", when(comp["end"]) if comp.get("end") else "open",
             f"{ui.ago(comp['end'] - time.time())} left" if comp.get("end") and comp["end"] > time.time() else ""),
        ], label_width=10):
            t.write(line)
        if not me.get("profile_complete"):
            t.write()
            t.write(t.warn("  Finish your profile before submitting:") + " " + t.cyan("cynaptics profile", True))
        path = default_submission()
        actions = [("Get the starter kit", "cynaptics init"),
                   ("Check your solution", f"cynaptics validate {path}"),
                   ("Submit and watch it run", f"cynaptics submit {path}"),
                   ("Latest submission", "cynaptics status"),
                   ("Your submissions", "cynaptics history"),
                   ("Score report", "cynaptics report <id>"),
                   ("Leaderboard", "cynaptics leaderboard"),
                   ("Announcements", "cynaptics announcements"),
                   ("Results", "cynaptics results"),
                   ("Training data", "cynaptics download"),
                   ("Your profile", "cynaptics profile"),
                   ("Competition rules", "cynaptics info"),
                   ("Log out", "cynaptics logout")]
    else:
        t.write(t.white("Welcome to the Cynaptics induction.", True) + t.muted("  Sign in to start."))
        # Only what works before signing in.
        actions = [("Sign in", "cynaptics login"),
                   ("Get the starter kit", "cynaptics init")]
    t.write()
    t.write(t.white("What would you like to do?", True))
    t.write()
    width = max(len(label) for label, _ in actions)
    for label, command in actions:
        t.write("  " + t.white(label.ljust(width)) + "   " + t.cyan(command, True))
    t.write()
    t.write("  " + t.muted("Every command and option:") + "  " + t.cyan("cynaptics --help"))
    t.write()
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        # Names can use any script; never crash when output goes to a file on Windows.
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    args = parser().parse_args(argv)
    t = ui.Term(sys.stdout, plain=args.json)
    err = ui.Term(sys.stderr, plain=args.json)
    try:
        if t.tty and not args.json:
            client = Styled(args.url, t)
        else:
            client = Client(args.url, progress=lambda message: print(message, file=sys.stderr))
        with client:
            if not args.command:
                if t.tty:
                    return home(client, t)
                parser().print_help()
                return 0
            if t.fancy and args.command != "login":
                t.brand(args.command)
            value, text = run(args, client, t)
        print(json.dumps(value, indent=2, default=str) if args.json else text)
        return 0
    except (Error, OSError, ValueError, BadZipFile) as e:
        if isinstance(client := locals().get("client"), Styled):
            client._stop_spinner()
            t.end_live()
        print(err.red(err.sym("✗ ", "Error: ")) + str(e) if err.color else f"Error: {e}", file=sys.stderr)
        if isinstance(e, Error) and e.status == 401 and "login" not in str(e):
            print(err.muted("Run: cynaptics login"), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        if isinstance(client := locals().get("client"), Styled):
            client._stop_spinner()
            t.end_live()
        print("\nStopped. Anything already submitted stays in the queue.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
