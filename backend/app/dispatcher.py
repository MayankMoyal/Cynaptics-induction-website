"""A single dispatcher with one independent consumer per configured device."""
import asyncio
import hashlib
import json
import logging
import os
import shutil
import threading
import time
import uuid
from pathlib import Path

from sqlalchemy import text

from .main import cfg, db, submissions
from .executor import StudentFailure, Cancelled, executor
from .ranking import match,rebuild,settings
from shared.fingerprint import canonical

log = logging.getLogger("dispatcher")
base = Path(cfg.database_path).resolve().parent.parent


async def claim(device):
    async with db.begin() as c:
        await c.execute(text("BEGIN IMMEDIATE"))
        if (await settings(c)).get("pause_queue")=="1":
            return None
        token = device+"-"+uuid.uuid4().hex
        job=(await c.execute(text("""UPDATE jobs SET status='RUNNING',locked_by=:token,lease_until=unixepoch()+90,
            attempts=attempts+1 WHERE id=(SELECT id FROM jobs WHERE status='QUEUED' AND run_after<=unixepoch()
            ORDER BY priority DESC,id LIMIT 1) RETURNING *"""),dict(token=token))).mappings().first()
        if not job:
            return None
        await c.execute(text("""UPDATE submissions SET status='FINGERPRINTING',started_at=unixepoch(),
            attempts=attempts+1 WHERE id=:sid"""),dict(sid=job.submission_id))
        key=await c.scalar(text("SELECT id FROM uploads WHERE submission_id=:sid"),dict(sid=job.submission_id))
        return dict(job,upload=key)


async def heartbeat(job,stop):
    while not stop.is_set():
        await asyncio.sleep(4)
        async with db.begin() as c:
            result=await c.execute(text("""UPDATE jobs SET lease_until=unixepoch()+90
                WHERE id=:id AND locked_by=:locked_by AND status='RUNNING'"""),job)
            if not result.rowcount:
                stop.set()


async def fingerprints(job,root,tensor):
    import sys
    proc=await asyncio.create_subprocess_exec(sys.executable,"-B","-m","app.grams",str(root/"files"),
        stdout=asyncio.subprocess.PIPE)
    try:
        output,_=await asyncio.wait_for(proc.communicate(),35)
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if proc.returncode:
        raise StudentFailure("INVALID_CODE")
    grams=set(json.loads(output))-set(submissions.baseline["kgrams"])
    sid=job["submission_id"]
    async with db.begin() as c:
        await c.execute(text("BEGIN IMMEDIATE"))
        if tensor:
            await c.execute(text("UPDATE submissions SET tensor_uuid=:tensor WHERE id=:id"),dict(tensor=tensor,id=sid))
            if not await c.scalar(text("SELECT 1 FROM submissions WHERE baseline AND tensor_uuid=:t"),dict(t=tensor)):
                for other in await c.scalars(text("""SELECT id FROM submissions WHERE tensor_uuid=:t AND user_id!=
                    (SELECT user_id FROM submissions WHERE id=:id)"""),dict(t=tensor,id=sid)):
                    await match(c,sid,other,"HIGH",{"tensor_uuid":tensor},cfg.hold_flagged_from_leaderboard)
                await rebuild(c)
        if grams:
            await c.execute(text("INSERT OR IGNORE INTO code_kgrams VALUES(:sid,:gram)"),[dict(sid=sid,gram=g) for g in grams])
            matches=await c.execute(text("""SELECT b.submission_id,count(*) common,
                (SELECT count(*) FROM code_kgrams WHERE submission_id=b.submission_id) total
                FROM code_kgrams a JOIN code_kgrams b USING(kgram_hash) JOIN submissions s ON b.submission_id=s.id
                WHERE a.submission_id=:sid AND s.user_id!=(SELECT user_id FROM submissions WHERE id=:sid)
                GROUP BY b.submission_id"""),dict(sid=sid))
            for other,common,total in matches:
                sim=common/(total+len(grams)-common)
                if sim>=cfg.sim_low:
                    await match(c,sid,other,"MEDIUM" if sim>=cfg.sim_high else "LOW",{"code":sim},False)


async def finish(job,status,runtime,code=None):
    async with db.begin() as c:
        await c.execute(text("BEGIN IMMEDIATE"))
        retry=status=="FAILED_PLATFORM_ERROR" and job["attempts"]<=3
        state="QUEUED" if retry else "EVALUATING" if status=="EVALUATING" else "DONE"
        args=dict(job,state=state,stage="QUEUED" if retry else status,runtime=json.dumps(runtime),
                  code=code,refund=status=="FAILED_PLATFORM_ERROR" or (status=="FAILED_USER_ERROR" and cfg.refund_on_user_error),
                  delay=min(300,5*2**job["attempts"]))
        changed=await c.execute(text("""UPDATE jobs SET status=:state,runtime=:runtime,locked_by=NULL,
            lease_until=NULL,run_after=unixepoch()+:delay WHERE id=:id AND locked_by=:locked_by AND status='RUNNING'"""),args)
        if changed.rowcount:
            await c.execute(text("""UPDATE submissions SET status=:stage,error_code=:code,refunded=max(refunded,:refund),
                finished_at=CASE WHEN :state='DONE' THEN unixepoch() END WHERE id=:submission_id"""),args)


def prepare(root,engine):
    for name in ("environment","smoke","output"):
        target=root/name
        if target.exists():
            engine.clean_owned(target)
            shutil.rmtree(target)
        target.mkdir(mode=0o777)
        target.chmod(0o777)


async def process(engine,job,device):
    root=base/"scratch"/job["upload"]
    stop=threading.Event()
    pulse=asyncio.create_task(heartbeat(job,stop))
    runtime={}
    try:
        await asyncio.to_thread(prepare,root,engine)
        for stage in ("FINGERPRINTING","INSTALLING","SMOKE_TEST","RUNNING"):
            async with db.begin() as c:
                changed=await c.execute(text("""UPDATE submissions SET status=:stage WHERE id=:submission_id
                    AND EXISTS(SELECT 1 FROM jobs WHERE id=:id AND locked_by=:locked_by AND status='RUNNING')"""),
                    dict(job,stage=stage))
                if not changed.rowcount:
                    raise Cancelled()
            if stage=="INSTALLING":
                requirements=canonical("requirements.txt",(root/"files"/"requirements.txt").read_text("utf-8-sig"),{})
                key=hashlib.sha256(cfg.eval_image.encode()+requirements).hexdigest()
                cache=base/"venvs"/key
                if (cache/"venv").exists():
                    await asyncio.to_thread(shutil.copytree,cache,root/"environment",dirs_exist_ok=True,symlinks=True)
                    continue
            result=await asyncio.to_thread(engine.run,job["id"],device,stage,root,stop)
            if stage=="FINGERPRINTING":
                await fingerprints(job,root,result)
            elif stage=="INSTALLING":
                temp=cache.with_name(uuid.uuid4().hex)
                await asyncio.to_thread(shutil.copytree,root/"environment",temp,symlinks=True)
                try:
                    temp.rename(cache)
                except OSError:
                    if not cache.exists():
                        raise
                    await asyncio.to_thread(shutil.rmtree,temp)
            else:
                runtime[stage]=result
        await finish(job,"EVALUATING",runtime)
    except Cancelled:
        pass
    except StudentFailure as exc:
        await finish(job,"FAILED_USER_ERROR",runtime,str(exc))
    except Exception:
        log.exception("Platform failure in job %s",job["id"])
        await finish(job,"FAILED_PLATFORM_ERROR",runtime,"PLATFORM_ERROR")
    finally:
        stop.set()
        pulse.cancel()


async def consume(engine,device):
    if device!="cpu":
        import pynvml as nv
        nv.nvmlInit()
        handle=nv.nvmlDeviceGetHandleByIndex(int(device))
    while True:
        if device!="cpu" and nv.nvmlDeviceGetMemoryInfo(handle).free//1048576<cfg.min_free_gpu_mem_mb:
            await asyncio.sleep(5)
            continue
        job=await claim(device)
        if job:
            await process(engine,job,device)
        else:
            await asyncio.sleep(2)


async def cleanup(engine):
    while True:
        async with db.connect() as c:
            pending=(await c.execute(text("""SELECT j.id,u.id upload FROM jobs j JOIN uploads u
                ON j.submission_id=u.submission_id WHERE j.status IN ('DONE','CANCELLED')
                AND j.worker_state IS NULL AND (j.lease_until IS NULL OR j.lease_until<unixepoch())"""))).all()
        for job in pending:
            root=base/"scratch"/uuid.UUID(job.upload).hex
            for name in ("environment","output","smoke"):
                folder=root/name
                if folder.exists():
                    await asyncio.to_thread(engine.clean_owned,folder)
                    await asyncio.to_thread(shutil.rmtree,folder)
            async with db.begin() as c:
                await c.execute(text("UPDATE jobs SET worker_state='CLEAN' WHERE id=:id AND status IN ('DONE','CANCELLED')"),dict(id=job.id))
        await asyncio.sleep(3)


async def maintenance(engine):
    from .integrity import rescan
    while True:
        async with db.connect() as c:
            active=set(map(str,await c.scalars(text("SELECT id FROM jobs WHERE status='RUNNING' AND lease_until>unixepoch()"))))
            expired=(await c.execute(text("SELECT * FROM jobs WHERE status='RUNNING' AND lease_until<=unixepoch()"))).mappings().all()
        await asyncio.to_thread(engine.reap,active)
        for job in expired:
            await finish(dict(job),"FAILED_PLATFORM_ERROR",{},"LEASE_EXPIRED")
        await rescan(db,cfg,submissions.baseline)
        await asyncio.sleep(300)


async def health():
    import psutil
    while True:
        stats={"cpu_percent":psutil.cpu_percent(),"ram_percent":psutil.virtual_memory().percent,
               "free_gb":round(shutil.disk_usage(base).free/1024**3,1),"dispatcher":int(time.time())}
        if cfg.gpu_devices!="cpu":
            import pynvml as nv
            nv.nvmlInit()
            for device in cfg.gpu_devices.split(","):
                handle=nv.nvmlDeviceGetHandleByIndex(int(device))
                stats["gpu_"+device]=nv.nvmlDeviceGetUtilizationRates(handle).gpu
                stats["free_mb_"+device]=nv.nvmlDeviceGetMemoryInfo(handle).free//1048576
        async with db.begin() as c:
            await c.execute(text("INSERT OR REPLACE INTO meta VALUES(:key,:value)"),[dict(key=k,value=str(v)) for k,v in stats.items()])
        if not cfg.development:
            Path("/tmp/worker-ready").touch()
        await asyncio.sleep(10)


async def run():
    import fcntl
    with (base/"data"/"dispatcher.lock").open("w") as guard:
        fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        from shared.validation import validate
        from shared.fingerprint import fingerprint
        root = Path("baseline")
        submissions.baseline.update(fingerprint(root,validate(root)[0],grams=True))
        engine=executor()
        devices=set(cfg.gpu_devices.split(","))
        await asyncio.to_thread(engine.reap,set())
        async with db.begin() as c:
            await c.execute(text("UPDATE jobs SET lease_until=unixepoch()-1 WHERE status='RUNNING'"))
        await asyncio.gather(maintenance(engine),cleanup(engine),health(),*(consume(engine,d) for d in devices))


if __name__=="__main__":
    asyncio.run(run())
