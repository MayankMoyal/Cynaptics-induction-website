"""Only this service mounts the answer key. Persist reports before committing scores."""
import asyncio
import json
import os
from pathlib import Path
import stat
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from sqlalchemy import text

from ..main import cfg,db
from ..ranking import match,rebuild
from .metrics import agreement,metrics,vectors

base = Path(cfg.database_path).resolve().parent.parent


def score(job,others):
    sid = job["submission_id"]
    truth = Path(os.getenv("GROUND_TRUTH","/srv/data/ground_truth.csv"))
    path = base/"scratch"/job["upload"]/"output"/"predictions.csv"
    with tempfile.TemporaryDirectory() as td:
        copy = Path(td)/"predictions.csv"
        try:
            if path.is_symlink():
                raise ValueError()
            fd = os.open(path,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0)|getattr(os,"O_BINARY",0))
            with os.fdopen(fd,"rb") as f:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size>64*1024**2 or info.st_nlink!=1:
                    raise ValueError()
                copy.write_bytes(f.read())
        except (OSError,ValueError):
            return None
        from .metrics import read_labels
        import csv
        read_labels(truth,"label",cfg.classes)
        try:
            y,p,split = vectors(truth,copy,cfg.classes,cfg.split_seed,cfg.enable_private_leaderboard)
        except (ValueError,csv.Error,UnicodeError):
            return None
    public = metrics(y[split],p[split],cfg.classes)
    private = metrics(y[~split],p[~split],cfg.classes) if (~split).any() else public
    hits = []
    for other in others:
        vector = np.load(base/"predictions"/f"{other}.npy",allow_pickle=False)
        same,wrong = agreement(y,p,vector)
        if same>=cfg.pred_agree and wrong>=cfg.wrong_agree:
            hits.append((other,dict(prediction_agreement=same,wrong_agreement=wrong)))
    report = base/"reports"/str(sid)/"report.json"
    report.parent.mkdir(exist_ok=True,parents=True)
    vector = base/"predictions"/f"{sid}.npy"
    vector.parent.mkdir(exist_ok=True,parents=True)
    with vector.with_suffix(".tmp").open("wb") as f:
        np.save(f,p,allow_pickle=False)
    vector.with_suffix(".tmp").replace(vector)
    report.with_suffix(".tmp").write_text(json.dumps(dict(public=public,private=private)))
    report.with_suffix(".tmp").replace(report)
    return dict(id=sid,pub=public[cfg.primary_metric],priv=private[cfg.primary_metric],
        f1=public["macro_f1"],pf1=private["macro_f1"],a=json.dumps(public),b=json.dumps(private),
        timings=job["runtime"],peak=json.loads(job["runtime"])["RUNNING"]["peak_gpu_mem_mb"],
        report=str(report),vector=str(vector)),hits


async def step(pool):
    async with db.connect() as conn:
        job = (await conn.execute(text("""SELECT j.*,u.id upload,s.user_id,s.baseline FROM jobs j
            JOIN uploads u ON u.submission_id=j.submission_id JOIN submissions s ON s.id=j.submission_id
            WHERE j.status='EVALUATING' ORDER BY j.id LIMIT 1"""))).mappings().first()
        if not job:
            return False
        others = [] if job.baseline else list(await conn.scalars(text("""SELECT s.id FROM evaluations e
            JOIN submissions s ON s.id=e.submission_id WHERE s.user_id!=:uid AND NOT s.baseline"""),dict(uid=job.user_id)))
    result = await asyncio.get_running_loop().run_in_executor(pool,score,dict(job),others)
    async with db.begin() as conn:
        await conn.execute(text("BEGIN IMMEDIATE"))
        params = dict(job=job.id,id=job.submission_id)
        if not await conn.scalar(text("SELECT 1 FROM jobs WHERE id=:job AND status='EVALUATING'"),params):
            return True
        if result is None:
            await conn.execute(text("""UPDATE submissions SET status='FAILED_USER_ERROR',error_code='INVALID_PREDICTIONS',
                refunded=:refund,finished_at=unixepoch() WHERE id=:id"""),dict(params,refund=cfg.refund_on_user_error))
        else:
            values,hits = result
            for other,signals in hits:
                await match(conn,other,job.submission_id,"MEDIUM",signals,cfg.hold_flagged_from_leaderboard)
            await conn.execute(text("""INSERT OR REPLACE INTO evaluations VALUES
                (:id,:pub,:priv,:f1,:pf1,:a,:b,:timings,:peak,:report,:vector)"""),values)
            await conn.execute(text("""UPDATE submissions SET finished_at=unixepoch(),error_code=NULL,
                status=CASE WHEN held THEN 'COMPLETED_HELD' ELSE 'COMPLETED' END WHERE id=:id"""),params)
            await rebuild(conn)
        await conn.execute(text("UPDATE jobs SET status='DONE' WHERE id=:job"),params)
    return True


async def run():
    from .rescore import refresh
    from multiprocessing import get_context
    with ProcessPoolExecutor(max_workers=1,mp_context=get_context("spawn")) as pool:
        last=0
        while True:
            if time.monotonic()-last>10 or not last:
                if not await refresh(db,cfg,base):
                    if not cfg.development:
                        Path("/tmp/worker-ready").unlink(missing_ok=True)
                    await asyncio.sleep(5)
                    continue
                if not cfg.development:
                    Path("/tmp/worker-ready").touch()
                last=time.monotonic()
            async with db.connect() as c:
                current=await c.scalar(text("SELECT id FROM jobs WHERE status='EVALUATING' ORDER BY id LIMIT 1"))
            if current is None:
                await asyncio.sleep(1)
                continue
            try:
                worked=await step(pool)
            except Exception:
                import logging
                logging.exception("Evaluation failed")
                async with db.begin() as c:
                    job=(await c.execute(text("SELECT * FROM jobs WHERE status='EVALUATING' AND id=:id"),dict(id=current))).mappings().first()
                    if job:
                        await c.execute(text("UPDATE submissions SET refunded=1,error_code='EVALUATOR_ERROR' WHERE id=:submission_id"),dict(job))
                        if job.attempts>=4:
                            await c.execute(text("UPDATE jobs SET status='DONE' WHERE id=:id"),dict(job))
                            await c.execute(text("UPDATE submissions SET status='FAILED_PLATFORM_ERROR',finished_at=unixepoch() WHERE id=:submission_id"),dict(job))
                        else:
                            await c.execute(text("UPDATE jobs SET attempts=attempts+1 WHERE id=:id"),dict(job))
                await asyncio.sleep(10)
                continue
            if not worked:
                await asyncio.sleep(1)


if __name__=="__main__":
    asyncio.run(run())
