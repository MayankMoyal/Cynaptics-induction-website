"""Upload staging, validation and serialized competition admission."""
import asyncio
import json
import os
import shutil
import sys
import time
from pathlib import Path
from uuid import UUID, uuid4

from anyio import open_file, to_thread
from anyio.lowlevel import RunVar
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import text

from shared.validation import validate
from shared.fingerprint import fingerprint
from .main import db, identity, cfg
from .ranking import rebuild, settings, submission_limits

router = APIRouter()
scratch = Path(os.getenv("SCRATCH_DIR",Path(cfg.database_path).resolve().parent/"scratch"))
chunk_size = 8*1024**2
baseline = {}
active = "('QUEUED','FINGERPRINTING','INSTALLING','SMOKE_TEST','RUNNING','EVALUATING')"


async def initialize():
    def prepare():
        scratch.mkdir(exist_ok=True,mode=0o700)
        root = Path("baseline")
        if not root.exists():
            root = Path(__file__).resolve().parents[2]/"starter_kit"/"submission"
        return fingerprint(root,validate(root)[0],grams=True)
    baseline.update(await to_thread.run_sync(prepare))


class Profile(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    display_name: str = Field(min_length=2,max_length=40,pattern=r"^\S(?:.*\S)?$")
    full_name: str = Field(min_length=2,max_length=100)
    roll_number: str = Field(pattern=r"^[A-Za-z0-9-]{3,32}$")


@router.patch("/me")
async def profile(body: Profile,user=Depends(identity)):
    from sqlalchemy.exc import IntegrityError
    async with db.begin() as conn:
        try:
            await conn.execute(text("""UPDATE users SET display_name=:display_name,full_name=:full_name,
                roll_number=:roll_number WHERE uid=:uid"""),
                dict(body.model_dump(),uid=user["uid"]))
        except IntegrityError as exc:
            if "users.display_name" in str(exc.orig):
                raise HTTPException(409,"That display name is taken. Choose a different display name.")
            if "users.roll_number" in str(exc.orig):
                raise HTTPException(409,"That roll number is already registered. Check the number or contact the organisers.")
            raise
        from .mentors import lookup
        mentor = await lookup(conn,user["email"],body.roll_number)
    return {**user,**body.model_dump(),"mentor":mentor}


async def remaining(conn,uid,limits):
    return await conn.scalar(text("""SELECT :limit_count+extra_submissions-(SELECT count(*) FROM submissions
        WHERE user_id=:uid AND counted AND NOT refunded AND created_at>unixepoch()-:seconds)
        FROM users WHERE uid=:uid"""),dict(uid=uid,limit_count=limits["quota"],
                                           seconds=limits["submission_window_hours"]*3600))


@router.get("/quota")
async def quota(user=Depends(identity)):
    async with db.connect() as conn:
        limits = submission_limits(await settings(conn),cfg)
        return {"remaining":max(0,await remaining(conn,user["uid"],limits)),"hours":limits["submission_window_hours"],
                "limit":limits["quota"]+user.get("extra_submissions",0)}


async def check_window(conn):
    state = await settings(conn)
    now = time.time()
    start = int(state.get("start",cfg.competition_start or 0))
    end = int(state.get("end",cfg.competition_end or 0))
    if cfg.pause_submissions or state.get("pause")=="1" or state.get("maintenance")=="1" or now<start or (
        end and now>=end) or (not cfg.development and not (start and end)):
        raise HTTPException(403,"Submissions closed")
    return submission_limits(state,cfg)


def check_size(size, limits):
    if size > limits["max_zip_mb"]*1024**2:
        raise HTTPException(422,f'ZIP exceeds the current {limits["max_zip_mb"]} MB limit.')


class Upload(BaseModel):
    size_bytes: int = Field(gt=0)


@router.post("/uploads/init")
async def start(body: Upload,user=Depends(identity)):
    async with db.connect() as conn:
        limits = await check_window(conn)
        check_size(body.size_bytes,limits)
        # Refuse before the upload rather than after it. Admission repeats both checks atomically.
        if await conn.scalar(text(f"SELECT 1 FROM submissions WHERE user_id=:uid AND status IN {active}"),{"uid":user["uid"]}):
            raise HTTPException(409,"Submission in progress")
        if await remaining(conn,user["uid"],limits)<=0:
            raise HTTPException(429,"Submission limit reached")
    if not user["display_name"] or user["status"]!="active":
        raise HTTPException(403,"Active completed profile required")
    if (await to_thread.run_sync(shutil.disk_usage,scratch)).free < cfg.min_free_disk_gb*1024**3+2*body.size_bytes:
        raise HTTPException(503,"Storage busy",headers={"Retry-After":"120"})
    key = uuid4().hex
    async with db.begin() as conn:
        await conn.execute(text("INSERT INTO uploads(id,user_id,size_bytes) VALUES (:id,:uid,:size)"),
                           dict(id=key,uid=user["uid"],size=body.size_bytes))
    await to_thread.run_sync((scratch/key).mkdir,0o770)
    return {"id":key,"chunk_size":chunk_size}


async def lookup(key,user):
    async with db.connect() as conn:
        row = (await conn.execute(text("""SELECT * FROM uploads WHERE id=:id AND user_id=:uid
            AND (submission_id IS NOT NULL OR created_at>unixepoch()-7200)"""),
            dict(id=key,uid=user["uid"]))).mappings().first()
    if not row:
        raise HTTPException(404,"Upload unavailable")
    return row


@router.put("/uploads/{key}/chunks/{n}")
async def chunk(key: UUID,n: int,request: Request,user=Depends(identity)):
    row = await lookup(key.hex,user)
    expected = min(chunk_size,row.size_bytes-n*chunk_size)
    if n<0 or expected<=0 or row.submission_id:
        raise HTTPException(409,"Invalid chunk")
    root = scratch/key.hex
    temp = root/uuid4().hex
    try:
        async with await open_file(temp,"xb") as stream:
            async for block in request.stream():
                expected -= len(block)
                if expected<0:
                    raise HTTPException(413,"Chunk too large")
                await stream.write(block)
        if expected:
            raise HTTPException(400,"Incomplete chunk")
        await to_thread.run_sync(os.replace,temp,root/str(n))
    finally:
        await to_thread.run_sync(temp.unlink,True)
    return {"chunk":n}


# SQLite admits one writer at a time. Queue local waiters before they take
# connections, keeping the pool available for student and admin reads.
_admission_lock = RunVar("admission_lock")


async def admit(key,uid,size,fp):
    lock = _admission_lock.get(None)
    if lock is None:
        lock = asyncio.Lock()
        _admission_lock.set(lock)
    async with lock:
        return await _admit_locked(key,uid,size,fp)


async def _admit_locked(key,uid,size,fp):
    async with db.begin() as conn:
        await conn.execute(text("BEGIN IMMEDIATE"))
        limits = await check_window(conn)
        existing = await conn.scalar(text("SELECT submission_id FROM uploads WHERE id=:id"),{"id":key})
        if existing:
            return existing
        check_size(size,limits)
        if await conn.scalar(text("SELECT status FROM users WHERE uid=:uid"),{"uid":uid})!="active":
            raise HTTPException(403,"Account not active")
        dup = await conn.scalar(text("SELECT id FROM submissions WHERE user_id=:uid AND submission_uuid=:submission_uuid"),
                                dict(fp,uid=uid))
        if dup:
            raise HTTPException(409,f"This is identical to your submission #{dup} (UUID {fp['submission_uuid']}).")
        if await conn.scalar(text(f"SELECT 1 FROM submissions WHERE user_id=:uid AND status IN {active}"),{"uid":uid}):
            raise HTTPException(409,"Submission in progress")
        if await remaining(conn,uid,limits)<=0:
            raise HTTPException(429,"Submission limit reached")
        if await conn.scalar(text("SELECT count(*) FROM jobs WHERE status='QUEUED'"))>=cfg.max_queue:
            raise HTTPException(503,"Queue full. Please try again shortly.",headers={"Retry-After":"60"})
        sid = await conn.scalar(text("""INSERT INTO submissions(user_id,zip_sha256,submission_uuid,code_uuid,
            weights_uuid,size_bytes,baseline) VALUES (:uid,:zip_sha256,:submission_uuid,:code_uuid,:weights_uuid,
            :size,:baseline) RETURNING id"""),dict(fp,uid=uid,size=size,baseline=int(fp["submission_uuid"]==baseline["submission_uuid"])))
        matches = {}
        for col in ("submission_uuid","code_uuid","weights_uuid"):
            if fp[col]==baseline[col]:
                continue
            for other in await conn.scalars(text(f"SELECT id FROM submissions WHERE {col}=:value AND user_id!=:uid"),
                                            dict(value=fp[col],uid=uid)):
                matches.setdefault(other,[]).append(col)
        for other,reasons in matches.items():
            pair = dict(a=other,b=sid,reasons=json.dumps(reasons))
            case = await conn.scalar(text("""INSERT INTO integrity_cases(first_id,second_id,severity,reason_codes)
                VALUES(:a,:b,'HIGH',:reasons) RETURNING id"""),pair)
            await conn.execute(text("""INSERT INTO integrity_case_members(case_id,user_id,submission_id,is_earliest)
                SELECT :case,user_id,id,id=:a FROM submissions WHERE id IN (:a,:b)"""),dict(pair,case=case))
            if cfg.hold_flagged_from_leaderboard:
                await conn.execute(text("""UPDATE submissions SET held=1,status=CASE WHEN status='COMPLETED'
                    THEN 'COMPLETED_HELD' ELSE status END WHERE id IN (:a,:b)"""),pair)
        if matches:
            await rebuild(conn)
        await conn.execute(text("INSERT INTO jobs(submission_id) VALUES (:sid)"),dict(sid=sid))
        await conn.execute(text("UPDATE uploads SET submission_id=:sid WHERE id=:key"),dict(sid=sid,key=key))
        return sid


def assemble(root,size):
    with (root/"submission.zip").open("wb") as out:
        for i in range((size+chunk_size-1)//chunk_size):
            try:
                with (root/str(i)).open("rb") as f:
                    shutil.copyfileobj(f,out)
            except FileNotFoundError:
                raise HTTPException(409,f"Missing chunk {i}")


_validators = RunVar("validators")


@router.post("/uploads/{key}/complete",status_code=202)
async def complete(key: UUID,user=Depends(identity)):
    # Bound simultaneous validation subprocesses per API worker during bursts.
    slots = _validators.get(None)
    if slots is None:
        slots = asyncio.Semaphore(max(1,int(os.getenv("VALIDATION_SLOTS","2"))))
        _validators.set(slots)
    async with slots:
        return await validate_upload(key,user)


async def validate_upload(key,user):
    row = await lookup(key.hex,user)
    if row.submission_id:
        return {"id":row.submission_id}
    root = scratch/key.hex
    lock = root/"validating"
    try:
        await to_thread.run_sync(lock.mkdir)
    except FileExistsError:
        raise HTTPException(409,"Already validating")
    try:
        row = await lookup(key.hex,user)
        if row.submission_id:
            return {"id":row.submission_id}
        async with db.connect() as conn:
            limits = await check_window(conn)
        check_size(row.size_bytes,limits)
        await to_thread.run_sync(assemble,root,row.size_bytes)
        await to_thread.run_sync(shutil.rmtree,root/"files",True)
        proc = await asyncio.create_subprocess_exec(sys.executable,"-B","-m","app.inspect_zip",
            str(root/"submission.zip"),str(root/"files"),stdout=asyncio.subprocess.PIPE,
            env={**{k:v for k,v in os.environ.items() if not k.startswith(("R2_","GOOGLE_APPLICATION_"))},
                 "MAX_ZIP_MB":str(limits["max_zip_mb"]),"MAX_UNZIPPED_MB":str(cfg.max_unzipped_mb)})
        try:
            out,_ = await asyncio.wait_for(proc.communicate(),30)
        except TimeoutError:
            raise HTTPException(422,"Validation timed out")
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        if not out:
            raise HTTPException(422,"Validation limit exceeded")
        fp = json.loads(out)
        if proc.returncode:
            raise HTTPException(422,fp["error"])
        sid = await admit(key.hex,user["uid"],row.size_bytes,fp)
        return {"id":sid,"submission_uuid":fp["submission_uuid"],"warnings":fp["warnings"]}
    finally:
        await to_thread.run_sync(lock.rmdir)


@router.get("/submissions")
async def history(user=Depends(identity)):
    async with db.connect() as conn:
        return [dict(row) for row in (await conn.execute(text("""SELECT s.id,s.submission_uuid,s.status,s.held,
            s.created_at,s.error_code,s.refunded,e.public_score,e.public_f1 FROM submissions s
            LEFT JOIN evaluations e ON e.submission_id=s.id WHERE s.user_id=:uid ORDER BY s.id DESC"""),
            {"uid":user["uid"]})).mappings()]
