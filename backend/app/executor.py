"""Dispatcher-only Docker integration. Never mount labels, secrets or the socket into jobs."""
import json
import os
import shutil
import time
import uuid
from pathlib import Path
from threading import Event

from .config import settings as cfg
from shared.fingerprint import DEFAULT_NAMESPACE


class StudentFailure(Exception):
    pass


class Cancelled(Exception):
    pass


class LocalDocker:
    def __init__(self):
        import docker
        self.client = docker.from_env(timeout=30)
        self.client.ping()

    def reap(self,active):
        for container in self.client.containers.list(all=True,filters={"label":"cynaptics.job"}):
            if container.labels.get("cynaptics.job") not in active:
                container.remove(force=True,v=True)

    def clean_owned(self,folder):
        """Remove nested student-owned files without giving the dispatcher broad filesystem access."""
        if folder.name not in {"output","smoke","environment"} or folder.is_symlink():
            raise ValueError("Invalid job directory")
        if folder.name=="environment" and (folder/"venv").exists() and (folder/"venv").stat().st_uid==os.getuid():
            # A copied cache is already dispatcher-owned.
            return
        self.client.containers.run(cfg.eval_image,
            ["python","-I","-c","import pathlib, shutil; [(shutil.rmtree(p) if not p.is_symlink() and p.is_dir() else p.unlink()) for p in pathlib.Path('/cleanup').iterdir()]"],
            user="10001:10001",network_mode="none",read_only=True,cap_drop=["ALL"],remove=True,
            security_opt=["no-new-privileges"],mem_limit="256m",pids_limit=32,
            volumes={str(folder):{"bind":"/cleanup","mode":"rw"}})

    def run(self,job,device,stage,root:Path,stop:Event):
        from docker.types import DeviceRequest, LogConfig
        gpu = device!="cpu" and stage in ("SMOKE_TEST","RUNNING")
        tensor = stage=="FINGERPRINTING"
        installing = stage=="INSTALLING"
        timeout = {"FINGERPRINTING":90,"INSTALLING":cfg.install_timeout_s,
                   "SMOKE_TEST":cfg.smoke_timeout_s,"RUNNING":cfg.run_timeout_s}[stage]
        mounts = {}
        def mount(path,target,mode="ro"):
            path = Path(path).resolve(strict=True)
            mounts[str(path)] = {"bind":target,"mode":mode}
        image = cfg.eval_image
        env = {}
        command = None
        if tensor:
            image = "cynaptics/fingerprint:cpu"
            mount(root/"files"/"weights","/weights")
            env["CYNAPTICS_NAMESPACE"]=os.getenv("CYNAPTICS_NAMESPACE",DEFAULT_NAMESPACE)
        elif installing:
            mount(root/"files"/"requirements.txt","/submission/requirements.txt")
            mount("/srv/cynaptics/wheels","/wheels")
            mount(root/"environment","/job","rw")
            command=["python","-I","/opt/install.py"]
        else:
            mount(root/"files","/submission")
            mount("/opt/cynaptics/harness.py","/job/harness.py")
            mount(root/"environment"/"venv","/job/venv")
            mount(os.getenv("TEST_DATA_DIR","/srv/data/test_images"),"/data/test")
            mount(root/("smoke" if stage=="SMOKE_TEST" else "output"),"/output","rw")
            env.update(DEVICE="cuda" if gpu else "cpu",SUBMISSION_DIR="/submission",TEST_DATA_DIR="/data/test",
                       BATCH_SIZE=str(cfg.batch_size),CLASSES=json.dumps(cfg.classes),OUTPUT_DIR="/output",
                       SMOKE_TEST="1" if stage=="SMOKE_TEST" else "0")
            command=["/job/venv/bin/python","-I","/job/harness.py"]
        limits = {}
        if os.getenv("IO_DEVICE"):
            for op in ("read","write"):
                limits["device_"+op+"_bps"]=[{"Path":os.environ["IO_DEVICE"],"Rate":int(os.getenv("IO_BPS",104857600))}]
        container = self.client.containers.create(image,command=command,volumes=mounts,
            environment=env,user="10001:10001",network_mode="none",read_only=True,
            tmpfs={"/tmp":"rw,nosuid,nodev,size=1g,mode=1777"},cap_drop=["ALL"],pids_limit=512,
            security_opt=["no-new-privileges"],mem_limit=cfg.student_memory,memswap_limit=cfg.student_memory,
            cpuset_cpus=cfg.student_cores,shm_size="2g",labels={"cynaptics.job":str(job)},
            log_config=LogConfig(type="json-file",config={"max-size":"5m","max-file":"1"}),
            device_requests=[DeviceRequest(device_ids=[device],capabilities=[["gpu"]])] if gpu else [],**limits)
        peak = 0
        try:
            start = time.monotonic()
            container.start()
            while True:
                if stop.is_set():
                    raise Cancelled()
                container.reload()
                if container.status in ("exited","dead"):
                    break
                if time.monotonic()-start>timeout:
                    if tensor:
                        return None
                    raise StudentFailure("TIMEOUT")
                if gpu:
                    import pynvml as nv
                    handle = nv.nvmlDeviceGetHandleByIndex(int(device))
                    peak = max(peak,nv.nvmlDeviceGetMemoryInfo(handle).used//1048576)
                stop.wait(.5)
            state = container.attrs["State"]
            if state.get("Error"):
                raise RuntimeError("Container failed to start")
            if tensor:
                try:
                    value = json.loads(container.logs(tail=1))["tensor_uuid"]
                    return str(uuid.UUID(value)) if value else None
                except (ValueError,KeyError,TypeError):
                    return None
            if state["ExitCode"]:
                code = container.logs(tail=1)[-80:].decode(errors="replace").strip()
                safe = {"IMPORT_ERROR","INIT_ERROR","PREDICT_ERROR","WRONG_LENGTH","UNKNOWN_LABEL","OOM"}
                if state.get("OOMKilled"):
                    code="OOM"
                raise StudentFailure(code if code in safe else ("INSTALL_ERROR" if installing else "PREDICT_ERROR"))
            return {"seconds":time.monotonic()-start,"peak_gpu_mem_mb":peak}
        finally:
            container.remove(force=True,v=True)


def executor():
    if cfg.executor_mode!="docker":
        raise RuntimeError("Only the local Docker executor is enabled")
    return LocalDocker()
