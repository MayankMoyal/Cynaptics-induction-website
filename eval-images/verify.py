"""Execute compiled operators to catch ABI and device problems before deployment."""
import sys

import cv2
import h5py
import numpy as np
import onnx
import onnxruntime
import safetensors.torch
import sklearn.metrics
import timm
import torch
import torchvision
from PIL import Image

device = sys.argv[1]
if device == "cuda" and not torch.cuda.is_available():
    raise RuntimeError("GPU unavailable in evaluation container")
pixels = np.zeros((32,32,3),dtype=np.uint8)
Image.fromarray(cv2.resize(pixels,(16,16)))
layer = torch.nn.Conv2d(3,8,3).to(device)
features = layer(torch.from_numpy(pixels).permute(2,0,1).float().unsqueeze(0).to(device))
boxes = torch.tensor([[0.,0.,2.,2.]],device=device)
if torchvision.ops.nms(boxes,torch.ones(1,device=device),.5).tolist()!=[0]:
    raise RuntimeError("torchvision NMS failed")
if features.shape!=(1,8,30,30):
    raise RuntimeError("Convolution produced unexpected shape")
print("Verified",device,torch.__version__,torchvision.__version__,torch.version.cuda)
