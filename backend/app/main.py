"""Identity service. Every authorization decision reads current SQLite state."""
import os
import time
import asyncio
from contextlib import asynccontextmanager

import firebase_admin
from firebase_admin import auth, credentials
from google.auth.credentials import AnonymousCredentials
from anyio import to_thread
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import Response
import orjson
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, EmailStr, Field, TypeAdapter
from sqlalchemy import URL, event, text
from sqlalchemy.ext.asyncio import create_async_engine
from starlette.exceptions import HTTPException as HTTPError

from .config import settings as cfg


class ORJSONResponse(Response):
    media_type = "application/json"

    def render(self, content):
        return orjson.dumps(content,option=orjson.OPT_NON_STR_KEYS)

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
              default_response_class=ORJSONResponse)
app.add_middleware(CORSMiddleware, allow_origins=[cfg.frontend_origin],
                   allow_methods=["GET","PUT","POST","DELETE","PATCH"],
                   allow_headers=["Authorization","Content-Type","If-None-Match"],expose_headers=["ETag","Retry-After"])
app.add_middleware(GZipMiddleware)


@app.exception_handler(HTTPError)
async def error(request, exc):
    return ORJSONResponse({"error":{"code":str(exc.status_code),"message":exc.detail,"details":{}}}, status_code=exc.status_code,headers=exc.headers)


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
    return ORJSONResponse({"error":{"code":"VALIDATION","message":errors[0]["message"],"details":errors}},status_code=422)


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
    async with request.app.state.limits.begin() as conn:
        await conn.execute(text("BEGIN IMMEDIATE"))
        await bucket(conn,"uid:"+params["uid"],cfg.api_per_minute,60)
        await bucket(conn,"ip:"+request.client.host,cfg.api_per_minute*20,60)
        if request.url.path.endswith("/uploads/init"):
            await bucket(conn,"upload:"+params["uid"],cfg.uploads_per_hour,3600)
    async with db.begin() as conn:
        admin = await conn.scalar(text("SELECT 1 FROM admins WHERE email=:email"),params)
        role = "super_admin" if cfg.owner and email == cfg.owner else "admin" if admin else "student"
        if not institute(email) and not (role != "student" and cfg.allow_non_institute_admins):
            raise HTTPException(403,"Institute account required")
        if request.url.path.startswith(prefix+"/admin/") and role == "student":
            raise HTTPException(404,"Not found")
        fields = "uid,email,display_name,full_name,roll_number,status,extra_submissions"
        user = (await conn.execute(text(f"""SELECT {fields} FROM users
            WHERE uid=:uid AND email=:email AND last_seen_at>=datetime('now','-5 minutes')"""),
            params)).mappings().first()
        if user is None:
            await conn.execute(text("""INSERT INTO users(uid,email) VALUES (:uid,:email)
                ON CONFLICT(uid) DO UPDATE SET email=excluded.email,last_seen_at=CURRENT_TIMESTAMP
                WHERE users.email!=excluded.email OR last_seen_at < datetime('now','-5 minutes')"""),params)
            user = (await conn.execute(text(f"SELECT {fields} FROM users WHERE uid=:uid"),params)).mappings().one()
        if user.status == "banned" and role != "super_admin":
            raise HTTPException(403,"Account suspended")
        result = dict(user,role=role)
        if hasattr(request.state,"sdk_id"):
            sdk.student(result)
        return result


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
    return user


@app.get(prefix+"/admin/admins")
async def admins(user=Depends(identity)):
    if user["role"] != "super_admin":
        raise HTTPException(404,"Not found")
    async with db.connect() as conn:
        rows = await conn.scalars(text("SELECT email FROM admins WHERE email!=:owner ORDER BY email"),{"owner":cfg.owner})
        return {"locked":cfg.owner,"admins":list(rows)}


class Change(BaseModel):
    email: EmailStr
    reason: str = Field(min_length=10,max_length=500)
    confirmation: str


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
    adding = request.method == "PUT"
    values = dict(email=email,actor=cfg.owner,reason=change.reason,ip=request.client.host,
                  action="add" if adding else "remove",before="false" if adding else "true",
                  after="true" if adding else "false")
    async with db.begin() as conn:
        await conn.execute(text("BEGIN IMMEDIATE"))
        result = await conn.execute(text("INSERT OR IGNORE INTO admins(email,added_by) VALUES (:email,:actor)"
            if adding else "DELETE FROM admins WHERE email=:email"),values)
        if not result.rowcount:
            raise HTTPException(409,"No change")
        await conn.execute(text("""INSERT INTO audit_log(actor_email,action,target_type,target_id,reason,before_json,after_json,ip)
            VALUES (:actor,:action,'admin',:email,:reason,:before,:after,:ip)"""),values)
    return {"ok":True}


from . import submissions, student, admin, sdk, datasets
app.include_router(sdk.router,prefix=prefix)
app.include_router(datasets.router,prefix=prefix)
app.include_router(submissions.router, prefix=prefix)
app.include_router(student.router, prefix=prefix)
app.include_router(admin.router, prefix=prefix)
