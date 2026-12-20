"""Rescore stored vectors only against a corrected copy with the same IDs."""
import hashlib
import json
import os
from pathlib import Path
import numpy as np
from sqlalchemy import text

from .metrics import metrics,read_labels
from ..ranking import rebuild


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file,"sha256").hexdigest()


def dataset(cfg,path):
    values=read_labels(path,"label",cfg.classes)
    keys=sorted(values)
    signature=hashlib.sha256(json.dumps([keys,cfg.classes]).encode()).hexdigest()
    return values,keys,signature


def calculate(cfg,path,signature,checksum,ids,base):
    if digest(path)!=checksum:
        raise ValueError("Ground truth checksum differs")
    values,keys,current=dataset(cfg,path)
    if signature!=current:
        raise ValueError("Ground truth ID set or class order changed")
    y=np.array([values[k] for k in keys],dtype=np.uint8)
    split=np.ones(len(y),dtype=bool)
    if cfg.enable_private_leaderboard:
        order=sorted(range(len(keys)),key=lambda i:hashlib.sha256((cfg.split_seed+"\0"+keys[i]).encode()).digest())
        split[order[:len(y)//2]]=False
    result=[]
    for sid in ids:
        p=np.load(base/"predictions"/f"{sid}.npy",allow_pickle=False)
        public=metrics(y[split],p[split],cfg.classes)
        private=metrics(y[~split],p[~split],cfg.classes) if (~split).any() else public
        result.append(dict(id=sid,a=json.dumps(public),b=json.dumps(private),pub=public[cfg.primary_metric],
            priv=private[cfg.primary_metric],f1=public["macro_f1"],pf1=private["macro_f1"]))
    return result


async def refresh(db,cfg,base):
    import asyncio
    path=Path(os.getenv("GROUND_TRUTH","/srv/data/ground_truth.csv"))
    checksum=await asyncio.to_thread(digest,path)
    _,_,signature=await asyncio.to_thread(dataset,cfg,path)
    async with db.begin() as c:
        for key,value in [("dataset_sha256",checksum),("dataset_ids",signature)]:
            await c.execute(text("INSERT OR IGNORE INTO meta VALUES(:key,:value)"),dict(key=key,value=value))
        old=await c.scalar(text("SELECT value FROM meta WHERE key='dataset_sha256'"))
        saved=await c.scalar(text("SELECT value FROM meta WHERE key='dataset_ids'"))
        request=await c.scalar(text("SELECT value FROM settings WHERE key='rescore'"))
        ids=list(await c.scalars(text("SELECT submission_id FROM evaluations")))
    if not request:
        return old==checksum and saved==signature
    try:
        result=await asyncio.to_thread(calculate,cfg,path,saved,request,ids,base)
    except ValueError as exc:
        async with db.begin() as c:
            await c.execute(text("INSERT OR REPLACE INTO meta VALUES('rescore_error',:error)"),dict(error=str(exc)))
            await c.execute(text("DELETE FROM settings WHERE key='rescore' AND value=:request"),dict(request=request))
        return False
    async with db.begin() as c:
        if result:
            await c.execute(text("""UPDATE evaluations SET public_report=:a,private_report=:b,public_score=:pub,
                private_score=:priv,public_f1=:f1,private_f1=:pf1 WHERE submission_id=:id"""),result)
        await c.execute(text("UPDATE meta SET value=:value WHERE key='dataset_sha256'"),dict(value=checksum))
        await c.execute(text("DELETE FROM settings WHERE key='rescore'"))
        await c.execute(text("DELETE FROM meta WHERE key='rescore_error'"))
        await rebuild(c)
    for row in result:
        report=base/"reports"/str(row["id"])/"report.json"
        report.write_text(json.dumps(dict(public=json.loads(row["a"]),private=json.loads(row["b"]))))
    return True
