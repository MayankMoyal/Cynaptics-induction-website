from .client import Client as Client
from .client import Error as Error

_default = None


def configure(url, **options):
    global _default
    _default = Client(url, **options)
    return _default


def __getattr__(name):
    global _default
    if name in {
        "login",
        "logout",
        "download",
        "validate",
        "submit",
        "status",
        "history",
        "leaderboard",
        "me",
        "profile",
        "competition",
        "quota",
        "report",
        "logs",
        "announcements",
        "notifications",
        "results",
        "mark_read",
        "sessions",
        "revoke",
        "init",
    }:
        if _default is None:
            _default = Client()
        return getattr(_default, name)
    raise AttributeError(name)
