"""API-owned evidence and online SQLite backups."""
import asyncio
import logging
import os
from pathlib import Path
import shutil
import sqlite3
import time
from uuid import UUID

from sqlalchemy import text

from .ranking import settings


def backup(path: Path, directory: Path, now: int):
    directory.mkdir(exist_ok=True,mode=0o700)
    target = directory/f"snapshot-{now}.db"
    with sqlite3.connect(path) as source,sqlite3.connect(target.with_suffix(".partial")) as output:
        source.backup(output,pages=256)
        if output.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
            raise RuntimeError("SQLite integrity check failed")
    source.close()
    output.close()
    target.with_suffix(".partial").replace(target)
    for file in directory.glob("snapshot-*.db"):
        if now-file.stat().st_mtime>14*86400:
            file.unlink()


def dispose(root,quarantine,record,cases):
    folder=root/UUID(record.id).hex
    if not folder.is_dir():
        return
    for case in cases:
        target=quarantine/str(int(case))
        target.mkdir(mode=0o700,parents=True,exist_ok=True)
        archive=folder/"submission.zip"
        if archive.exists():
            temp=target/f"{record.submission_id}.partial"
            shutil.copyfile(archive,temp)
            temp.chmod(0o600)
            temp.replace(temp.with_suffix(".zip"))
    shutil.rmtree(folder)


async def cycle(db,cfg,scratch):
    now=int(time.time())
    path=Path(cfg.database_path).resolve()
    base=path.parent.parent
    quarantine=base/"quarantine"
    async with db.connect() as c:
        state=await settings(c)
        end=int(state.get("end",cfg.competition_end or 0))
        last=int(await c.scalar(text("SELECT value FROM meta WHERE key='last_backup'")) or 0)
        pending=(await c.execute(text("""SELECT u.id,u.submission_id FROM uploads u LEFT JOIN jobs j
            ON u.submission_id=j.submission_id WHERE (u.submission_id IS NULL AND u.created_at<unixepoch()-7200)
            OR (j.status IN ('DONE','CANCELLED') AND j.worker_state='CLEAN')"""))).all()
    for record in pending:
        async with db.connect() as c:
            cases=list(await c.scalars(text("""SELECT i.id FROM integrity_case_members m JOIN integrity_cases i
                ON i.id=m.case_id WHERE m.submission_id=:sid AND i.severity IN ('HIGH','MEDIUM')"""),dict(sid=record.submission_id)))
        await asyncio.to_thread(dispose,scratch,quarantine,record,cases)
        async with db.begin() as c:
            if record.submission_id:
                await c.execute(text("UPDATE jobs SET worker_state='DISPOSED' WHERE submission_id=:id"),dict(id=record.submission_id))
            else:
                await c.execute(text("DELETE FROM uploads WHERE id=:id AND submission_id IS NULL"),dict(id=record.id))
    if end and now>end+cfg.evidence_retention_days*86400 and quarantine.exists():
        for folder in quarantine.iterdir():
            if folder.name.isdecimal() and folder.is_dir() and not folder.is_symlink():
                await asyncio.to_thread(shutil.rmtree,folder)
    if state.get("backup")=="1" or now-last>=(21600 if 0<end-now<=604800 else 86400):
        await asyncio.to_thread(backup,path,base/"backups",now)
        async with db.begin() as c:
            await c.execute(text("INSERT OR REPLACE INTO meta VALUES('last_backup',:now)"),dict(now=now))
            await c.execute(text("DELETE FROM settings WHERE key='backup'"))


async def maintain(db,cfg,scratch):
    import fcntl
    with (scratch/".maintenance.lock").open("w") as guard:
        while True:
            try:
                fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
                await cycle(db,cfg,scratch)
            except BlockingIOError:
                pass
            except Exception:
                logging.exception("Maintenance failed")
            await asyncio.sleep(5)
