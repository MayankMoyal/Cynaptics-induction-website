"""Identity service. Every authorization decision reads current SQLite state."""
import os
import time
import asyncio
import datetime
import ipaddress
import json
from typing import Literal
from urllib.parse import urlsplit
from contextlib import asynccontextmanager

import firebase_admin
from firebase_admin import auth, credentials
from google.auth.credentials import AnonymousCredentials
from anyio import to_thread
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import Response
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, EmailStr, Field, TypeAdapter
from sqlalchemy import URL, event, text
from sqlalchemy.ext.asyncio import create_async_engine
from starlette.exceptions import HTTPException as HTTPError

from .config import settings as cfg


def _encode(value):
    if isinstance(value,(datetime.datetime,datetime.date,datetime.time)):
        return value.isoformat()
    if isinstance(value,(bytes,bytearray)):
        return value.decode()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def dumps(content) -> bytes:
    """Compact UTF-8 JSON. The standard library replaces orjson (unpatched CVEs, see docs/DECISIONS.md)."""
    return json.dumps(content,separators=(",",":"),ensure_ascii=False,allow_nan=False,default=_encode).encode()


class JSONBody(Response):
    media_type = "application/json"

    def render(self, content):
        return dumps(content)

db = create_async_engine(URL.create("sqlite+aiosqlite", database=cfg.database_path))
prefix = "/api/v1"


@event.listens_for(db.sync_engine, "connect")
def configure(conn, _):
    cursor = conn.cursor()
    for pragma in ("busy_timeout=5000", "journal_mode=WAL", "synchronous=NORMAL", "foreign_keys=ON"):
        cursor.execute("PRAGMA " + pragma)
    cursor.close()


def institute(email: str) -> bool:
    return email.count("@") == 1 and email.endswith("@iiti.ac.in") and bool(email.split("@")[0])


class VerificationOnly(credentials.Base):
    """Signature checks use Google's public certificates, never privileged APIs."""
    def get_credential(self):
        return AnonymousCredentials()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.getenv("FIREBASE_AUTH_EMULATOR_HOST") and not cfg.development:
        raise RuntimeError("Emulator forbidden outside development")
    if not cfg.development:
        if cfg.firebase_project_id.startswith("demo-") or not cfg.owner or cfg.owner=="owner@iiti.ac.in":
            raise RuntimeError("Choose production Firebase and super administrator settings")
        if not cfg.frontend_origin.startswith("https://"):
            raise RuntimeError("Production requires an HTTPS frontend origin")
        portal = urlsplit(cfg.portal or "")
        if f"{portal.scheme}://{portal.netloc}" != cfg.frontend_origin or portal.query or portal.fragment:
            raise RuntimeError("PORTAL_URL must be a page on FRONTEND_ORIGIN")
        if not cfg.competition_start or not cfg.competition_end or cfg.competition_start>=cfg.competition_end:
            raise RuntimeError("Set valid competition start and end times")
        if not 2<=len(cfg.classes)<=256 or len(set(cfg.classes))!=len(cfg.classes):
            raise RuntimeError("Configure 2 to 256 distinct labels")
    if cfg.owner and not cfg.allow_non_institute_admins and not institute(cfg.owner):
        raise ValueError("Invalid owner domain")
    async with db.begin() as conn:
        await conn.execute(text("BEGIN IMMEDIATE"))
        await sdk.initialize(conn)
        seeded = await conn.execute(text("INSERT OR IGNORE INTO meta VALUES ('seeded','1')"))
        if seeded.rowcount:
            for item in filter(None, map(str.strip, cfg.admin_emails.split(","))):
                email = TypeAdapter(EmailStr).validate_python(item).lower()
                if not cfg.allow_non_institute_admins and not institute(email):
                    raise ValueError("Invalid seed domain")
                if email != cfg.owner:
                    await conn.execute(text("INSERT OR IGNORE INTO admins(email,added_by) VALUES (:email,'seed')"), {"email":email})
        await conn.execute(text("""WITH assigned AS (
            SELECT u.uid, CASE WHEN u.email=:owner THEN 'owner'
                ELSE COALESCE(a.role,'student') END AS role
            FROM users u LEFT JOIN admins a ON a.email=u.email
        )
        UPDATE users SET role=assigned.role FROM assigned
        WHERE users.uid=assigned.uid AND users.role!=assigned.role"""), {"owner":cfg.owner})
    # Independent writer lock shared by all API workers on this host.
    limits_path = os.getenv("RATE_LIMIT_DB") or str(cfg.database_path)+".limits.db"
    # Every bucket update is a write. Queue locally instead of making many
    # SQLite connections contend for the same writer lock during a burst.
    limits = create_async_engine(URL.create("sqlite+aiosqlite",database=limits_path),
                                 pool_size=1,max_overflow=0,pool_timeout=60,
                                 connect_args={"timeout":15})
    async with limits.begin() as conn:
        await conn.execute(text("PRAGMA journal_mode=WAL"))
        await conn.execute(text("PRAGMA synchronous=NORMAL"))
        await conn.execute(text("CREATE TABLE IF NOT EXISTS buckets(key TEXT PRIMARY KEY,tokens REAL,updated REAL)"))
    app.state.limits = limits
    app.state.firebase = firebase_admin.initialize_app(VerificationOnly(), options={"projectId":cfg.firebase_project_id})
    await submissions.initialize()
    try:
        from .maintenance import maintain
        worker = asyncio.create_task(maintain(db,cfg,submissions.scratch)) if os.getenv("MAINTENANCE_WORKER")=="1" else None
        try:
            yield
        finally:
            if worker:
                worker.cancel()
    finally:
        firebase_admin.delete_app(app.state.firebase)
        await limits.dispose()
        await db.dispose()


app = FastAPI(lifespan=lifespan, openapi_url="/openapi.json" if cfg.development else None,
              default_response_class=JSONBody)
app.add_middleware(CORSMiddleware, allow_origins=[cfg.frontend_origin],
                   allow_methods=["GET","PUT","POST","DELETE","PATCH"],
                   allow_headers=["Authorization","Content-Type","If-None-Match"],expose_headers=["ETag","Retry-After"])
app.add_middleware(GZipMiddleware)


@app.exception_handler(HTTPError)
async def error(request, exc):
    return JSONBody({"error":{"code":str(exc.status_code),"message":exc.detail,"details":{}}}, status_code=exc.status_code,headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def invalid(request,exc):
    errors=[{"field":e["loc"],"message":e["msg"]} for e in exc.errors()]
    if request.url.path==prefix+"/me":
        hints={
            "display_name":"Enter a display name with 2 to 40 characters on one line.",
            "full_name":"Enter your full name using 2 to 100 characters.",
            "roll_number":"Enter a roll number with 3 to 32 letters, numbers or hyphens and no spaces.",
        }
        for issue in errors:
            issue["message"]=hints.get(issue["field"][-1],"Check the profile fields and try again.")
    return JSONBody({"error":{"code":"VALIDATION","message":errors[0]["message"],"details":errors}},status_code=422)


INGRESS_HEADER = {"tunnel": "cf-connecting-ip", "caddy": "x-forwarded-for"}


def client_ip(request: Request) -> str:
    """Real client address. Without this every student shares the tunnel's address.

    The API port is published on loopback only, so the ingress is the only remote caller.
    Cloudflare sets CF-Connecting-IP itself, and Caddy replaces X-Forwarded-For with the peer it saw.
    """
    peer = request.client.host if request.client else ""
    header = INGRESS_HEADER.get(cfg.public_access_mode)
    if header:
        value = request.headers.get(header, "").split(",")[-1].strip()
        try:
            return str(ipaddress.ip_address(value))
        except ValueError:
            pass
    return peer


async def identity(request: Request) -> dict:
    scheme, _, token = request.headers.get("authorization","").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401,"Sign in required")
    try:
        verify = getattr(app.state, "development_verifier", auth.verify_id_token) if cfg.development else auth.verify_id_token
        if token.startswith("cyn_"):
            claims = await sdk.claims(request,token)
        else:
            claims = await to_thread.run_sync(verify, token, app.state.firebase)
            request.state.signed = claims.get("auth_time",int(time.time()))
    except (ValueError, auth.InvalidIdTokenError):
        raise HTTPException(401,"Invalid token")
    email = claims.get("email","").lower()
    if claims.get("email_verified") is not True or claims.get("firebase",{}).get("sign_in_provider") != "google.com":
        raise HTTPException(403,"Verified Google account required")
    params = {"uid":claims["sub"],"email":email}
    # Per-minute limits stay in this worker's memory: a shared SQLite write on every request
    # serializes all workers and stalls the portal when hundreds of students arrive together.
    minute.take("uid:"+params["uid"],cfg.api_per_minute)
    minute.take("ip:"+client_ip(request),cfg.ip_per_minute)
    if request.url.path.endswith("/uploads/init"):
        async with request.app.state.limits.begin() as conn:
            await conn.execute(text("BEGIN IMMEDIATE"))
            await bucket(conn,"upload:"+params["uid"],cfg.uploads_per_hour,3600)
    async with db.begin() as conn:
        grant = await conn.scalar(text("SELECT role FROM admins WHERE email=:email"),params)
        stored_role = "owner" if cfg.owner and email == cfg.owner else grant or "student"
        role = "super_admin" if stored_role == "owner" else stored_role
        if not institute(email) and not (role != "student" and cfg.allow_non_institute_admins):
            raise HTTPException(403,"Institute account required")
        if request.url.path.startswith(prefix+"/admin/") and role == "student":
            raise HTTPException(404,"Not found")
        fields = "uid,email,display_name,full_name,roll_number,status,extra_submissions"
        user = (await conn.execute(text(f"""SELECT {fields} FROM users
            WHERE uid=:uid AND email=:email AND role=:role
                AND last_seen_at>=datetime('now','-5 minutes')"""),
            dict(params,role=stored_role))).mappings().first()
        if user is None:
            await conn.execute(text("""INSERT INTO users(uid,email,role) VALUES (:uid,:email,:role)
                ON CONFLICT(uid) DO UPDATE SET email=excluded.email,role=excluded.role,
                    last_seen_at=CURRENT_TIMESTAMP
                WHERE users.email!=excluded.email OR users.role!=excluded.role
                    OR users.last_seen_at < datetime('now','-5 minutes')"""),dict(params,role=stored_role))
            user = (await conn.execute(text(f"SELECT {fields} FROM users WHERE uid=:uid"),params)).mappings().one()
        if user.status == "banned" and role != "super_admin":
            raise HTTPException(403,"Account suspended")
        result = dict(user,role=role)
        if hasattr(request.state,"sdk_id"):
            sdk.student(result,profile=False)
        return result


class MinuteBuckets:
    """Token buckets per worker process. Each worker enforces the full limit, so a client spread
    across WEB_CONCURRENCY workers can reach at most that multiple. Hourly limits stay in SQLite."""
    def __init__(self, period=60):
        self.period, self.state, self.checked = period, {}, time.monotonic()

    def take(self, key, limit):
        now = time.monotonic()
        tokens, updated = self.state.get(key, (limit, now))
        tokens = min(limit, tokens + (now - updated) * limit / self.period)
        if tokens < 1:
            raise HTTPException(429, "Too many requests", headers={"Retry-After": str(int(self.period / max(limit, 1)) + 1)})
        self.state[key] = (tokens - 1, now)
        if now - self.checked > self.period:
            # A bucket idle for a full period is full again and needs no entry.
            self.checked = now
            self.state = {k: v for k, v in self.state.items() if now - v[1] < self.period}


minute = MinuteBuckets()


async def bucket(conn,key,limit,period):
    now=time.time()
    record=(await conn.execute(text("SELECT tokens,updated FROM buckets WHERE key=:key"),dict(key=key))).first()
    balance=min(limit,record.tokens+max(0,now-record.updated)*limit/period) if record else limit
    if balance<1:
        raise HTTPException(429,"Too many requests",headers={"Retry-After":str(int(period/max(limit,1))+1)})
    await conn.execute(text("INSERT OR REPLACE INTO buckets VALUES(:key,:tokens,:now)"),dict(key=key,tokens=balance-1,now=now))


@app.middleware("http")
async def protect(request,call_next):
    response=await call_next(request)
    response.headers.update({"X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer",
                             "Content-Security-Policy":"frame-ancestors 'none'"})
    if not cfg.development:
        response.headers["Strict-Transport-Security"]="max-age=31536000"
    return response


@app.get(prefix+"/healthz")
async def health():
    return {"ok": True}


@app.get(prefix+"/readyz")
async def ready():
    async with db.connect() as conn:
        return {"ok":bool(await conn.scalar(text("SELECT value FROM meta WHERE key='seeded'")))}


@app.get(prefix+"/me")
async def me(user=Depends(identity)):
    async with db.connect() as conn:
        return dict(user,mentor=await mentors.lookup(conn,user["email"],user["roll_number"]))


async def owners(conn) -> set[str]:
    """The primary owner from SUPER_ADMIN_EMAIL plus everyone they granted Owner."""
    granted = await conn.scalars(text("SELECT email FROM admins WHERE role='owner'"))
    return {cfg.owner, *granted} - {""}


@app.get(prefix+"/admin/admins")
async def admins(user=Depends(identity)):
    if user["role"] != "super_admin":
        raise HTTPException(404,"Not found")
    async with db.connect() as conn:
        rows = (await conn.execute(text("""SELECT email,role FROM admins
            WHERE email!=:owner ORDER BY email"""),{"owner":cfg.owner})).all()
    # Every owner manages admins. Only the primary owner, who is set on the server, grants or removes Owner.
    return {"locked":cfg.owner,"admins":[row.email for row in rows if row.role=="admin"],
            "owners":[row.email for row in rows if row.role=="owner"],
            "manage_owners":bool(cfg.owner) and user["email"]==cfg.owner}


class Change(BaseModel):
    email: EmailStr
    reason: str = Field(min_length=10,max_length=500)
    confirmation: str
    role: Literal["admin","owner","student"] = "admin"


@app.put(prefix+"/admin/admins")
@app.delete(prefix+"/admin/admins")
async def change_admin(change: Change, request: Request, user=Depends(identity)):
    if user["role"] != "super_admin":
        raise HTTPException(403,"Access denied")
    email = change.email.lower()
    if email == cfg.owner or (not institute(email) and not cfg.allow_non_institute_admins):
        raise HTTPException(403,"Protected or invalid address")
    if change.confirmation != email or len(change.reason.strip()) < 10:
        raise HTTPException(400,"Type the email and provide a reason")
    if email == user["email"]:
        raise HTTPException(403,"Ask another owner to change your own access")
    role = change.role if request.method == "PUT" else "student"
    values = dict(email=email,actor=user["email"],reason=change.reason,ip=client_ip(request),role=role)
    async with db.begin() as conn:
        await conn.execute(text("BEGIN IMMEDIATE"))
        previous = await conn.scalar(text("SELECT role FROM admins WHERE email=:email"),values) or "student"
        if previous == role:
            raise HTTPException(409,"No change")
        if "owner" in (previous, role) and user["email"] != cfg.owner:
            raise HTTPException(403,"Only the primary owner can grant or remove Owner")
        if role == "student":
            await conn.execute(text("DELETE FROM admins WHERE email=:email"),values)
        else:
            await conn.execute(text("""INSERT INTO admins(email,added_by,role) VALUES (:email,:actor,:role)
                ON CONFLICT(email) DO UPDATE SET role=excluded.role,added_by=excluded.added_by,
                    added_at=CURRENT_TIMESTAMP"""),values)
        await conn.execute(text("UPDATE users SET role=:role WHERE email=:email"),values)
        action = "remove" if role == "student" else "add" if previous == "student" else "change_role"
        await conn.execute(text("""INSERT INTO audit_log(actor_email,action,target_type,target_id,reason,before_json,after_json,ip)
            VALUES (:actor,:action,'admin',:email,:reason,:before,:after,:ip)"""),
            dict(values,action=action,before=dumps({"role":previous}).decode(),after=dumps({"role":role}).decode()))
    return {"ok":True}


from . import submissions, student, admin, sdk, datasets, mentors
app.include_router(sdk.router,prefix=prefix)
app.include_router(datasets.router,prefix=prefix)
app.include_router(submissions.router, prefix=prefix)
app.include_router(student.router, prefix=prefix)
app.include_router(admin.router, prefix=prefix)
app.include_router(mentors.router, prefix=prefix)
