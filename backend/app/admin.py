"""Privileged controls. Mutations and audit entries share one write transaction."""
import csv
import io
import json
import time
from pathlib import Path
from zipfile import ZipFile
from anyio import to_thread
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text

from . import main
from .ranking import leaderboard_state,rebuild,settings,submission_limits
from .student import rows

router = APIRouter(prefix="/admin")


@router.get("/cases/{case_id}/evidence")
async def evidence(case_id:int,request:Request,user=Depends(main.identity)):
    async with main.db.begin() as c:
        ids=list(await c.scalars(text("SELECT submission_id FROM integrity_case_members WHERE case_id=:id ORDER BY submission_id"),dict(id=case_id)))
        if not ids:
            raise HTTPException(404)
        await audit(c,user,request,"read","evidence",case_id,"Inspect case evidence",None,ids)
    def read():
        output=[]
        for sid in ids:
            path=Path(main.cfg.database_path).resolve().parent.parent/"quarantine"/str(case_id)/f"{sid}.zip"
            files={}
            if path.is_file():
                with ZipFile(path) as z:
                    budget=1024*1024
                    for item in z.infolist():
                        if item.filename.endswith(".py") and budget>0:
                            with z.open(item) as f:
                                data=f.read(budget)
                            budget-=len(data)
                            files[item.filename]=data.decode("utf-8-sig","replace")
            output.append(dict(id=sid,files=files))
        return output
    return await to_thread.run_sync(read)
tables = {"users":"users","submissions":"submissions","queue":"jobs","cases":"integrity_cases",
          "audit":"audit_log","announcements":"announcements","shortlists":"shortlists","settings":"settings",
          "notes":"user_notes","actions":"integrity_actions","members":"integrity_case_members",
          "evaluations":"evaluations","entries":"shortlist_entries","system":"meta","adjustments":"quota_adjustments",
          "mentors":"mentor_assignments"}


async def audit(c,user,request,action,kind,target,reason,before,after):
    await c.execute(text("""INSERT INTO audit_log(actor_email,action,target_type,target_id,reason,before_json,after_json,ip)
        VALUES(:actor,:action,:kind,:target,:reason,:before,:after,:ip)"""),
        dict(actor=user["email"],action=action,kind=kind,target=str(target),reason=reason,
             before=json.dumps(before),after=json.dumps(after),ip=main.client_ip(request)))


@router.get("/overview")
async def overview(user=Depends(main.identity)):
    async with main.db.connect() as c:
        info = (await rows(c,"""SELECT (SELECT count(*) FROM users WHERE role='student') users,
            (SELECT count(*) FROM users WHERE role='student' AND last_seen_at>=datetime('now','-1 day')) active,
            count(*) submissions,count(*) FILTER(WHERE created_at>=unixepoch()-86400) today,
            count(*) FILTER(WHERE status='QUEUED') queued,
            count(*) FILTER(WHERE status='FAILED_USER_ERROR') user_errors,
            count(*) FILTER(WHERE status='FAILED_PLATFORM_ERROR') platform_errors FROM submissions"""))[0]
        info["cases"] = await rows(c,"SELECT severity,count(*) total FROM integrity_cases WHERE status IN ('OPEN','UNDER_REVIEW') GROUP BY severity")
        info["hourly"] = await rows(c,"SELECT created_at/3600 hour,count(*) total FROM submissions WHERE created_at>unixepoch()-86400 GROUP BY hour ORDER BY hour")
        info["distribution"] = await rows(c,"SELECT round(public_score,1) score,count(*) total FROM leaderboard GROUP BY score")
        info["running"] = await rows(c,"SELECT * FROM jobs WHERE status IN ('RUNNING','EVALUATING')")
        info["system"] = dict((await c.execute(text("SELECT * FROM meta"))).all())
        info["system"].update(classes=main.cfg.classes,metric=main.cfg.primary_metric,private_split=main.cfg.enable_private_leaderboard)
        avg=await c.scalar(text("SELECT avg(finished_at-started_at) FROM submissions WHERE status='COMPLETED'"))
        info["daily_capacity"]=int(86400*len(main.cfg.gpu_devices.split(","))/max(1,avg or main.cfg.run_timeout_s))
        info["estimated_queue_minutes"]=int(info["queued"]*1440/max(1,info["daily_capacity"]))
        limits = submission_limits(await settings(c),main.cfg)
        info["capacity_warning"]=info["daily_capacity"]*limits["submission_window_hours"] < info["active"]*limits["quota"]*24
        return info


@router.get("/data/{section}")
async def data(section:str,q:str="",export:bool=False,offset:int=0,user=Depends(main.identity)):
    if section not in tables or offset<0:
        raise HTTPException(404)
    table = tables[section]
    order = "CASE severity WHEN 'HIGH' THEN 0 WHEN 'MEDIUM' THEN 1 ELSE 2 END,id DESC" if section=="cases" else "rowid DESC"
    async with main.db.connect() as c:
        cols = [r[1] for r in await c.execute(text(f"PRAGMA table_info({table})"))]
        if section=="users":
            cols=[col for col in cols if col not in ("branch","year")]
        where = " OR ".join(f"instr(lower(cast({col} as text)),lower(:q))>0" for col in cols)
        fields=",".join(cols) if section=="users" else "*"
        if section=="submissions":
            fields+=", (SELECT public_score FROM evaluations WHERE submission_id=submissions.id) AS public_score"
            cols.append("public_score")
        if "user_id" in cols:
            # Organisers recognise names, not Firebase user IDs.
            fields+=f", (SELECT coalesce(display_name,email) FROM users WHERE uid={table}.user_id) AS student"
            cols.append("student")
        restricted = user["role"]!="super_admin"
        visibility = "1"
        if restricted and section=="users":
            visibility="email!=:owner AND role!='owner'"
        if restricted and section=="audit":
            visibility="target_type!='admin'"
        result = await rows(c,f"SELECT {fields} FROM {table} WHERE {visibility} AND (:q='' OR {where}) ORDER BY {order} LIMIT :count OFFSET :offset",
                            q=q,count=-1 if export else 200,offset=offset,owner=main.cfg.owner)
        hidden = await main.owners(c) if restricted else set()
        if hidden:
            # Admins never see who the owners are. Storage and owner views keep the real attribution.
            for row in result:
                for key in ("actor_email","actor","author","created_by","assigned_to","resolved_by","before_json","after_json"):
                    if isinstance(row.get(key),str):
                        for email in hidden:
                            row[key]=row[key].replace(email,"Admin")
        if section=="users":
            for row in result:
                if row["role"]=="owner":
                    row["role"]="super_admin"
    if not export:
        return result
    return download(result,cols,section)


def download(result,cols,name):
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(cols)
    for row in result:
        writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v for v in row.values()])
    return Response(stream.getvalue(),media_type="text/csv",headers={"Content-Disposition":f'attachment; filename="{name}.csv"'})


class Decision(BaseModel):
    reason: str = Field(min_length=10,max_length=1000)
    confirmation: str
    value: str = Field(default="",max_length=4000)
    case: int | None = None

    @model_validator(mode="after")
    def validate_reason(self):
        if len(self.reason.strip())<10:
            raise ValueError("Explain this decision in at least 10 characters")
        return self


def require(valid,detail="Invalid operation"):
    if not valid:
        raise HTTPException(422,detail)


async def notify(c,uid,title,body):
    await c.execute(text("""INSERT INTO notifications(user_id,kind,title,body)
        VALUES(:uid,'organiser',:title,:body)"""),dict(uid=uid,title=title,body=body))


@router.post("/action/{section}/{target}/{action}")
async def decide(section:str,target:str,action:str,body:Decision,request:Request,user=Depends(main.identity)):
    require(body.confirmation==target,"Type the target identifier")
    keys = {"users":"uid","submissions":"id","cases":"id","announcements":"id","shortlists":"id","settings":"key"}
    require(section in keys)
    params = dict(id=target,actor=user["email"],reason=body.reason,value=body.value)
    query = f"SELECT * FROM {tables[section]} WHERE {keys[section]}=:id"
    async with main.db.begin() as c:
        await c.execute(text("BEGIN IMMEDIATE"))
        before = await rows(c,query,id=target)
        if section!="settings" and not before:
            raise HTTPException(404)
        async def execute(sql,**extra):
            return await c.execute(text(sql),{**params,**extra})
        if section=="users":
            require(before[0]["email"]!=main.cfg.owner and before[0]["role"]!="owner","Protected account")
            if action in ("ban","disqualify","reinstate"):
                status = {"ban":"banned","disqualify":"disqualified","reinstate":"active"}[action]
                await execute("UPDATE users SET status=:status,ban_reason=:reason WHERE uid=:id",status=status)
                await notify(c,target,"Competition status",status)
            elif action in ("hide","unhide"):
                await execute("UPDATE users SET hidden=:hidden WHERE uid=:id",hidden=action=="hide")
            elif action=="name":
                name=body.value.strip()
                require(2<=len(name)<=40 and "\n" not in name and "\r" not in name)
                if (await execute("SELECT 1 FROM users WHERE display_name=:name AND uid!=:id",name=name)).first():
                    raise HTTPException(409,"That display name is taken. Choose a different display name.")
                await execute("UPDATE users SET display_name=:name WHERE uid=:id",name=name)
            elif action=="grant":
                require(body.value.isdigit() and 0<int(body.value)<=100)
                await execute("UPDATE users SET extra_submissions=extra_submissions+:value WHERE uid=:id")
                await execute("INSERT INTO quota_adjustments(user_id,delta,reason,actor) VALUES(:id,:value,:reason,:actor)")
            elif action=="reset":
                await execute("UPDATE submissions SET refunded=1 WHERE user_id=:id AND counted=1")
                await execute("INSERT INTO quota_adjustments(user_id,delta,reason,actor) VALUES(:id,0,:reason,:actor)")
            elif action in ("message","warn"):
                require(bool(body.value.strip()))
                await notify(c,target,"Notice from organisers",body.value)
            elif action=="note":
                await execute("INSERT INTO user_notes(user_id,author,note) VALUES(:id,:actor,:value)")
            else:
                raise HTTPException(422)
        elif section=="submissions":
            if action=="priority":
                require(body.value.isdecimal() and int(body.value)<=1000)
                await execute("UPDATE jobs SET priority=:value WHERE submission_id=:id AND status='QUEUED'")
            elif action=="refund":
                await execute("UPDATE submissions SET refunded=1 WHERE id=:id")
            elif action in ("cancel","invalidate"):
                status = "CANCELLED" if action=="cancel" else "INVALIDATED"
                await execute("UPDATE submissions SET status=:status,invalidated=1,finished_at=unixepoch() WHERE id=:id",status=status)
                await execute("UPDATE jobs SET status='CANCELLED' WHERE submission_id=:id")
            elif action=="reinstate":
                require((await execute("SELECT 1 FROM evaluations WHERE submission_id=:id")).first())
                await execute("UPDATE submissions SET status=CASE WHEN held THEN 'COMPLETED_HELD' ELSE 'COMPLETED' END,invalidated=0 WHERE id=:id")
            elif action=="retry":
                require(before[0]["status"] in ("FAILED_PLATFORM_ERROR","FAILED_USER_ERROR","CANCELLED"))
                from .submissions import scratch
                key=(await execute("SELECT id FROM uploads WHERE submission_id=:id")).scalar()
                require(key and (scratch/key/"files").is_dir(),"Source already removed. Use stored predictions to rescore completed jobs.")
                await execute("UPDATE submissions SET status='QUEUED',invalidated=0,error_code=NULL WHERE id=:id")
                await execute("UPDATE jobs SET status='QUEUED',attempts=0,locked_by=NULL,worker_state=NULL,run_after=unixepoch() WHERE submission_id=:id")
            else:
                raise HTTPException(422)
        elif section=="cases":
            if action in ("dismiss","confirm"):
                await execute("""UPDATE integrity_cases SET status=:status,resolved_by=:actor,
                    resolution=:reason,resolved_at=unixepoch() WHERE id=:id""",status="DISMISSED" if action=="dismiss" else "CONFIRMED")
                await execute("""UPDATE submissions SET held=0,status=CASE WHEN status='COMPLETED_HELD' THEN 'COMPLETED'
                    ELSE status END WHERE id IN (SELECT submission_id FROM integrity_case_members WHERE case_id=:id)
                    AND NOT EXISTS (SELECT 1 FROM integrity_case_members m JOIN integrity_cases i ON m.case_id=i.id
                    WHERE m.submission_id=submissions.id AND i.severity='HIGH' AND i.status IN ('OPEN','UNDER_REVIEW'))""")
            elif action=="assign":
                await execute("UPDATE integrity_cases SET assigned_to=:value,status='UNDER_REVIEW' WHERE id=:id")
            else:
                require(action=="note")
        elif section=="settings":
            require(action=="set")
            if target in ("quota","submission_window_hours","max_zip_mb","leaderboard","leaderboard_opens"):
                if user["role"] != "super_admin":
                    raise HTTPException(403,"Only an owner can change this setting")
            if target=="leaderboard":
                require(body.value in ("0","1"))
                # Turning it on cancels any schedule. Turning it off drops a schedule that already passed.
                await execute("""DELETE FROM settings WHERE key='leaderboard_opens'
                    AND (:value='1' OR CAST(value AS INTEGER)<=unixepoch())""")
            elif target=="leaderboard_opens":
                # Entered as days from now. A positive value hides the leaderboard until then; 0 cancels the schedule.
                require(body.value.isascii() and body.value.isdecimal() and int(body.value)<=365,"Enter 0 to 365 days")
                days=int(body.value)
                if not days and leaderboard_state(await settings(c))["open"]:
                    # Clearing a schedule that already opened must not hide the leaderboard again.
                    await execute("INSERT INTO settings VALUES('leaderboard','1') ON CONFLICT(key) DO UPDATE SET value='1'")
                params["value"]=str(int(time.time())+days*86400) if days else "0"
                if days:
                    await execute("INSERT INTO settings VALUES('leaderboard','0') ON CONFLICT(key) DO UPDATE SET value='0'")
            elif target in ("quota","submission_window_hours","max_zip_mb"):
                low = 0 if target=="quota" else 1
                high = main.cfg.max_unzipped_mb if target=="max_zip_mb" else 2**31-1
                require(body.value.isascii() and body.value.isdecimal() and low<=int(body.value)<=high,
                        f"Enter a whole number from {low} to {high}")
            elif target=="rescore":
                require(len(body.value)==64 and all(ch in "0123456789abcdef" for ch in body.value),"Enter the new SHA-256")
            elif target=="scan":
                require(body.value=="all" or body.value.isdecimal())
            elif target in ("pause","pause_queue","maintenance","reveal","backup"):
                require(body.value in ("0","1"))
                if target=="reveal" and body.value=="1":
                    end = int((await settings(c)).get("end",main.cfg.competition_end or 0))
                    require(main.cfg.enable_private_leaderboard and 0<end<=time.time(),"Competition still open")
            else:
                require(target in ("start","end","freeze") and body.value.isdecimal() and int(body.value)<2**40)
            await execute("INSERT INTO settings VALUES(:id,:value) ON CONFLICT(key) DO UPDATE SET value=excluded.value")
        elif section=="announcements":
            require(action in ("archive","publish","delete"))
            if action=="delete":
                await execute("DELETE FROM announcements WHERE id=:id")
            else:
                await execute("UPDATE announcements SET status=:status,publish_at=unixepoch(),updated_at=unixepoch() WHERE id=:id",
                              status="published" if action=="publish" else "archived")
            await execute("UPDATE meta SET value=value+1 WHERE key='announcements_version'")
        elif section=="shortlists":
            if action in ("add","remove","move"):
                require(before[0]["status"]=="draft")
                if action=="add":
                    await execute("""INSERT INTO shortlist_entries(shortlist_id,user_id,rank,score,note,added_manually)
                        SELECT :id,user_id,1+(SELECT count(*) FROM shortlist_entries WHERE shortlist_id=:id),public_score,:reason,1
                        FROM leaderboard WHERE user_id=:value AND NOT EXISTS(SELECT 1 FROM submissions WHERE user_id=:value AND held)""")
                elif action=="remove":
                    await execute("DELETE FROM shortlist_entries WHERE shortlist_id=:id AND user_id=:value")
                else:
                    uid,_,rank=body.value.partition(",")
                    require(rank.isdecimal())
                    await execute("UPDATE shortlist_entries SET rank=:rank,note=:reason WHERE shortlist_id=:id AND user_id=:uid",rank=int(rank),uid=uid)
            else:
                require(action in ("publish","unpublish"))
                await execute("UPDATE shortlists SET status=:status,published_at=unixepoch() WHERE id=:id",
                              status="published" if action=="publish" else "unpublished")
                if action=="publish":
                    await execute("""INSERT INTO notifications(user_id,kind,title,body) SELECT uid,'results','Results published',
                        'Visit Results to see your status.' FROM users WHERE status='active'""")
        if section=="cases" or body.case:
            await execute("""INSERT INTO integrity_actions(case_id,actor,action,target_user,reason)
                VALUES(:case,:actor,:action,:id,:reason)""",case=target if section=="cases" else body.case,action=action)
        await rebuild(c)
        after = await rows(c,query,id=target)
        await audit(c,user,request,action,section,target,body.reason,before,dict(rows=after,value=body.value))
    return {"ok":True}


class Announcement(BaseModel):
    id: int | None = None
    title: str = Field(min_length=1,max_length=160)
    body_md: str = Field(max_length=16000)
    level: Literal["info","warning","critical"]="info"
    audience: Literal["all","users","shortlisted"]="all"
    audience_user_ids: list[str]=[]
    status: Literal["draft","scheduled","published","archived"]="draft"
    pinned: bool=False
    publish_at: int | None=None
    expire_at: int | None=None


@router.post("/announcements")
async def announcement(body:Announcement,request:Request,user=Depends(main.identity)):
    values = body.model_dump()
    values.update(audience_user_ids=json.dumps(body.audience_user_ids),publish_at=body.publish_at or int(time.time()))
    require(not body.expire_at or body.expire_at>values["publish_at"])
    async with main.db.begin() as c:
        await c.execute(text("BEGIN IMMEDIATE"))
        before = await rows(c,"SELECT * FROM announcements WHERE id=:id",id=body.id)
        if body.id:
            require(before and body.status!="archived")
            keys = ",".join(k+"=:"+k for k in values if k!="id")
            await c.execute(text(f"UPDATE announcements SET {keys},updated_at=unixepoch() WHERE id=:id"),values)
            aid = body.id
        else:
            aid = await c.scalar(text("""INSERT INTO announcements(title,body_md,level,audience,audience_user_ids,
                status,pinned,publish_at,expire_at,created_by) VALUES(:title,:body_md,:level,:audience,:audience_user_ids,
                :status,:pinned,:publish_at,:expire_at,:actor) RETURNING id"""),dict(values,actor=user["email"]))
        await c.execute(text("UPDATE meta SET value=value+1 WHERE key='announcements_version'"))
        await audit(c,user,request,"save","announcement",aid,body.title,before,values)
    return {"id":aid}


class Shortlist(BaseModel):
    name: str = Field(min_length=1,max_length=120)
    top: int = Field(gt=0,le=10000)
    minimum: float = Field(ge=0,le=1)
    private: bool=False
    message_md: str=""


@router.post("/shortlists")
async def shortlist(body:Shortlist,request:Request,user=Depends(main.identity)):
    score = "private_score" if body.private else "public_score"
    tie = "private_f1" if body.private else "public_f1"
    async with main.db.begin() as c:
        await c.execute(text("BEGIN IMMEDIATE"))
        sid = await c.scalar(text("""INSERT INTO shortlists(name,status,rule_json,message_md,version,created_by)
            VALUES(:name,'draft',:rule,:message,1+(SELECT count(*) FROM shortlists WHERE name=:name),:actor) RETURNING id"""),
            dict(name=body.name,rule=body.model_dump_json(),message=body.message_md,actor=user["email"]))
        await c.execute(text(f"""INSERT INTO shortlist_entries(shortlist_id,user_id,rank,score)
            SELECT :id,user_id,row_number() OVER (ORDER BY score DESC,tie DESC,created_at,id),score FROM
            (SELECT s.user_id,s.id,s.created_at,e.{score} score,e.{tie} tie,
            row_number() OVER (PARTITION BY s.user_id ORDER BY e.{score} DESC,e.{tie} DESC,s.created_at,s.id) n
            FROM submissions s JOIN evaluations e ON s.id=e.submission_id JOIN users u ON u.uid=s.user_id
            WHERE s.status='COMPLETED' AND u.status='active' AND NOT u.hidden AND NOT s.invalidated
            AND NOT EXISTS (SELECT 1 FROM submissions t WHERE t.user_id=s.user_id AND t.held))
            WHERE n=1 AND score>=:minimum ORDER BY 3 LIMIT :top"""),dict(id=sid,top=body.top,minimum=body.minimum))
        await audit(c,user,request,"draft","shortlist",sid,body.name,None,body.model_dump())
    return {"id":sid}


@router.get("/shortlists/{sid}/export")
async def export_shortlist(sid:int,user=Depends(main.identity)):
    async with main.db.connect() as c:
        entries = await rows(c,"""SELECT e.rank,u.full_name,u.roll_number,u.email,e.score
            FROM shortlist_entries e JOIN users u ON e.user_id=u.uid WHERE e.shortlist_id=:id ORDER BY e.rank""",id=sid)
    return download(entries,["rank","name","roll_number","email","score"],"shortlist")
