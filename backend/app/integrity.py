"""Recheck archived fingerprints without reopening previously adjudicated pairs."""
from itertools import combinations
from sqlalchemy import text
from .ranking import match,rebuild


async def rescan(db,cfg,baseline):
    async with db.connect() as c:
        requested=await c.scalar(text("SELECT value FROM settings WHERE key='scan'"))
        if not requested or requested=="0":
            return
        records=(await c.execute(text("SELECT * FROM submissions WHERE NOT baseline ORDER BY id"))).mappings().all()
        common=set(await c.scalars(text("SELECT tensor_uuid FROM submissions WHERE baseline AND tensor_uuid IS NOT NULL")))
        grams={}
        for sid,gram in await c.execute(text("SELECT * FROM code_kgrams")):
            grams.setdefault(sid,set()).add(gram)
    for a,b in combinations(records,2):
        if a.user_id==b.user_id or (requested!="all" and requested not in (str(a.id),str(b.id))):
            continue
        signals={key:a[key] for key in ("submission_uuid","weights_uuid","code_uuid","tensor_uuid")
                 if a[key] and a[key]==b[key] and a[key]!=baseline.get(key) and a[key] not in common}
        x,y=grams.get(a.id,set()),grams.get(b.id,set())
        sim=len(x&y)/len(x|y) if x and y else 0
        severity="HIGH" if signals else "MEDIUM" if sim>=cfg.sim_high else "LOW"
        if sim>=cfg.sim_low:
            signals["code"]=sim
        if signals:
            async with db.begin() as c:
                await c.execute(text("BEGIN IMMEDIATE"))
                await match(c,a.id,b.id,severity,signals,cfg.hold_flagged_from_leaderboard)
                if severity=="HIGH":
                    await rebuild(c)
    async with db.begin() as c:
        await c.execute(text("DELETE FROM settings WHERE key='scan' AND value=:request"),dict(request=requested))
