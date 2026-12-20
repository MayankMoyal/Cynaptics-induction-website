"""Only run locally on submissions you trust. The server runs this inside Docker."""
import csv
import json
import os
import sys
from pathlib import Path
from time import perf_counter
from PIL import Image

base = Path(__file__).resolve().parent


def run():
    submission = Path(os.getenv("SUBMISSION_DIR",base/"submission")).resolve()
    root = Path(os.getenv("TEST_DATA_DIR",base/"sample_data"))
    output = Path(os.getenv("OUTPUT_DIR",base/"output"))
    output.mkdir(exist_ok=True)
    labels = json.loads(os.getenv("CLASSES",'["red","green","blue"]'))
    batch = int(os.getenv("BATCH_SIZE","16"))
    files = sorted(p for p in root.iterdir() if p.suffix.lower() in {".png",".jpg",".jpeg",".webp",".bmp"})
    if os.getenv("SMOKE_TEST") == "1":
        files = files[:5]
    if not files or batch < 1:
        raise ValueError("Empty dataset or invalid batch size")
    sys.path.insert(0,str(submission))
    start = perf_counter()
    stage = "IMPORT_ERROR"
    try:
        from predictor import Predictor
        stage = "INIT_ERROR"
        model = Predictor(str(submission/"weights"),os.getenv("DEVICE","cpu"))
        loaded = perf_counter()
        stage = "PREDICT_ERROR"
        with (output/"predictions.csv").open("w",newline="",encoding="utf8") as f:
            writer = csv.writer(f)
            writer.writerow(["image_id","predicted_label"])
            for i in range(0,len(files),batch):
                paths = files[i:i+batch]
                images = [Image.open(p).convert("RGB") for p in paths]
                result = model.predict(images)
                if not isinstance(result,list) or len(result)!=len(paths):
                    raise SystemExit("WRONG_LENGTH")
                if any(x not in labels for x in result):
                    raise SystemExit("UNKNOWN_LABEL")
                writer.writerows((p.name,x) for p,x in zip(paths,result))
        elapsed = perf_counter()-loaded
        params = None
        if os.getenv("CHECK_LOCAL") and hasattr(getattr(model,"model",None),"parameters"):
            params = sum(p.numel() for p in model.model.parameters())
        print(json.dumps(dict(load_s=loaded-start,inference_s=elapsed,images_per_s=len(files)/elapsed,parameters=params)))
    except Exception as exc:
        if isinstance(exc,MemoryError) or "out of memory" in str(exc).lower():
            stage = "OOM"
        raise SystemExit(stage) from None


if __name__ == "__main__":
    run()
