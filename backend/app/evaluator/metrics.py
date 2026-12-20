"""Trusted scoring. No imports from submissions or model files."""
import csv
import hashlib
from pathlib import Path
import numpy as np


def read_labels(path: Path, column: str, classes: list[str]) -> dict[str,int]:
    mapping = {label:i for i,label in enumerate(classes)}
    if not 1 < len(mapping) <= 256 or len(mapping)!=len(classes):
        raise ValueError("Expected 2 to 256 distinct labels")
    rows = {}
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader = csv.reader(f,strict=True)
        if next(reader,None)!=["image_id",column]:
            raise ValueError("Incorrect CSV header")
        for key,label in reader:
            if not key or key in rows or label not in mapping:
                raise ValueError("Invalid ID or class")
            rows[key] = mapping[label]
    if not rows:
        raise ValueError("Empty CSV")
    return rows


def vectors(truth: Path, submissions: Path, classes: list[str], seed: str, private: bool):
    labels = read_labels(truth,"label",classes)
    pred = read_labels(submissions,"predicted_label",classes)
    if labels.keys()!=pred.keys():
        raise ValueError("Missing or extra predictions")
    keys = sorted(labels)
    ordered = sorted(range(len(keys)),key=lambda i:hashlib.sha256((seed+"\0"+keys[i]).encode()).digest())
    split = np.ones(len(keys),dtype=bool)
    if private:
        if len(keys)<2:
            raise ValueError("Cannot split a single example")
        split[ordered[:len(keys)//2]] = False
    return (np.array([labels[k] for k in keys],dtype=np.uint8),
            np.array([pred[k] for k in keys],dtype=np.uint8),split)


def ratio(a,b):
    return np.divide(a,b,out=np.zeros_like(a,dtype=float),where=b!=0)


def metrics(y,p,classes):
    if not len(y) or y.shape!=p.shape:
        raise ValueError("Inconsistent vectors")
    matrix = np.zeros((len(classes),len(classes)),dtype=np.int64)
    np.add.at(matrix,(y,p),1)
    counts = matrix.sum(axis=1)
    correct = matrix.diagonal()
    precision = ratio(correct,matrix.sum(axis=0))
    recall = ratio(correct,counts)
    f1 = ratio(2*precision*recall,precision+recall)
    return dict(accuracy=float(correct.sum()/len(y)),macro_f1=float(f1.mean()),
                weighted_f1=float(f1@counts/len(y)),confusion=matrix.tolist(),
                per_class={label:dict(precision=float(precision[i]),recall=float(recall[i]),
                                      f1=float(f1[i]),support=int(counts[i])) for i,label in enumerate(classes)})


def agreement(y,a,b):
    if not len(y) or not y.shape==a.shape==b.shape:
        raise ValueError("Inconsistent vectors")
    either_wrong = (a!=y)|(b!=y)
    identical = a==b
    return float(identical.mean()),float(identical[either_wrong].mean()) if either_wrong.any() else 0.0
