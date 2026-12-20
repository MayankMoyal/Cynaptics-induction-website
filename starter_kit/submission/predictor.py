import json
from pathlib import Path
import torch
import numpy as np


class Predictor:
    def __init__(self, weights_dir: str, device: str):
        data = json.loads((Path(weights_dir)/"model.bin").read_text())
        self.labels = data["labels"]
        self.model = torch.nn.Sequential(torch.nn.Conv2d(3,3,1,bias=False),torch.nn.AdaptiveAvgPool2d(1))
        self.model[0].weight.data.copy_(torch.tensor(data["weights"]).reshape(3,3,1,1))
        self.model.to(device).eval()
        self.device = device

    @torch.inference_mode()
    def predict(self, images):
        pixels = np.stack([np.asarray(im.resize((32,32))) for im in images])
        inputs = torch.from_numpy(pixels).permute(0,3,1,2).float().to(self.device)
        return [self.labels[i] for i in self.model(inputs).flatten(1).argmax(1).tolist()]
