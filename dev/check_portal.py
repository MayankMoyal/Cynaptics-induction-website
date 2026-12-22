"""Exercise the supplied portal's API contracts against a disposable database."""
import io
import json
import os
import tempfile
import time
from zipfile import ZipFile
from pathlib import Path
import re
import sqlite3
from contextlib import closing
import local
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

portal = local.SOURCE / "frontend"


def check():
    with tempfile.TemporaryDirectory(dir=local.RUNTIME / "tmp") as folder:
        root = Path(folder)
        (root/"data").mkdir()
        os.environ.update(COMPETITION_START="0", COMPETITION_END="0",
                          DATABASE_PATH=str(root/"data/app.db"), RATE_LIMIT_DB=str(root/"data/limits.db"),
                          SCRATCH_DIR=str(root/"scratch"), FRONTEND_ORIGIN="http://127.0.0.1:5173")
        command.upgrade(Config(str(local.BACKEND / "alembic.ini")), "head")
        from app.main import app
        from portal_server import attach
        attach(app,local.SOURCE,root,8000)
        with TestClient(app,client=("127.0.0.1",50100)) as client:
            operations={(method.upper(),path) for path,methods in app.openapi()["paths"].items()
                        for method in methods if path.startswith("/api/v1/")}
            passed=set()
            def record(response):
                if response.is_success:
                    for method,path in operations:
                        if method==response.request.method and re.fullmatch(re.sub(r"\{[^}]+\}", "[^/]+", path),response.request.url.path):
                            passed.add((method,path))
                            break
            client.event_hooks["response"].append(record)
            for method,path in sorted(operations):
                if path.endswith(("/sdk/start","/sdk/exchange","/sdk/refresh")):
                    # Pairing is initiated before a student owns a credential.
                    if not path.endswith("/start"):
                        assert client.post(path,json={"secret":"x"*40}).status_code==401
                elif path.endswith(("/healthz","/readyz")):
                    assert client.get(path).json()=={"ok":True}
                elif (method,path)==("GET","/api/v1/competition/stats"):
                    stats=client.get(path)
                    assert stats.status_code==200 and stats.json()["ranked_students"]==0
                else:
                    target=re.sub(r"\{[^}]+\}", "1", path)
                    assert client.request(method,target,json={}).status_code==401,(method,path)
            assert "local-testing" in client.get("/").text
            assert client.post("/local/login/owner").status_code in (404,405)
            assert client.post("/local/login",json={"email":"owner@iiti.ac.in"}).status_code==403
            tokens={name:client.post("/local/login",json={"email":name.upper()+"@iiti.ac.in"},headers={"origin":"http://127.0.0.1:8000",
                      "x-local-login":"1"}).json()["token"] for name in ("student","admin","owner")}
            def call(path, role="student", method="GET", expected=200, **kwargs):
                headers={"Authorization":"Bearer "+tokens[role]} if role else {}
                response=client.request(method,"/api/v1/"+path,headers=headers,**kwargs)
                assert response.status_code==expected,(path,response.status_code,response.text[:300])
                return response.json()

            call("me",None,expected=401)
            for name,role in (("owner","super_admin"),("admin","admin"),("student","student")):
                assert call("me",name)["role"]==role
            call("admin/overview",expected=404)
            assert call("admin/admins","owner")=={"locked":"owner@iiti.ac.in","admins":["admin@iiti.ac.in"],
                                                  "owners":[],"manage_owners":True}
            change=dict(email="committee@iiti.ac.in",reason="Contract check only",confirmation="committee@iiti.ac.in")
            call("admin/admins","admin","PUT",403,json=change)
            call("admin/admins","owner","PUT",400,json=dict(change,confirmation="wrong"))
            for method in ("PUT","DELETE"):
                call("admin/admins","owner",method,json=change)
                call("admin/admins","owner",method,409,json=change)
            owner=dict(change,role="owner")
            call("admin/admins","owner","PUT",json=owner)
            assert call("admin/admins","owner")["owners"]==["committee@iiti.ac.in"]
            call("admin/admins","owner","DELETE",json=owner)
            assert call("admin/admins","owner")["owners"]==[]
            print("Login contract, role boundaries and owner grants OK")
            sections=(portal/"console/admin/lib.ts").read_text(encoding="utf8").split("const SECTIONS = [")[1].split("]")[0]
            for section in re.findall("'([a-z]+)'",sections):
                assert isinstance(call("admin/data/"+section,"admin"),list)
            call("admin/overview","admin")
            print("Admin overview and data sections OK")
            def setting(value):
                call("admin/action/settings/pause_queue/set","admin","POST",
                     json=dict(reason="Testing the queue",confirmation="pause_queue",value=value))
            setting("1")
            call("admin/announcements","admin","POST",json=dict(title="Test",body_md="Hello",status="published"))
            assert call("announcements")[0]["title"]=="Test"
            notice=call("announcements")[0]
            call(f"announcements/{notice['id']}/read",method="POST")
            assert call("announcements")[0]["read_at"]
            call("uploads/init",method="POST",expected=403,json={"size_bytes":100})
            call("sdk/dataset",expected=403)
            call("me",method="PATCH",json=dict(display_name="Tester",full_name="Test User",
                                                roll_number="TEST001"))
            mentors="student_email,roll_number,mentor_name,mentor_phone,mentor_email\n,test001,Asha Rao,+91 98765 43210,asha@iiti.ac.in\n"
            call("admin/mentors/import","student","POST",404,json=dict(csv=mentors,reason="Mentor list check"))
            assert call("admin/mentors/import","admin","POST",json=dict(csv=mentors,reason="Mentor list check"))=={"imported":1,"unmatched":[]}
            assert call("me")["mentor"]=={"name":"Asha Rao","email":"asha@iiti.ac.in","phone":"+91 98765 43210"}
            assert call("admin/mentors/summary","admin")=={"assigned":1,"waiting":0,"without":0}
            call("admin/mentors/user/local-student","admin","PUT",json=dict(name="Ravi Kumar",phone="9876543210"))
            assert call("admin/mentors/user/local-student","admin")["name"]=="Ravi Kumar"
            assert call("me")["mentor"]["phone"]=="9876543210"
            call("admin/mentors/user/local-student","admin","DELETE")
            assert call("me")["mentor"] is None
            call("admin/mentors/user/local-student","admin","PUT",json=dict(name="Asha Rao",email="asha@iiti.ac.in"))
            print("Mentor import, single assignment and student view OK")
            from sdk_contract import check_sdk
            check_sdk(call,client,root)
            for name,roll in [("tester","TEST002"),("Other","TEST001")]:
                call("me","admin","PATCH",409,json=dict(display_name=name,full_name="Other User",roll_number=roll))
            call("me","admin","PATCH",json=dict(display_name="Other",full_name="Other User",roll_number="TEST002"))
            for path in ("competition","quota","leaderboard","leaderboard/me","me/status","submissions"):
                call(path)
            competition,quota=call("competition"),call("quota")
            assert call("competition/stats",None)=={
                "end":competition["end"],"ranked_students":0,"max_zip_mb":competition["max_zip_mb"],
                "limit":quota["limit"],"hours":quota["hours"],"portal":None,
                "leaderboard":{"open":True,"opens_at":0}}
            def set_limit(key,value,role="owner",expected=200):
                call(f"admin/action/settings/{key}/set",role,"POST",expected,
                     json=dict(value=str(value),confirmation=key,reason="Check live submission rules"))
            for key,value in (("quota",5),("submission_window_hours",12),("max_zip_mb",400)):
                set_limit(key,value,"admin",403)
                set_limit(key,value)
                assert call("competition")[key]==value
            assert call("quota")=={"remaining":5,"hours":12,"limit":5}
            stats=call("competition/stats",None)
            assert (stats["limit"],stats["hours"],stats["max_zip_mb"])==(5,12,400)
            for key,value in (("quota",-1),("submission_window_hours",0),("max_zip_mb",0),
                              ("max_zip_mb",competition["max_unzipped_mb"]+1),("quota","1.5")):
                set_limit(key,value,expected=422)
            pending=call("uploads/init",method="POST",json={"size_bytes":400*1024**2})
            set_limit("max_zip_mb",1)
            call("uploads/init",method="POST",expected=422,json={"size_bytes":1024**2+1})
            call("uploads/"+pending["id"]+"/complete",method="POST",expected=422)
            for key in ("quota","submission_window_hours","max_zip_mb"):
                set_limit(key,competition[key])
            buf=io.BytesIO()
            with ZipFile(portal/"public/starter_kit.zip") as kit,ZipFile(buf,"w") as submission:
                for path in kit.namelist():
                    if path.startswith("submission/") and not path.endswith("/"):
                        submission.writestr(path,kit.read(path))
            data=buf.getvalue()
            upload=call("uploads/init",method="POST",json={"size_bytes":len(data)})
            url="uploads/"+upload["id"]
            assert call(url)["received"]==[]
            call(url,"admin",expected=404)
            size=upload["chunk_size"]
            call(url+"/complete",method="POST",expected=409)
            call(url+"/chunks/0","admin","PUT",404,content=data)
            for index,chunk,status in [(-1,data,409),(1,data,409),(0,data[:-1],400),(0,data+b"x",413)]:
                call(url+f"/chunks/{index}",method="PUT",expected=status,content=chunk)
            for i,start in enumerate(range(0,len(data),size)):
                call(url+"/chunks/"+str(i),method="PUT",content=data[start:start+size])
            result=call(url+"/complete",method="POST",expected=202)
            assert call(url+"/complete",method="POST",expected=202)["id"]==result["id"]
            call(url+"/chunks/0",method="PUT",expected=409,content=data)
            assert call("me/status")["id"]==call("submissions")[0]["id"]==result["id"]
            assert call("admin/data/queue","admin")[0]["status"]=="QUEUED"
            assert call("submissions/"+str(result["id"])+"/report")["status"]=="QUEUED"
            assert call("quota")["remaining"]==2
            set_limit("quota",1)
            assert call("quota")["remaining"]==0
            set_limit("quota",3)
            print("Starter kit ZIP accepted, visible in student history and admin queue")
            setting("0")
            for _ in range(60):
                if call("me/status") is None and not (root/"scratch"/upload["id"]).exists():
                    break
                time.sleep(.3)
            row=call("submissions")[0]
            assert row["status"]=="COMPLETED",row
            assert not (root/"scratch"/upload["id"]).exists()
            assert call("leaderboard/me")["score"]==row["public_score"]
            assert call("competition/stats",None)["ranked_students"]==len(call("leaderboard"))==1
            set_limit("leaderboard",0,"admin",403)
            set_limit("leaderboard_opens",2)
            closed=call("competition")["leaderboard"]
            assert not closed["open"] and closed["opens_at"]>time.time()+86400
            assert call("leaderboard")==[] and call("leaderboard/me") is None
            assert len(call("leaderboard","admin"))==1
            set_limit("leaderboard",1)
            assert call("competition")["leaderboard"]=={"open":True,"opens_at":0} and call("leaderboard/me")["rank"]==1
            print("Leaderboard switch hides rankings from students only")
            assert call("admin/data/submissions","admin")[0]["public_score"]==row["public_score"]
            shortlist=call("admin/shortlists","admin","POST",json=dict(name="Interview",top=1,minimum=0,private=False))
            sid=str(shortlist["id"])
            call("admin/action/shortlists/"+sid+"/publish","admin","POST",
                 json=dict(reason="Local shortlist check",confirmation=sid))
            assert call("results")[0]["selected"]
            export=client.get(f"/api/v1/admin/shortlists/{sid}/export",
                              headers={"Authorization":"Bearer "+tokens["admin"]})
            assert export.status_code==200 and "TEST001" in export.text and "Test User" in export.text
            submission=result["id"]
            assert call(f"submissions/{submission}")["status"]=="COMPLETED"
            assert call(f"submissions/{submission}/logs")["stage"]=="COMPLETED"
            for suffix in ("","/logs","/report"):
                call(f"submissions/{submission}{suffix}","admin",expected=404)
            with closing(sqlite3.connect(root/"data/app.db")) as db, db:
                case=db.execute("INSERT INTO integrity_cases(severity) VALUES('HIGH')").lastrowid
                db.execute("INSERT INTO integrity_case_members(case_id,user_id,submission_id) VALUES(?,?,?)",
                           (case,"local-student",submission))
            folder=root/"quarantine"/str(case)
            folder.mkdir(parents=True,exist_ok=True)
            with ZipFile(folder/f"{submission}.zip","w") as evidence:
                evidence.writestr("demo.py","# test fixture")
                evidence.writestr("weights.bin","ignore")
            call(f"admin/cases/{case}/evidence",expected=404)
            assert call(f"admin/cases/{case}/evidence","admin")==[{"id":submission,"files":{"demo.py":"# test fixture"}}]
            call("admin/action/users/local-student/message","admin","POST",
                 json=dict(value="Test message",confirmation="local-student",reason="Local notification check"))
            note=call("notifications")[0]
            call("notifications/"+str(note["id"])+"/read",method="POST")
            assert call("notifications")[0]["read_at"]
            assert any(u["role"]=="super_admin" for u in call("admin/data/users","owner"))
            call("admin/admins","admin",expected=404)
            for path in ("users","audit"):
                assert "owner" not in json.dumps(call("admin/data/"+path,"admin")).lower()
                assert "owner" not in client.get("/api/v1/admin/data/"+path+"?export=true",headers={"Authorization":"Bearer "+tokens["admin"]}).text.lower()
            assert call("submissions/1/report")["report"]["macro_f1"]==row["public_f1"]
            print("Simulation, scoring, leaderboard, report and scratch cleanup OK")
            def action(section,target,verb,value="",expected=200):
                call(f"admin/action/{section}/{target}/{verb}","admin","POST",expected,
                     json=dict(value=value,confirmation=str(target),reason="Admin regression check"))
            action("users","local-owner","ban",expected=422)
            action("users","local-student","hide")
            assert not call("leaderboard")
            assert call("competition/stats",None)["ranked_students"]==0
            action("users","local-student","unhide")
            assert call("leaderboard/me")["rank"]==1
            action("users","local-student","ban")
            call("me",expected=403)
            action("users","local-student","reinstate")
            assert call("me")["status"]=="active"
            action("users","local-student","grant","2")
            assert call("quota")["remaining"]==4
            assert call("competition/stats",None)["limit"]==quota["limit"]
            action("submissions",submission,"refund")
            assert call("quota")["remaining"]==5
            action("cases",case,"assign","admin@iiti.ac.in")
            action("cases",case,"dismiss")
            assert call("admin/data/cases","admin")[0]["status"]=="DISMISSED"
            action("shortlists",sid,"unpublish")
            assert not call("results")
            action("announcements",notice["id"],"archive")
            assert not call("announcements")
            action("settings","reveal","set","1",422)
            action("settings","pause","set","1")
            assert call("competition")["paused"]
            call("uploads/init",method="POST",expected=403,json={"size_bytes":123})
            action("settings","pause","set","0")
            action("settings","freeze","set","1")
            assert not call("leaderboard")
            action("settings","freeze","set","0")
            assert call("leaderboard/me")["rank"]==1
            from sdk_contract import check_recovery
            check_recovery(call,client,root,data)
            action("submissions",call("submissions")[0]["id"],"invalidate")
            action("settings","end","set",str(int(time.time())-10))
            assert 0 < call("competition/stats",None)["end"] < time.time()
            call("uploads/init",method="POST",expected=403,json={"size_bytes":123})
            action("settings","reveal","set","1")
            assert "private" in call(f"submissions/{submission}/report")
            action("submissions",submission,"invalidate")
            assert not call("leaderboard")
            action("submissions",submission,"reinstate")
            assert call("leaderboard/me")["rank"]==1
            action("users","local-student","name","  Renamed  ")
            assert call("me")["display_name"]=="Renamed"
            action("users","local-student","name","other",409)
            assert call("me")["display_name"]=="Renamed"
            action("users","local-student","note","Profile checked")
            action("users","local-student","reset")
            action("announcements",notice["id"],"publish")
            action("announcements",notice["id"],"delete")
            assert not call("announcements")
            call("admin/data/unknown","admin",expected=404)
            call("admin/cases/999/evidence","admin",expected=404)
            action("users","missing","ban",expected=404)
            assert operations==passed,sorted(operations-passed)
            print(f"{len(passed)}/{len(operations)} API operations returned success, protected routes reject missing auth")
            (local.RUNTIME/"checked-routes.txt").write_text(
                "\n".join(f"{verb} {path}" for verb,path in sorted(passed)),encoding="utf8")
            schema=client.get("/openapi.json")
            schema.raise_for_status()
            (local.RUNTIME/"fastapi-openapi.json").write_text(
                json.dumps(schema.json(),indent=2),encoding="utf8")


if __name__=="__main__":
    check()
