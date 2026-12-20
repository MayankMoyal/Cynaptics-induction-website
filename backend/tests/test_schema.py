from pathlib import Path
import sys
import runpy
import json
from zipfile import ZipFile

import pytest
from shared.validation import extract
from shared.fingerprint import fingerprint

template = Path(__file__).resolve().parents[2]/"starter_kit"/"submission"


@pytest.mark.skipif(sys.platform=="linux",reason="Linux CLI resource limits require a separate process")
def test_local_validator_commands(tmp_path,monkeypatch,capsys):
    archive=tmp_path/"student.zip"
    files=tmp_path/"files"
    with ZipFile(archive,"w") as z:
        for f in template.rglob("*"):
            if f.is_file():
                z.write(f,f.relative_to(template).as_posix())
    monkeypatch.setattr(sys,"argv",["inspect_zip",str(archive),str(files)])
    runpy.run_module("app.inspect_zip",run_name="__main__")
    result=json.loads(capsys.readouterr().out)
    assert len(result["zip_sha256"])==64 and result["submission_uuid"]
    monkeypatch.setattr(sys,"argv",["grams",str(files)])
    runpy.run_module("app.grams",run_name="__main__")
    grams=json.loads(capsys.readouterr().out)
    assert grams==sorted(set(grams))
    archive.write_bytes(b"not a zip")
    monkeypatch.setattr(sys,"argv",["inspect_zip",str(archive),str(tmp_path/"invalid")])
    with pytest.raises(SystemExit) as rejected:
        runpy.run_module("app.inspect_zip",run_name="__main__")
    assert rejected.value.code==1 and json.loads(capsys.readouterr().out)["error"]


@pytest.mark.parametrize("extra",["../escape.py","x/../../escape.py","C:/evil.py","/evil.py","x.exe","x.zip",None])
def test_extract(tmp_path,extra):
    archive = tmp_path/"student.zip"
    with ZipFile(archive,"w") as z:
        for f in template.rglob("*"):
            if f.is_file():
                z.write(f,"wrapper/"+f.relative_to(template).as_posix())
        z.writestr("__MACOSX/.DS_Store","x")
        if extra:
            z.writestr(extra,"pass")
    if extra:
        with pytest.raises(ValueError):
            extract(archive,tmp_path/"out")
    else:
        assert extract(archive,tmp_path/"out")[0]["framework"] == "pytorch"


def test_fingerprint(tmp_path):
    from zipfile import ZIP_DEFLATED, ZipInfo
    def identity(index, change=False):
        archive = tmp_path/f"{index}.zip"
        with ZipFile(archive,"w") as z:
            for path in sorted(template.rglob("*"),reverse=bool(index)):
                if not path.is_file():
                    continue
                item = ZipInfo(path.relative_to(template).as_posix(),(2000+index,1,1,0,0,0))
                data = path.read_bytes()
                if index and path.suffix != ".bin":
                    data = data.replace(b"\r\n",b"\n").replace(b"\n",b"\r\n")
                if change and path.suffix == ".bin":
                    data += b"x"
                z.writestr(item,data,compress_type=ZIP_DEFLATED if index else 0)
            if index:
                z.writestr("__pycache__/ignored.pyc","ignored")
        root = tmp_path/str(index)
        return fingerprint(root,extract(archive,root)[0],grams=True)
    original = identity(0)
    assert original == identity(1)
    modified = identity(2,True)
    assert modified["submission_uuid"] != original["submission_uuid"]
    assert modified["code_uuid"] == original["code_uuid"]
