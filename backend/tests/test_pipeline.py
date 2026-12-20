import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from alembic.config import Config
from alembic import command
import pytest
from sqlalchemy import URL,text
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.mark.asyncio
async def test_pipeline(tmp_path,monkeypatch):
    monkeypatch.setenv("FIREBASE_PROJECT_ID","demo-cynaptics")
    monkeypatch.setenv("SUPER_ADMIN_EMAIL","owner@iiti.ac.in")
    from app import main,dispatcher,maintenance
    from app.evaluator import worker
    path=tmp_path/"data"/"app.db"
    path.parent.mkdir()
    db=create_async_engine(URL.create("sqlite+aiosqlite",database=str(path)))
    monkeypatch.setattr(main.cfg,"database_path",str(path))
    monkeypatch.setattr(main.cfg,"development",True)
    for module in (dispatcher,worker,main.submissions):
        monkeypatch.setattr(module,"db",db)
    for module in (dispatcher,worker):
        monkeypatch.setattr(module,"base",tmp_path)
    monkeypatch.setattr(main.submissions,"scratch",tmp_path/"scratch")
    command.upgrade(Config("alembic.ini"),"head")
    await main.submissions.initialize()
    truth=tmp_path/"labels.csv"
    monkeypatch.setenv("GROUND_TRUTH",str(truth))
    truth.write_text("image_id,label\\n1,red\\n2,blue\\n".replace("\\n","\n"))
    key="a"*32
    root=tmp_path/"scratch"/key
    (root/"files").mkdir(parents=True)
    (root/"files"/"requirements.txt").write_text("")
    (root/"submission.zip").write_bytes(b"demo")
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO users(uid,email,display_name) VALUES ('a','a@iiti.ac.in','Demo')")
        conn.execute("INSERT INTO uploads(id,user_id,size_bytes) VALUES (?,'a',4)",(key,))
    sid=await main.submissions.admit(key,"a",4,dict(main.submissions.baseline,zip_sha256="demo"))
    job=await dispatcher.claim("cpu")
    assert job["submission_id"]==sid
    assert await dispatcher.claim("cpu") is None
    class Fake:
        def run(self,jid,device,stage,directory,stop):
            if stage=="INSTALLING":
                (directory/"environment"/"venv").mkdir()
            if stage=="RUNNING":
                (directory/"output"/"predictions.csv").write_text("image_id,predicted_label\n1,red\n2,blue\n")
            return dict(peak_gpu_mem_mb=0)
    async def fake_grams(*args):
        pass
    monkeypatch.setattr(dispatcher,"fingerprints",fake_grams)
    await dispatcher.process(Fake(),job,"cpu")
    with ThreadPoolExecutor(1) as pool:
        assert await worker.step(pool)
        assert not await worker.step(pool)
    async with db.connect() as conn:
        assert await conn.scalar(text("SELECT public_score FROM leaderboard"))==1
        assert await conn.scalar(text("SELECT status FROM submissions"))=="COMPLETED"
    maintenance.backup(path,tmp_path/"backups",123)
    with sqlite3.connect(tmp_path/"backups"/"snapshot-123.db") as restore:
        assert restore.execute("SELECT count(*) FROM leaderboard").fetchone()[0]==1
    from app.evaluator.rescore import refresh,digest
    assert await refresh(db,main.cfg,tmp_path)
    truth.write_text("image_id,label\n1,blue\n3,red\n")
    for checksum,error in [("0"*64,"checksum differs"),(digest(truth),"ID set")]:
        async with db.begin() as conn:
            await conn.execute(text("INSERT INTO settings VALUES ('rescore',:sha)"),dict(sha=checksum))
        assert not await refresh(db,main.cfg,tmp_path)
        async with db.connect() as conn:
            assert error in await conn.scalar(text("SELECT value FROM meta WHERE key='rescore_error'"))
            assert await conn.scalar(text("SELECT public_score FROM leaderboard"))==1
    truth.write_text("image_id,label\n1,blue\n2,red\n")
    assert not await refresh(db,main.cfg,tmp_path)
    async with db.begin() as conn:
        await conn.execute(text("INSERT INTO settings VALUES ('rescore',:sha)"),dict(sha=digest(truth)))
    assert await refresh(db,main.cfg,tmp_path)
    async with db.connect() as conn:
        assert await conn.scalar(text("SELECT public_score FROM leaderboard"))==0
    from app.ranking import match,rebuild
    async with db.begin() as conn:
        await conn.execute(text("INSERT INTO users(uid,email) VALUES('b','b@iiti.ac.in')"))
        await conn.execute(text("""INSERT INTO submissions(user_id,zip_sha256,submission_uuid,code_uuid,weights_uuid)
            VALUES('b','x','x','x','x')"""))
        await match(conn,1,2,"HIGH",{"code_uuid":"x"},True)
        await rebuild(conn)
        assert await conn.scalar(text("SELECT count(*) FROM leaderboard"))==0
        await conn.execute(text("UPDATE jobs SET worker_state='CLEAN'"))
    await maintenance.cycle(db,main.cfg,tmp_path/"scratch")
    assert (tmp_path/"quarantine"/"1"/"1.zip").read_bytes()==b"demo"
    assert not root.exists()
    abandoned="b"*32
    (tmp_path/"scratch"/abandoned).mkdir()
    async with db.begin() as conn:
        await conn.execute(text("INSERT INTO uploads(id,user_id,size_bytes,created_at) VALUES (:id,'b',10,1)"),dict(id=abandoned))
        await conn.execute(text("INSERT INTO settings VALUES ('end','1')"))
    await maintenance.cycle(db,main.cfg,tmp_path/"scratch")
    assert not (tmp_path/"scratch"/abandoned).exists()
    assert not (tmp_path/"quarantine"/"1").exists()
    async with db.connect() as conn:
        assert not await conn.scalar(text("SELECT count(*) FROM uploads WHERE id=:id"),dict(id=abandoned))
    await db.dispose()
