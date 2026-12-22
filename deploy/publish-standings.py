"""Optional one-shot public snapshot. Run on the host from a minute timer."""
import base64
import json
import os
import sqlite3
import time
from urllib.request import Request,urlopen
from urllib.error import HTTPError

def snapshot(db):
    with sqlite3.connect("file:"+db+"?mode=ro",uri=True) as c:
        c.row_factory=sqlite3.Row
        c.execute("BEGIN")
        state=dict(c.execute("SELECT key,value FROM settings").fetchall())
        opens=int(state.get("leaderboard_opens","0") or 0)
        if state.get("leaderboard","1")=="0" and not 0<opens<=time.time():
            # Same rule as the API: nothing is published while owners keep the leaderboard closed.
            return []
        private=state.get("reveal")=="1"
        score="private_score" if private else "public_score"
        return [dict(r,rank=i) for i,r in enumerate(c.execute(f"""SELECT u.display_name,l.{score} score,
            l.tiebreak macro_f1,s.created_at FROM leaderboard l JOIN users u ON l.user_id=u.uid
            JOIN submissions s ON l.best_submission_id=s.id WHERE NOT l.hidden AND NOT u.hidden
            AND u.status='active' AND NOT s.held AND NOT s.invalidated ORDER BY score DESC,macro_f1 DESC,s.created_at,s.id"""),1)]


if __name__=="__main__":
    body=json.dumps(snapshot(os.getenv("DATABASE_PATH","/srv/cynaptics/data/app.db")),separators=(",",":")).encode()
    url="https://api.github.com/repos/"+os.environ["PAGES_REPO"]+"/contents/leaderboard.json"
    headers={"Authorization":"Bearer "+os.environ["PAGES_TOKEN"],"Accept":"application/vnd.github+json"}
    payload={"message":"Refresh public competition standings","content":base64.b64encode(body).decode()}
    try:
        with urlopen(Request(url,headers=headers),timeout=15) as response:
            old=json.load(response)
        if base64.b64decode(old["content"])==body:
            raise SystemExit(0)
        payload["sha"]=old["sha"]
    except HTTPError as exc:
        if exc.code!=404:
            raise
    with urlopen(Request(url,headers=headers,method="PUT",data=json.dumps(payload).encode()),timeout=15) as response:
        print(response.status)
