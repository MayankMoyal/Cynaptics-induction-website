"""Resumable uploads and transactional queue."""
from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    statements = [
        """CREATE TABLE uploads(id TEXT PRIMARY KEY,user_id TEXT REFERENCES users(uid),
        size_bytes INTEGER NOT NULL,created_at INTEGER DEFAULT(unixepoch()),submission_id INTEGER UNIQUE)""",
        """CREATE TABLE submissions(id INTEGER PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(uid),
        zip_sha256 TEXT NOT NULL,submission_uuid TEXT NOT NULL,code_uuid TEXT NOT NULL,weights_uuid TEXT NOT NULL,
        tensor_uuid TEXT,size_bytes INTEGER,status TEXT DEFAULT 'QUEUED',counted INTEGER DEFAULT 1,
        refunded INTEGER DEFAULT 0,held INTEGER DEFAULT 0,invalidated INTEGER DEFAULT 0,attempts INTEGER DEFAULT 0,
        baseline INTEGER DEFAULT 0,error_code TEXT,error_message TEXT,created_at INTEGER DEFAULT(unixepoch()),
        started_at INTEGER,finished_at INTEGER, UNIQUE(user_id,submission_uuid))""",
        "CREATE INDEX by_user_time ON submissions(user_id,created_at)",
        """CREATE UNIQUE INDEX inflight ON submissions(user_id) WHERE status IN
        ('QUEUED','FINGERPRINTING','INSTALLING','SMOKE_TEST','RUNNING','EVALUATING')""",
        """CREATE TABLE jobs(id INTEGER PRIMARY KEY,submission_id INTEGER REFERENCES submissions(id),
        kind TEXT DEFAULT 'evaluate',status TEXT DEFAULT 'QUEUED',priority INTEGER DEFAULT 0,locked_by TEXT,
        lease_until INTEGER,attempts INTEGER DEFAULT 0,run_after INTEGER DEFAULT(unixepoch()),UNIQUE(submission_id,kind))""",
        """CREATE TABLE integrity_cases(id INTEGER PRIMARY KEY,severity TEXT,status TEXT DEFAULT 'OPEN',
        reason_codes TEXT,created_at INTEGER DEFAULT(unixepoch()),assigned_to TEXT,resolution TEXT,
        resolved_by TEXT,resolved_at INTEGER,first_id INTEGER REFERENCES submissions(id),
        second_id INTEGER REFERENCES submissions(id),UNIQUE(first_id,second_id))""",
        """CREATE TABLE integrity_case_members(case_id INTEGER REFERENCES integrity_cases(id),
        user_id TEXT REFERENCES users(uid),submission_id INTEGER REFERENCES submissions(id),
        is_earliest INTEGER,similarity_json TEXT,PRIMARY KEY(case_id,submission_id))""",
        "CREATE TABLE code_kgrams(submission_id INTEGER REFERENCES submissions(id),kgram_hash TEXT,PRIMARY KEY(submission_id,kgram_hash))",
        "CREATE INDEX by_gram ON code_kgrams(kgram_hash)",
    ]
    for col in ("submission_uuid","code_uuid","weights_uuid","tensor_uuid"):
        statements.append(f"CREATE INDEX by_{col} ON submissions({col})")
    for statement in statements:
        op.execute(statement)


def downgrade():
    raise RuntimeError("Restore a snapshot to preserve submissions")
