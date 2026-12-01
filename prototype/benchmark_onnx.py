"""Benchmark the exported YOLO26n-pose ONNX and compare it to PyTorch.

The NMS/end-to-end export has output shape (1, 300, 57):
  4 bbox + 1 score + 1 class + 17*(x, y, conf).

Usage:
  python -m prototype.benchmark_onnx --source prototype/data/source/squat-overhead-752.mp4
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort


def letterbox(img: np.ndarray, size: int = 640) -> np.ndarray:
    h, w = img.shape[:2]
    scale = size / max(h, w)
    nw, nh = int(round(w * scale)), int(round(h * scale))
    resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
    canvas = np.full((size, size, 3), 114, dtype=np.uint8)
    top, left = (size - nh) // 2, (size - nw) // 2
    canvas[top : top + nh, left : left + nw] = resized
    rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
    x = rgb.astype(np.float32) / 255.0
    return np.transpose(x, (2, 0, 1))[None, ...]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--onnx", default="models/yolo26n-pose.onnx")
    ap.add_argument("--pt", default="models/yolo26n-pose.pt")
    ap.add_argument("--source", default="prototype/data/source/squat-overhead-752.mp4")
    ap.add_argument("--size", type=int, default=640)
    ap.add_argument("--runs", type=int, default=30)
    args = ap.parse_args()

    sess = ort.InferenceSession(args.onnx, providers=["CPUExecutionProvider"])
    print("inputs:", [(i.name, i.shape, i.type) for i in sess.get_inputs()])
    print("outputs:", [(o.name, o.shape, o.type) for o in sess.get_outputs()])

    cap = cv2.VideoCapture(args.source)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise SystemExit(f"cannot read {args.source}")

    x = letterbox(frame, args.size)
    for _ in range(3):
        sess.run(None, {sess.get_inputs()[0].name: x})
    times = []
    for _ in range(args.runs):
        t0 = time.perf_counter()
        outs = sess.run(None, {sess.get_inputs()[0].name: x})
        times.append((time.perf_counter() - t0) * 1000)
    times = np.array(times)
    out = outs[0]
    print(f"onnx latency ms: mean={times.mean():.2f} p50={np.percentile(times,50):.2f} p95={np.percentile(times,95):.2f}")
    print(f"output shape={out.shape} max_score={float(out[..., 4].max()):.3f}")

    # Parity through Ultralytics (it applies the same letterbox/decoding).
    from ultralytics import YOLO

    pt = YOLO(args.pt).predict(frame, imgsz=args.size, verbose=False)[0]
    om = YOLO(args.onnx).predict(frame, imgsz=args.size, verbose=False)[0]
    if pt.keypoints is not None and om.keypoints is not None and len(pt.keypoints) and len(om.keypoints):
        a = pt.keypoints.xy[0].cpu().numpy()
        b = om.keypoints.xy[0].cpu().numpy()
        print(f"keypoints max_abs_diff={float(np.max(np.abs(a - b))):.2f}px")
    else:
        print("parity: one of the models found no person")


if __name__ == "__main__":
    main()
