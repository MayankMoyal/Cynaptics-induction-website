"""Competition identities and immutable administrator history."""
from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.execute("""CREATE TABLE users (
        uid TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL COLLATE NOCASE,
        display_name TEXT UNIQUE COLLATE NOCASE, full_name TEXT,
        roll_number TEXT UNIQUE COLLATE NOCASE, branch TEXT, year INTEGER,
        status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','banned','disqualified')),
        ban_reason TEXT, extra_submissions INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP, last_seen_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("""CREATE TABLE admins (email TEXT PRIMARY KEY COLLATE NOCASE,
        added_by TEXT NOT NULL, added_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    op.execute("""CREATE TABLE audit_log (id INTEGER PRIMARY KEY, actor_email TEXT NOT NULL,
        action TEXT NOT NULL, target_type TEXT NOT NULL, target_id TEXT NOT NULL,
        reason TEXT NOT NULL, before_json TEXT, after_json TEXT, ip TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    for event in ("UPDATE", "DELETE"):
        op.execute(f"""CREATE TRIGGER immutable_{event} BEFORE {event} ON audit_log
            BEGIN SELECT RAISE(ABORT,'append only'); END""")


def downgrade():
    raise RuntimeError("Restore a snapshot to preserve audit history")
