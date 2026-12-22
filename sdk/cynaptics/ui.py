"""Terminal look for the Cynaptics CLI, in the style of the club's OpenGPU tools.

Plain ANSI, no dependencies. Colour and box drawing switch off automatically for pipes,
files, --json, NO_COLOR and consoles that cannot show them, leaving clean ASCII.
"""
import os
import shutil
import sys
import threading
import time

CYAN = (37, 181, 255)
WHITE = (235, 245, 250)
MUTED = (139, 162, 175)
WARNING = (255, 193, 92)
RED = (255, 118, 110)
GREEN = (112, 224, 160)

CYNAPTICS = (
    " ██████╗██╗   ██╗███╗   ██╗ █████╗ ██████╗ ████████╗██╗ ██████╗███████╗",
    "██╔════╝╚██╗ ██╔╝████╗  ██║██╔══██╗██╔══██╗╚══██╔══╝██║██╔════╝██╔════╝",
    "██║      ╚████╔╝ ██╔██╗ ██║███████║██████╔╝   ██║   ██║██║     ███████╗",
    "██║       ╚██╔╝  ██║╚██╗██║██╔══██║██╔═══╝    ██║   ██║██║     ╚════██║",
    "╚██████╗   ██║   ██║ ╚████║██║  ██║██║        ██║   ██║╚██████╗███████║",
    " ╚═════╝   ╚═╝   ╚═╝  ╚═══╝╚═╝  ╚═╝╚═╝        ╚═╝   ╚═╝ ╚═════╝╚══════╝",
)
INDUCTION = (
    "██╗███╗   ██╗██████╗ ██╗   ██╗ ██████╗████████╗██╗ ██████╗ ███╗   ██╗",
    "██║████╗  ██║██╔══██╗██║   ██║██╔════╝╚══██╔══╝██║██╔═══██╗████╗  ██║",
    "██║██╔██╗ ██║██║  ██║██║   ██║██║        ██║   ██║██║   ██║██╔██╗ ██║",
    "██║██║╚██╗██║██║  ██║██║   ██║██║        ██║   ██║██║   ██║██║╚██╗██║",
    "██║██║ ╚████║██████╔╝╚██████╔╝╚██████╗   ██║   ██║╚██████╔╝██║ ╚████║",
    "╚═╝╚═╝  ╚═══╝╚═════╝  ╚═════╝  ╚═════╝   ╚═╝   ╚═╝ ╚═════╝ ╚═╝  ╚═══╝",
)
STAGES = ["QUEUED", "FINGERPRINTING", "INSTALLING", "SMOKE_TEST", "RUNNING", "EVALUATING"]
# The same words as frontend/console/lib/labels.ts, so a status reads alike on the website and here.
STATUS = {"QUEUED": "Queued", "FINGERPRINTING": "Checking", "INSTALLING": "Installing", "SMOKE_TEST": "Test run",
          "RUNNING": "Running on GPU", "EVALUATING": "Scoring", "COMPLETED": "Completed", "COMPLETED_HELD": "Under review",
          "FAILED_USER_ERROR": "Failed (code)", "FAILED_PLATFORM_ERROR": "Failed (platform)",
          "CANCELLED": "Cancelled", "INVALIDATED": "Invalidated"}
PIPELINE = [("Queued", {"QUEUED"}), ("Checking", {"FINGERPRINTING"}), ("Installing", {"INSTALLING", "SMOKE_TEST"}),
            ("Running on GPU", {"RUNNING"}), ("Scoring", {"EVALUATING"})]


def _enable_windows_vt(stream):
    """Windows 10+ consoles understand ANSI once virtual-terminal processing is on."""
    try:
        import ctypes
        import msvcrt

        kernel = ctypes.windll.kernel32
        handle = msvcrt.get_osfhandle(stream.fileno())
        mode = ctypes.c_uint32()
        if kernel.GetConsoleMode(handle, ctypes.byref(mode)):
            return bool(kernel.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        pass
    return False


def visible(text):
    """Printed width, ignoring colour codes."""
    import re

    return len(re.sub(r"\033\[[0-9;]*m", "", str(text)))


class Term:
    def __init__(self, stream=None, plain=False):
        self.stream = stream or sys.stdout
        tty = bool(getattr(self.stream, "isatty", lambda: False)())
        self.tty = tty and not plain
        self.color = self.tty and not os.environ.get("NO_COLOR", "").strip() and os.environ.get("TERM") != "dumb"
        if self.color and os.name == "nt":
            self.color = _enable_windows_vt(self.stream) or bool(os.environ.get("WT_SESSION"))
        try:
            "█╗╭─│✓✗●○━⠋▸".encode(getattr(self.stream, "encoding", None) or "ascii")
            self.unicode = self.tty
        except (UnicodeEncodeError, LookupError):
            self.unicode = False
        self.fancy = self.color and self.unicode

    @property
    def width(self):
        return shutil.get_terminal_size((100, 24)).columns

    def paint(self, text, rgb, bold=False):
        if not self.color:
            return str(text)
        return f"\033[{'1;' if bold else ''}38;2;{rgb[0]};{rgb[1]};{rgb[2]}m{text}\033[0m"

    def cyan(self, t, bold=False):
        return self.paint(t, CYAN, bold)

    def white(self, t, bold=False):
        return self.paint(t, WHITE, bold)

    def muted(self, t):
        return self.paint(t, MUTED)

    def warn(self, t):
        return self.paint(t, WARNING)

    def red(self, t):
        return self.paint(t, RED, True)

    def green(self, t):
        return self.paint(t, GREEN, True)

    def write(self, text="", end="\n"):
        self.stream.write(text + end)
        self.stream.flush()

    # ---- symbols with ASCII fallbacks
    def sym(self, fancy, plain):
        return fancy if self.unicode else plain

    def ok(self, text):
        self.write(self.green(self.sym("✓", "OK")) + " " + self.white(text))

    def note(self, text):
        self.write(self.muted(text))

    # ---- big screens
    def clear(self):
        if self.tty:
            self.stream.write("\033[2J\033[H")

    def banner(self):
        if not self.fancy or self.width < 72:
            self.write(self.cyan("CYNAPTICS", True) + "  " + self.white("INDUCTION", True))
            return
        for line in CYNAPTICS:
            self.write(self.cyan(line))
        self.write()
        for line in INDUCTION:
            self.write(self.white(line))

    def brand(self, command):
        """One line above each command's output."""
        if self.fancy:
            self.write(self.cyan("◆ CYNAPTICS", True) + self.muted("  ▸ " + command))
            self.write()

    # ---- layout
    def rows(self, items, label_width=None):
        """items: (label, value, detail) with detail optional. Muted label, white value, cyan detail."""
        clean = []
        for item in items:
            label, value, detail = item[0], item[1], item[2] if len(item) > 2 else ""
            if value not in (None, ""):
                clean.append((label, str(value), detail))
        items = clean
        width = label_width or max((len(k) for k, _, _ in items), default=0)
        out = []
        for k, v, d in items:
            line = "  " + self.muted(k.ljust(width)) + "  " + self.white(v)
            if d:
                line += "  " + self.cyan(self.sym("· ", "- ") + str(d))
            out.append(line)
        return out

    def panel(self, title, lines, tone=None):
        """Rounded box like OpenGPU's panels; a titled block when box drawing is off."""
        if not self.fancy:
            return "\n".join(([title] if title else []) + [ln[2:] if ln.startswith("  ") else ln for ln in lines])
        width = max([visible(ln) for ln in lines] + [visible(title) + 4, 44]) + 2
        if width > self.width - 2:
            # Too wide for this terminal: a border would break, so print the block without one.
            return "\n".join([self.white(title, True), *lines])
        edge = lambda t: self.paint(t, tone or CYAN)
        top = edge("╭─ ") + self.white(title, True) + edge(" " + "─" * max(0, width - visible(title) - 3) + "╮")
        body = [edge("│") + ln + " " * max(0, width - visible(ln)) + edge("│") for ln in lines]
        return "\n".join([top, *body, edge("╰" + "─" * width + "╯")])

    def table(self, rows, columns):
        """columns: (header, value_fn, colour_fn or None)."""
        cells = [[str(f(r)) for _, f, _ in columns] for r in rows]
        widths = [max([len(h)] + [len(c[i]) for c in cells]) for i, (h, _, _) in enumerate(columns)]
        rule = self.sym("─", "-")
        out = ["  " + "  ".join(self.muted(h.ljust(w)) for (h, _, _), w in zip(columns, widths)),
               "  " + self.muted("  ".join(rule * w for w in widths))]
        for r, row in zip(rows, cells):
            parts = []
            for (_, _, tint), text, w in zip(columns, row, widths):
                padded = text.ljust(w)
                parts.append(tint(r, padded) if tint and self.color else self.white(padded))
            out.append(("  " + "  ".join(parts)).rstrip())
        return "\n".join(out)

    def status(self, status, text=None):
        text = text or STATUS.get(status) or status.replace("_", " ").capitalize()
        s = status.upper()
        if s.startswith("COMPLETED"):
            return self.green(text) if s == "COMPLETED" else self.warn(text)
        if s.startswith("FAILED") or s in ("CANCELLED", "INVALIDATED"):
            return self.paint(text, RED)
        return self.warn(text)

    def bar(self, fraction, width=24):
        fraction = max(0.0, min(1.0, fraction))
        full = round(fraction * width)
        if self.unicode:
            return self.cyan("━" * full) + self.muted("━" * (width - full))
        return "[" + "#" * full + "-" * (width - full) + "]"

    def pipeline(self, stage, spin=""):
        """Queued - Checking - Installing - Running - Scoring, lit up to the current stage."""
        current = next((i for i, (_, keys) in enumerate(PIPELINE) if stage in keys), len(PIPELINE))
        parts = []
        for i, (name, _) in enumerate(PIPELINE):
            if i < current:
                parts.append(self.green(self.sym("✓", "*")) + " " + self.muted(name))
            elif i == current:
                parts.append(self.cyan((spin or self.sym("●", ">")) + " " + name, True))
            else:
                parts.append(self.muted(self.sym("○", "o") + " " + name))
        return "  " + self.muted(self.sym(" ─ ", " - ")).join(parts)

    def live(self, text):
        """Redraw one status line in place on a terminal."""
        if self.tty:
            self.stream.write("\r\033[2K" + text)
            self.stream.flush()

    def end_live(self):
        if self.tty:
            self.stream.write("\r\033[2K")
            self.stream.flush()


class Spinner:
    """Animated 'working' line while something blocks (login, validation)."""

    def __init__(self, term, text):
        self.term, self.text, self._stop = term, text, threading.Event()
        self.frames = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏" if term.unicode else "|/-\\"
        self.thread = None

    def __enter__(self):
        # Silent off a terminal: pipes and --json must stay clean.
        if self.term.tty:
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()
        return self

    def _run(self):
        i = 0
        while not self._stop.wait(0.1):
            self.term.live(self.term.cyan(self.frames[i % len(self.frames)]) + " " + self.term.muted(self.text))
            i += 1

    def __exit__(self, *exc):
        self._stop.set()
        if self.thread:
            self.thread.join()
            self.term.end_live()


def until(seconds):
    """Time left, like the website: hours on the last day, days before that."""
    hours = max(1, round(seconds / 3600))
    n, unit = (hours, "hour") if hours < 24 else (round(hours / 24), "day")
    return f"{n} {unit}{'' if n == 1 else 's'}"


def ago(seconds):
    seconds = max(0, int(seconds))
    for unit, size in (("d", 86400), ("h", 3600), ("min", 60)):
        if seconds >= size:
            return f"{seconds // size} {unit}"
    return f"{seconds} s"


def now():
    return time.time()
