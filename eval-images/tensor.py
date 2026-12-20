"""CPU sandbox only. Failure to read a model is not a submission error."""
import hashlib
import json
import os
from pathlib import Path
import uuid
import zipfile

import numpy as np


def arrays(path):
    if path.suffix==".safetensors":
        from safetensors.numpy import load_file
        yield from load_file(path).values()
    elif path.suffix==".onnx":
        import onnx
        model = onnx.load(path,load_external_data=False)
        for item in model.graph.initializer:
            if item.data_location==onnx.TensorProto.EXTERNAL:
                raise ValueError("External initializer")
            yield onnx.numpy_helper.to_array(item)
    elif path.suffix in {".keras",".h5"}:
        import h5py
        if path.suffix==".keras":
            with zipfile.ZipFile(path) as z:
                with z.open("model.weights.h5") as source:
                    yield from hdf(source,h5py)
        else:
            yield from hdf(path,h5py)
    else:
        import torch
        state = torch.load(path,map_location="cpu",weights_only=True)
        for key in ("state_dict","model_state_dict","model"):
            if isinstance(state,dict) and isinstance(state.get(key),dict):
                state = state[key]
                break
        for value in state.values():
            if torch.is_tensor(value):
                yield value.detach().float().numpy()


def hdf(path,h5py):
    with h5py.File(path,"r") as f:
        names = []
        f.visit(names.append)
        for name in names:
            if isinstance(f[name],h5py.Dataset):
                yield f[name][()]


def tensor_id():
    values = []
    for path in sorted(Path("/weights").rglob("*")):
        if path.suffix not in {".pt",".pth",".bin",".ckpt",".h5",".keras",".safetensors",".onnx"}:
            continue
        for array in arrays(path):
            arr = np.asarray(array,dtype="<f2",order="C")
            values.append((arr.shape,arr.tobytes()))
    if not values:
        return None
    digest = hashlib.sha256()
    for shape,data in sorted(values):
        digest.update(json.dumps(shape).encode()+b"\\0")
        digest.update(data)
    return str(uuid.uuid5(uuid.UUID(os.environ["CYNAPTICS_NAMESPACE"]),digest.hexdigest()))


try:
    result = tensor_id()
except Exception:
    result = None
print(json.dumps({"tensor_uuid":result}))
