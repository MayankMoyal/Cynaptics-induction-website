"""Competition state and communications."""
from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    for statement in [
        "ALTER TABLE users ADD COLUMN hidden INTEGER DEFAULT 0",
        "ALTER TABLE jobs ADD COLUMN worker_state TEXT",
        "ALTER TABLE jobs ADD COLUMN runtime TEXT",
        "CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT)",
        "INSERT INTO meta VALUES ('leaderboard_version','0'),('announcements_version','0')",
        """CREATE TABLE evaluations(submission_id INTEGER PRIMARY KEY REFERENCES submissions(id),
        public_score REAL,private_score REAL,public_f1 REAL,private_f1 REAL,public_report TEXT,
        private_report TEXT,timings TEXT,peak_gpu_mem_mb REAL,report_path TEXT,predictions_path TEXT)""",
        """CREATE TABLE leaderboard(user_id TEXT PRIMARY KEY,best_submission_id INTEGER,public_score REAL,
        private_score REAL,tiebreak REAL,hidden INTEGER DEFAULT 0,updated_at INTEGER DEFAULT(unixepoch()))""",
        """CREATE TABLE announcements(id INTEGER PRIMARY KEY,title TEXT,body_md TEXT,level TEXT,audience TEXT,
        audience_user_ids TEXT,pinned INTEGER,status TEXT,publish_at INTEGER,expire_at INTEGER,
        created_by TEXT,updated_at INTEGER DEFAULT(unixepoch()))""",
        "CREATE TABLE announcement_reads(announcement_id INTEGER,user_id TEXT,read_at INTEGER DEFAULT(unixepoch()),PRIMARY KEY(announcement_id,user_id))",
        """CREATE TABLE notifications(id INTEGER PRIMARY KEY,user_id TEXT,kind TEXT,title TEXT,body TEXT,
        read_at INTEGER,created_at INTEGER DEFAULT(unixepoch()))""",
        """CREATE TABLE shortlists(id INTEGER PRIMARY KEY,name TEXT,status TEXT,rule_json TEXT,message_md TEXT,
        version INTEGER,published_at INTEGER,created_by TEXT)""",
        """CREATE TABLE shortlist_entries(shortlist_id INTEGER,user_id TEXT,rank INTEGER,score REAL,note TEXT,
        added_manually INTEGER DEFAULT 0,PRIMARY KEY(shortlist_id,user_id))""",
        "CREATE TABLE quota_adjustments(user_id TEXT,delta INTEGER,reason TEXT,actor TEXT,created_at INTEGER DEFAULT(unixepoch()))",
        "CREATE TABLE user_notes(user_id TEXT,author TEXT,note TEXT,created_at INTEGER DEFAULT(unixepoch()))",
        "CREATE TABLE integrity_actions(case_id INTEGER,actor TEXT,action TEXT,target_user TEXT,reason TEXT,created_at INTEGER DEFAULT(unixepoch()))",
        "CREATE TABLE buckets(key TEXT PRIMARY KEY,tokens REAL,updated REAL)",
        "CREATE INDEX notification_recipient ON notifications(user_id,created_at)",
        "CREATE INDEX membership_by_submission ON integrity_case_members(submission_id)",
        "CREATE INDEX job_queue ON jobs(status,priority,run_after)",
    ]:
        op.execute(statement)


def downgrade():
    raise RuntimeError("Restore a snapshot to preserve competition history")
