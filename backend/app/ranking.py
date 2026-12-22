"""Call within the transaction that changes score eligibility."""
import time

from sqlalchemy import text


async def settings(conn):
    return dict((await conn.execute(text("SELECT key,value FROM settings"))).all())


def submission_limits(state, cfg):
    """Owner overrides are persisted in settings. Environment values seed new competitions."""
    return {
        "quota": int(state.get("quota", cfg.submissions_per_window)),
        "submission_window_hours": int(state.get("submission_window_hours", cfg.submission_window_hours)),
        "max_zip_mb": min(int(state.get("max_zip_mb", cfg.max_zip_mb)), cfg.max_unzipped_mb),
    }


def leaderboard_state(state, now=None):
    """Whether students may see rankings. Off with an opening time opens by itself at that time."""
    now = time.time() if now is None else now
    opens = int(state.get("leaderboard_opens", "0") or 0)
    shown = state.get("leaderboard", "1") != "0" or 0 < opens <= now
    return {"open": shown, "opens_at": 0 if shown else opens}


async def rebuild(conn):
    state = await settings(conn)
    private = state.get("reveal")=="1"
    freeze = int(state.get("freeze","0"))
    score = "private_score" if private else "public_score"
    tie = "private_f1" if private else "public_f1"
    await conn.execute(text("DELETE FROM leaderboard"))
    await conn.execute(text(f"""INSERT INTO leaderboard(user_id,best_submission_id,public_score,private_score,tiebreak)
        SELECT user_id,id,public_score,private_score,{tie} FROM (
        SELECT s.user_id,s.id,e.public_score,e.private_score,e.{tie},
         row_number() OVER (PARTITION BY s.user_id ORDER BY e.{score} DESC,e.{tie} DESC,s.created_at,s.id) AS n
        FROM submissions s JOIN users u ON s.user_id=u.uid JOIN evaluations e ON e.submission_id=s.id
        WHERE u.status='active' AND NOT u.hidden AND NOT s.held AND NOT s.invalidated
        AND s.status='COMPLETED' AND (:freeze=0 OR s.finished_at<=:freeze)) WHERE n=1"""),{"freeze":freeze})
    await conn.execute(text("UPDATE meta SET value=value+1 WHERE key='leaderboard_version'"))


async def match(conn,a,b,severity,signals,hold):
    import json
    a,b = sorted((a,b))
    pair = dict(a=a,b=b,sev=severity,reasons=json.dumps(list(signals)),scores=json.dumps(signals))
    old = (await conn.execute(text("SELECT * FROM integrity_cases WHERE first_id=:a AND second_id=:b"),pair)).mappings().first()
    if old:
        if old.status not in ("OPEN","UNDER_REVIEW"):
            return
        severity = min((severity,old.severity),key=["HIGH","MEDIUM","LOW"].index)
        pair.update(sev=severity,reasons=json.dumps(sorted(set(json.loads(old.reason_codes))|set(signals))))
        await conn.execute(text("UPDATE integrity_cases SET reason_codes=:reasons,severity=:sev WHERE first_id=:a AND second_id=:b"),pair)
        await conn.execute(text("UPDATE integrity_case_members SET similarity_json=json_patch(coalesce(similarity_json,'{}'),:scores) WHERE case_id=:id"),dict(pair,id=old.id))
    else:
        case = await conn.scalar(text("""INSERT INTO integrity_cases(first_id,second_id,severity,reason_codes)
            VALUES(:a,:b,:sev,:reasons) RETURNING id"""),pair)
        await conn.execute(text("""INSERT INTO integrity_case_members(case_id,user_id,submission_id,is_earliest,similarity_json)
            SELECT :case,user_id,id,id=:a,:scores FROM submissions WHERE id IN (:a,:b)"""),dict(pair,case=case))
    if severity=="HIGH" and hold:
        await conn.execute(text("""UPDATE submissions SET held=1,status=CASE WHEN status='COMPLETED'
            THEN 'COMPLETED_HELD' ELSE status END WHERE id IN (:a,:b)"""),pair)
