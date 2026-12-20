import numpy as np
import pytest
from app.evaluator.metrics import agreement, metrics, vectors


def test_scoring_and_validation(tmp_path):
    truth = tmp_path/"truth.csv"
    out = tmp_path/"predictions.csv"
    truth.write_text("image_id,label\n1,a\n2,b\n3,b\n4,a\n")
    header = "image_id,predicted_label\n"
    out.write_text(header+"3,a\n2,b\n4,a\n1,a\n")
    labels = ["a","b"]
    y,p,split = vectors(truth,out,labels,"seed",True)
    assert split.sum()==2
    assert p.dtype==np.uint8
    result = metrics(y,p,labels)
    assert result["accuracy"]==.75
    assert result["confusion"]==[[2,0],[1,1]]
    assert result["macro_f1"]==pytest.approx((.8+2/3)/2)
    assert agreement(y,p,p)==(1,1)
    assert agreement(y,y,y)==(1,0)
    for text in ("1,a","1,a\n1,b","1,z","1,a\n2,b\n3,b\n5,a"):
        out.write_text(header+text)
        with pytest.raises(ValueError):
            vectors(truth,out,labels,"seed",True)


def test_scoring_boundary_conditions(tmp_path):
    truth = tmp_path/"labels.csv"
    out = tmp_path/"predictions.csv"
    truth.write_text("image_id,label\n1,a\n")
    labels = ["a","b"]
    for content, error in [("image_id,label\n1,a\n","header"),
                           ("image_id,predicted_label\n","Empty CSV"),
                           ("image_id,predicted_label\n1,a\n","single example")]:
        out.write_text(content)
        with pytest.raises(ValueError,match=error):
            vectors(truth,out,labels,"seed",True)
    with pytest.raises(ValueError,match="distinct labels"):
        vectors(truth,out,["a","a"],"seed",False)
    y,p,split = vectors(truth,out,labels,"seed",False)
    assert split.all() and metrics(y,p,labels)["accuracy"]==1
    with pytest.raises(ValueError,match="Inconsistent"):
        metrics(y,p[:0],labels)
    with pytest.raises(ValueError,match="Inconsistent"):
        agreement(y,p,p[:0])


def test_score_invalid_predictions_and_agreement(tmp_path,monkeypatch):
    monkeypatch.setenv("FIREBASE_PROJECT_ID","demo-cynaptics")
    monkeypatch.setenv("SUPER_ADMIN_EMAIL","owner@iiti.ac.in")
    from app.evaluator import worker
    monkeypatch.setattr(worker,"base",tmp_path)
    monkeypatch.setattr(worker.cfg,"classes",["a","b"])
    truth=tmp_path/"truth.csv"
    truth.write_text("image_id,label\n1,a\n2,b\n")
    monkeypatch.setenv("GROUND_TRUTH",str(truth))
    job=dict(upload="fixture",submission_id=1,runtime='{"RUNNING":{"peak_gpu_mem_mb":0}}')
    out=tmp_path/"scratch/fixture/output/predictions.csv"
    assert worker.score(job,[]) is None
    out.parent.mkdir(parents=True)
    out.write_text("image_id,predicted_label\n1,b\n")
    assert worker.score(job,[]) is None
    out.write_text("image_id,predicted_label\n1,b\n2,a\n")
    result,hits=worker.score(job,[])
    assert not hits and result["pub"]==result["priv"]==0
    job["submission_id"]=2
    _,hits=worker.score(job,[1])
    assert hits==[(1,{"prediction_agreement":1.0,"wrong_agreement":1.0})]
