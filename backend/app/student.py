import hashlib
import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import text

from . import main
from .ranking import leaderboard_state, settings, submission_limits

router = APIRouter()
board_cache = {}

VISIBLE_LEADERBOARD = """FROM leaderboard l JOIN users u ON u.uid=l.user_id
    JOIN submissions s ON s.id=l.best_submission_id
    WHERE NOT l.hidden AND u.status='active' AND NOT u.hidden AND NOT s.held AND NOT s.invalidated"""


async def rows(c,sql,**params):
    return [dict(r) for r in (await c.execute(text(sql),params)).mappings()]


def cached(request,value,version=None):
    payload = value if isinstance(value,bytes) else main.dumps(value)
    tag = '"'+(str(version) if version is not None else hashlib.sha256(payload).hexdigest())+'"'
    headers = {"ETag":tag,"Cache-Control":"private,no-cache"}
    if request.headers.get("if-none-match")==tag:
        return Response(status_code=304,headers=headers)
    return Response(payload,media_type="application/json",headers=headers)


@router.get("/competition")
async def competition(user=Depends(main.identity)):
    async with main.db.connect() as c:
        state = await settings(c)
    cfg = main.cfg
    return dict(start=int(state.get("start",cfg.competition_start or 0)),end=int(state.get("end",cfg.competition_end or 0)),
        maintenance=state.get("maintenance")=="1",paused=state.get("pause")=="1" or cfg.pause_submissions,
        frozen=state.get("freeze","0")!="0",revealed=state.get("reveal")=="1",leaderboard=leaderboard_state(state),
        classes=cfg.classes,metric=cfg.primary_metric,max_unzipped_mb=cfg.max_unzipped_mb,**submission_limits(state,cfg))


@router.get("/competition/stats")
async def competition_stats(response: Response):
    async with main.db.connect() as conn:
        await conn.execute(text("BEGIN"))
        state = await settings(conn)
        count = await conn.scalar(text(f"SELECT COUNT(*) {VISIBLE_LEADERBOARD}"))
    limits = submission_limits(state,main.cfg)
    response.headers["Cache-Control"] = "public, max-age=10"
    return {
        "end": int(state.get("end", main.cfg.competition_end or 0)),
        "ranked_students": count,
        "limit": limits["quota"],
        "hours": limits["submission_window_hours"],
        "max_zip_mb": limits["max_zip_mb"],
        "leaderboard": leaderboard_state(state),
        # Lets the CLI find the portal (approval page, starter kit) from the API address alone.
        "portal": main.cfg.portal,
    }


@router.get("/leaderboard")
@router.get("/leaderboard/me")
async def leaderboard(request: Request,user=Depends(main.identity)):
    async with main.db.connect() as c:
        await c.execute(text("BEGIN"))
        version = await c.scalar(text("SELECT value FROM meta WHERE key='leaderboard_version'"))
        if version not in board_cache:
            state = await settings(c)
            metric = "private_score" if state.get("reveal")=="1" else "public_score"
            ranked = await rows(c,f"""SELECT u.display_name,l.{metric} score,l.tiebreak macro_f1,s.created_at
                {VISIBLE_LEADERBOARD}
                ORDER BY score DESC,macro_f1 DESC,s.created_at,s.id""")
            history=await rows(c,f"""SELECT u.display_name,e.{metric} score FROM submissions s
                JOIN users u ON s.user_id=u.uid JOIN evaluations e ON e.submission_id=s.id
                WHERE s.status='COMPLETED' AND NOT s.held AND NOT s.invalidated AND NOT u.hidden
                AND u.status='active' AND (:freeze=0 OR s.finished_at<=:freeze)
                ORDER BY s.created_at,s.id""",freeze=int(state.get("freeze","0")))
            trends={}
            for item in history:
                trends.setdefault(item["display_name"],[]).append(item["score"])
            for i,row in enumerate(ranked,1):
                row["rank"]=i
                row["history"]=trends.get(row["display_name"],[])[-12:]
            board_cache.clear()
            board_cache[version] = main.dumps(ranked)
        data = board_cache[version]
        # Admins always see rankings. Students see them only while the leaderboard is open.
        if user["role"] == "student" and not leaderboard_state(await settings(c))["open"]:
            # A scheduled opening changes no score, so the closed reply needs its own ETag.
            data, version = b"[]", f"{version}-closed"
    if request.url.path.endswith("/me"):
        return next((r for r in json.loads(data) if r["display_name"]==user["display_name"]),None)
    return cached(request,data,version)


@router.get("/me/status")
async def status(request: Request,user=Depends(main.identity)):
    async with main.db.connect() as c:
        data = await rows(c,"""SELECT s.id,s.status,s.held,(SELECT count(*) FROM jobs q WHERE q.status='QUEUED'
            AND (q.priority>j.priority OR (q.priority=j.priority AND q.id<j.id))) ahead
            FROM jobs j JOIN submissions s ON j.submission_id=s.id WHERE s.user_id=:uid
            AND j.status IN ('QUEUED','RUNNING','EVALUATING') ORDER BY s.id DESC LIMIT 1""",uid=user["uid"])
        if data:
            mean = await c.scalar(text("SELECT avg(finished_at-started_at) FROM submissions WHERE status='COMPLETED'"))
            data[0]["eta_s"] = int(data[0]["ahead"]*(mean or main.cfg.run_timeout_s))
    return cached(request,data[0] if data else None)


@router.get("/submissions/{sid}")
@router.get("/submissions/{sid}/report")
@router.get("/submissions/{sid}/logs")
async def detail(sid:int,request:Request,user=Depends(main.identity)):
    async with main.db.connect() as c:
        data = await rows(c,"""SELECT s.id,s.submission_uuid,s.status,s.held,s.error_code,s.refunded,
            s.created_at,s.finished_at,e.public_report,e.private_report,e.timings FROM submissions s
            LEFT JOIN evaluations e ON e.submission_id=s.id WHERE s.id=:sid AND s.user_id=:uid""",sid=sid,uid=user["uid"])
        if not data:
            raise HTTPException(404,"Submission not found")
        row = data[0]
        if request.url.path.endswith("/logs"):
            return {"stage":row["status"],"code":row["error_code"],"timings":row["timings"]}
        private = row.pop("private_report")
        row["report"] = json.loads(row.pop("public_report") or "null")
        if (await settings(c)).get("reveal")=="1":
            row["private"] = json.loads(private or "null")
        return row


@router.get("/announcements")
async def announcements(request:Request,since:int=0,user=Depends(main.identity)):
    async with main.db.connect() as c:
        items = await rows(c,"""SELECT a.id,a.title,a.body_md,a.level,a.pinned,a.publish_at,r.read_at
            FROM announcements a LEFT JOIN announcement_reads r ON r.announcement_id=a.id AND r.user_id=:uid
            WHERE a.status IN ('published','scheduled') AND a.publish_at<=unixepoch()
            AND (a.expire_at IS NULL OR a.expire_at>unixepoch()) AND a.updated_at>=:since
            AND (a.audience='all' OR (a.audience='users' AND EXISTS
            (SELECT 1 FROM json_each(a.audience_user_ids) WHERE value=:uid))
            OR (a.audience='shortlisted' AND EXISTS (SELECT 1 FROM shortlist_entries e
            JOIN shortlists l ON l.id=e.shortlist_id WHERE e.user_id=:uid AND l.status='published'
            AND :active=1))) ORDER BY a.pinned DESC,a.publish_at DESC""",
            uid=user["uid"],since=since,active=user["status"]=="active")
    return cached(request,items)


@router.get("/notifications")
async def notifications(user=Depends(main.identity)):
    async with main.db.connect() as c:
        return await rows(c,"SELECT * FROM notifications WHERE user_id=:uid ORDER BY id DESC",uid=user["uid"])


@router.post("/notifications/{item}/read")
@router.post("/announcements/{item}/read")
async def mark_read(request: Request,item:int,user=Depends(main.identity)):
    async with main.db.begin() as c:
        query = ("UPDATE notifications SET read_at=unixepoch() WHERE id=:id AND user_id=:uid"
                 if "/notifications/" in request.url.path else
                 "INSERT OR IGNORE INTO announcement_reads(announcement_id,user_id) VALUES(:id,:uid)")
        await c.execute(text(query),dict(id=item,uid=user["uid"]))
    return {"ok":True}


@router.get("/results")
async def results(user=Depends(main.identity)):
    async with main.db.connect() as c:
        lists = await rows(c,"SELECT id,name,message_md,version FROM shortlists WHERE status='published' ORDER BY published_at DESC")
        for item in lists:
            item["names"] = list(await c.scalars(text("""SELECT u.display_name FROM shortlist_entries e JOIN users u ON u.uid=e.user_id
                WHERE e.shortlist_id=:id AND u.status='active' AND NOT u.hidden AND NOT EXISTS
                (SELECT 1 FROM submissions s WHERE s.user_id=u.uid AND s.held) ORDER BY e.rank"""),dict(id=item["id"])))
            item["selected"] = user["display_name"] in item["names"]
        return lists
