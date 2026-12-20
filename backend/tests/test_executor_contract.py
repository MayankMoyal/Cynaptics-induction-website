"""Check the worker's container requests without a Docker daemon or GPU."""
import sys
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock
import pytest


@pytest.fixture
def execution(monkeypatch,tmp_path):
    monkeypatch.setenv("FIREBASE_PROJECT_ID","demo-cynaptics")
    monkeypatch.setenv("SUPER_ADMIN_EMAIL","owner@iiti.ac.in")
    from app import executor
    client=Mock()
    container=client.containers.create.return_value
    container.status="exited"
    container.attrs={"State":{"ExitCode":0}}
    monkeypatch.setitem(sys.modules,"docker",SimpleNamespace(from_env=Mock(return_value=client)))
    monkeypatch.setitem(sys.modules,"docker.types",SimpleNamespace(DeviceRequest=dict,LogConfig=dict))
    for folder in ("files/weights","environment/venv","output","smoke","images","wheels"):
        (tmp_path/folder).mkdir(parents=True)
    (tmp_path/"files/requirements.txt").touch()
    (tmp_path/"harness.py").touch()
    monkeypatch.setenv("TEST_DATA_DIR",str(tmp_path/"images"))
    paths={"/opt/cynaptics/harness.py":tmp_path/"harness.py","/srv/cynaptics/wheels":tmp_path/"wheels"}
    from pathlib import Path
    monkeypatch.setattr(executor,"Path",lambda p: Path(paths.get(p,p)))
    return executor.executor(),client,container


@pytest.mark.parametrize("stage,gpu,writable",[
    ("FINGERPRINTING",False,set()),("INSTALLING",False,{"/job"}),
    ("SMOKE_TEST",True,{"/output"}),("RUNNING",True,{"/output"})])
def test_stage_contract(execution,tmp_path,stage,gpu,writable):
    engine,client,container=execution
    container.logs.return_value=b'{"tensor_uuid":null}'
    engine.run(1,"0",stage,tmp_path,Event())
    opts=client.containers.create.call_args.kwargs
    assert opts["network_mode"]=="none" and opts["read_only"]
    assert opts["cap_drop"]==["ALL"] and opts["security_opt"]==["no-new-privileges"]
    assert opts["user"]=="10001:10001" and bool(opts["device_requests"])==gpu
    assert {v["bind"] for v in opts["volumes"].values() if v["mode"]=="rw"}==writable
    assert all("ground_truth" not in p and "docker.sock" not in p for p in opts["volumes"])
    assert "GROUND_TRUTH" not in opts["environment"]
    container.remove.assert_called_once_with(force=True,v=True)


@pytest.mark.parametrize("failure,code",[
    ("cancel",None),("memory","OOM"),("invalid","PREDICT_ERROR"),("timeout","TIMEOUT")])
def test_cleanup_on_failure(execution,tmp_path,monkeypatch,failure,code):
    from app import executor
    engine,_,container=execution
    stop=Event()
    if failure=="cancel":
        stop.set()
    elif failure=="timeout":
        container.status="running"
        monkeypatch.setattr(executor,"time",SimpleNamespace(monotonic=Mock(side_effect=[0,10**9])))
    else:
        container.attrs={"State":{"ExitCode":1,"OOMKilled":failure=="memory"}}
        container.logs.return_value=b"untrusted output"
    with pytest.raises(executor.Cancelled if code is None else executor.StudentFailure) as err:
        engine.run(1,"cpu","RUNNING",tmp_path,stop)
    if code:
        assert str(err.value)==code
    container.remove.assert_called_once_with(force=True,v=True)
