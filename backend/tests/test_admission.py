import asyncio
import sqlite3
from importlib import import_module

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import URL
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.mark.asyncio
async def test_parallel_admission(tmp_path,monkeypatch):
    monkeypatch.setenv("FIREBASE_PROJECT_ID","demo-cynaptics")
    monkeypatch.setenv("SUPER_ADMIN_EMAIL","owner@iiti.ac.in")
    api = import_module("app.main")
    s = api.submissions
    path = tmp_path/"queue.db"
    monkeypatch.setattr(api.cfg,"database_path",str(path))
    monkeypatch.setattr(api.cfg,"development",True)
    monkeypatch.setattr(s,"scratch",tmp_path/"scratch")
    engine = create_async_engine(URL.create("sqlite+aiosqlite",database=str(path)))
    monkeypatch.setattr(s,"db",engine)
    command.upgrade(Config("alembic.ini"),"head")
    await s.initialize()
    with sqlite3.connect(path) as c:
        for u in ("a","b","c","d"):
            c.execute("INSERT INTO users(uid,email) VALUES (?,?)",(u,u+"@iiti.ac.in"))
            c.executemany("INSERT INTO uploads(id,user_id,size_bytes) VALUES (?,?,1)",[(u+str(i),u) for i in range(100)])

    async def send(u,n,tag):
        data = dict(s.baseline,zip_sha256="demo")
        if tag:
            data.update(submission_uuid=tag,weights_uuid=tag,code_uuid=tag)
        try:
            return await s.admit(u+str(n),u,1,data)
        except HTTPException as exc:
            return exc.detail

    await asyncio.gather(send("a",0,None),send("b",0,None))
    with sqlite3.connect(path) as c:
        assert c.execute("SELECT count(*) FROM integrity_cases").fetchone()[0]==0
    assert "identical" in await send("a",1,None)
    await asyncio.gather(send("c",0,"match"),send("d",0,"match"))
    with sqlite3.connect(path) as c:
        assert c.execute("SELECT count(*) FROM integrity_cases").fetchone()[0]==1
        assert c.execute("SELECT sum(held) FROM submissions").fetchone()[0]==2
    from app.integrity import rescan
    with sqlite3.connect(path) as c:
        c.execute("INSERT INTO settings VALUES ('scan','all')")
    await rescan(engine,api.cfg,s.baseline)
    with sqlite3.connect(path) as c:
        assert c.execute("SELECT count(*) FROM integrity_cases").fetchone()[0]==1
        assert c.execute("SELECT count(*) FROM integrity_case_members WHERE similarity_json IS NOT NULL").fetchone()[0]==2
        c.execute("UPDATE integrity_cases SET status='DISMISSED'")
        c.execute("UPDATE submissions SET held=0")
        c.execute("INSERT INTO settings VALUES ('scan','all')")
    await rescan(engine,api.cfg,s.baseline)
    with sqlite3.connect(path) as c:
        assert c.execute("SELECT status FROM integrity_cases").fetchall()==[("DISMISSED",)]
        assert c.execute("SELECT sum(held) FROM submissions").fetchone()[0]==0
    for batch in range(3):
        with sqlite3.connect(path) as c:
            c.execute("UPDATE submissions SET status='COMPLETED' WHERE user_id='a'")
        results = await asyncio.gather(*(send("a",n,str(n)) for n in range(2+20*batch,22+20*batch)))
        assert sum(isinstance(r,int) for r in results)==int(batch<2)
    with sqlite3.connect(path) as c:
        assert c.execute("SELECT count(*) FROM submissions WHERE user_id='a'").fetchone()[0]==3
    await engine.dispose()


@pytest.mark.asyncio
async def test_deadline_burst(tmp_path,monkeypatch):
    """Already validated uploads. No HTTP, GPU, or real file transfers."""
    monkeypatch.setenv("FIREBASE_PROJECT_ID","demo-cynaptics")
    monkeypatch.setenv("SUPER_ADMIN_EMAIL","owner@iiti.ac.in")
    api=import_module("app.main")
    s=api.submissions
    path=tmp_path/"burst.db"
    monkeypatch.setattr(api.cfg,"database_path",str(path))
    monkeypatch.setattr(api.cfg,"competition_start",1)
    monkeypatch.setattr(api.cfg,"competition_end",4102444800)
    monkeypatch.setattr(api.cfg,"max_queue",300)
    monkeypatch.setattr(s,"scratch",tmp_path/"scratch")
    engine=create_async_engine(URL.create("sqlite+aiosqlite",database=str(path)))
    monkeypatch.setattr(s,"db",engine)
    command.upgrade(Config("alembic.ini"),"head")
    await s.initialize()
    students=[str(i) for i in range(301)]
    with sqlite3.connect(path) as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executemany("INSERT INTO users(uid,email) VALUES (?,?)",[(u,u+"@iiti.ac.in") for u in students])
        c.executemany("INSERT INTO uploads(id,user_id,size_bytes) VALUES (?,?,1)",[(u,u) for u in students])
    async def submit(u):
        fp=dict(s.baseline,zip_sha256=u,submission_uuid=u,code_uuid=u,weights_uuid=u)
        return await s.admit(u,u,1,fp)
    try:
        ids=await asyncio.gather(*(submit(u) for u in students[:300]))
        assert len(set(ids))==300
        with pytest.raises(HTTPException) as full:
            await submit("300")
        assert full.value.status_code==503
        monkeypatch.setattr(api.cfg,"competition_end",1)
        with pytest.raises(HTTPException) as closed:
            await submit("300")
        assert closed.value.status_code==403
        with sqlite3.connect(path) as c:
            assert c.execute("SELECT count(*) FROM jobs WHERE status='QUEUED'").fetchone()[0]==300
    finally:
        await engine.dispose()
