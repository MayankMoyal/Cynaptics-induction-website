"""Private training releases. Only the owner can change the published version."""

import json
import os
import re

from anyio import to_thread
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from . import main, sdk

router = APIRouter()


def storage(version, sign=False):
    import boto3
    from botocore.config import Config
    from botocore.exceptions import BotoCoreError, ClientError

    account = os.getenv("R2_ACCOUNT_ID", "")
    if not re.fullmatch("[a-fA-F0-9]{32}", account) or not all(
        os.getenv(k) for k in ("R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")
    ):
        raise HTTPException(503, "Training storage has not been configured")
    try:
        client = boto3.client(
            "s3",
            region_name="auto",
            endpoint_url=f"https://{account}.r2.cloudflarestorage.com",
            aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
            config=Config(
                signature_version="s3v4",
                connect_timeout=5,
                read_timeout=10,
                retries={"max_attempts": 2},
            ),
        )
        params = dict(Bucket=os.environ["R2_BUCKET"], Key=f"training/{version}.zip")
        obj = client.head_object(**params)
        url = (
            client.generate_presigned_url("get_object", Params=params, ExpiresIn=1800)
            if sign
            else None
        )
        return obj["ContentLength"], obj["ETag"], url
    except (BotoCoreError, ClientError):
        raise HTTPException(503, "Cannot verify the training ZIP in R2")


async def owner(user=Depends(main.identity)):
    if user["role"] != "super_admin":
        raise HTTPException(403, "Access denied")
    return user


async def active(c):
    return await c.scalar(text("SELECT value FROM meta WHERE key='sdk_release'")) or ""


@router.get("/admin/datasets")
async def releases(user=Depends(owner)):
    async with main.db.connect() as c:
        rows = (
            await c.execute(text("SELECT * FROM sdk_releases ORDER BY created DESC"))
        ).mappings()
        return dict(active=await active(c), versions=[dict(row) for row in rows])


class Release(BaseModel):
    version: str = Field(default="", pattern=r"^([a-zA-Z0-9][a-zA-Z0-9_.-]{0,63})?$")
    sha256: str = Field(default="", pattern=r"^([a-fA-F0-9]{64})?$")


@router.post("/admin/datasets")
async def publish(body: Release, request: Request, user=Depends(owner)):
    v = body.version
    if v:
        size, etag, _ = await to_thread.run_sync(storage, v)
        if not size or not body.sha256:
            raise HTTPException(422, "A nonempty ZIP and its SHA-256 are required")
    async with main.db.begin() as c:
        await c.execute(text("BEGIN IMMEDIATE"))
        before = await active(c)
        if v:
            params = dict(v=v, sha=body.sha256.lower(), size=size, etag=etag)
            await c.execute(
                text(
                    "INSERT OR IGNORE INTO sdk_releases VALUES(:v,:sha,:size,:etag,unixepoch())"
                ),
                params,
            )
            if not await c.scalar(
                text("""SELECT 1 FROM sdk_releases WHERE version=:v AND sha256=:sha
                                         AND size=:size AND etag=:etag"""),
                params,
            ):
                raise HTTPException(409, "Version changed. Upload under a new version.")
        await c.execute(
            text("INSERT OR REPLACE INTO meta VALUES('sdk_release',:v)"), dict(v=v)
        )
        await c.execute(
            text("""INSERT INTO audit_log(actor_email,action,target_type,target_id,reason,before_json,after_json,ip)
          VALUES(:actor,'set','dataset','training','Change published training release',:old,:new,:ip)"""),
            dict(
                actor=user["email"],
                old=json.dumps(before),
                new=json.dumps(v),
                ip=main.client_ip(request),
            ),
        )
    return {"active": v}


@router.get("/sdk/dataset")
async def download(response: Response, user=Depends(main.identity)):
    sdk.enabled()
    sdk.student(user)
    response.headers["Cache-Control"] = "no-store"
    async with main.db.connect() as c:
        row = (
            await c.execute(
                text("SELECT * FROM sdk_releases WHERE version=:v"),
                dict(v=await active(c)),
            )
        ).first()
    if not row:
        raise HTTPException(404, "Training downloads disabled")
    size, etag, url = await to_thread.run_sync(storage, row.version, True)
    if (size, etag) != (row.size, row.etag):
        raise HTTPException(409, "Release changed. Contact the organizers.")
    return dict(version=row.version, size=size, sha256=row.sha256, url=url)
