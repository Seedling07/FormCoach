"""Convert FormCoach keypoint annotations to Ultralytics YOLO-pose labels.

Annotation JSON schema (one file per clip):
{
  "clip_id": "S01_standard_t1",
  "width": 1280,
  "height": 720,
  "frames": [
    {
      "frame": 0,
      "bbox": [x1, y1, x2, y2],          # optional; derive from keypoints if absent
      "keypoints": [[x, y, v], ...17]    # pixel coords, v in {0,1,2}
    }
  ]
}

Output:
  labels/train/<clip>.txt, labels/val/<clip>.txt
  data.yaml, manifest.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path

import numpy as np

FLIP_IDX = [0, 2, 1, 4, 3, 6, 5, 8, 7, 10, 9, 12, 11, 14, 13, 16, 15]


def derive_bbox(keypoints: np.ndarray, width: int, height: int, margin: float = 0.08) -> list[float]:
    visible = keypoints[:, 2] > 0
    if not visible.any():
        return [0.0, 0.0, float(width), float(height)]
    xs = keypoints[visible, 0]
    ys = keypoints[visible, 1]
    mx, my = margin * width, margin * height
    return [
        max(0.0, float(xs.min() - mx)),
        max(0.0, float(ys.min() - my)),
        min(float(width), float(xs.max() + mx)),
        min(float(height), float(ys.max() + my)),
    ]


def frame_to_label(frame: dict, width: int, height: int) -> str:
    kps = np.asarray(frame["keypoints"], dtype=float)
    if kps.shape != (17, 3):
        raise ValueError(f"keypoints must be 17x3, got {kps.shape}")
    bbox = frame.get("bbox") or derive_bbox(kps, width, height)
    x1, y1, x2, y2 = [float(v) for v in bbox]
    bw, bh = max(1e-6, x2 - x1), max(1e-6, y2 - y1)
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    parts = [0, cx / width, cy / height, bw / width, bh / height]
    for x, y, v in kps:
        parts += [float(x) / width, float(y) / height, int(v)]
    return " ".join(f"{p:.6f}" if isinstance(p, float) else str(p) for p in parts)


def convert_clip(annotation: dict, out: Path, split: str) -> int:
    width, height = int(annotation["width"]), int(annotation["height"])
    lines = [frame_to_label(f, width, height) for f in annotation["frames"]]
    target = out / "labels" / split
    target.mkdir(parents=True, exist_ok=True)
    (target / f"{annotation['clip_id']}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="folder with annotation .json files")
    ap.add_argument("--out", required=True, help="YOLO dataset root")
    ap.add_argument("--val-ratio", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    src, out = Path(args.src), Path(args.out)
    files = sorted(src.glob("*.json"))
    if not files:
        raise SystemExit(f"no .json annotations under {src}")

    rng = random.Random(args.seed)
    shuffled = files[:]
    rng.shuffle(shuffled)
    n_val = max(1, int(round(len(shuffled) * args.val_ratio))) if len(shuffled) > 1 else 0
    val_set = set(shuffled[:n_val])

    for split in ("train", "val"):
        (out / "labels" / split).mkdir(parents=True, exist_ok=True)
        (out / "images" / split).mkdir(parents=True, exist_ok=True)

    manifest = []
    for path in files:
        ann = json.loads(path.read_text(encoding="utf-8"))
        split = "val" if path in val_set else "train"
        n = convert_clip(ann, out, split)
        manifest.append({"clip_id": ann["clip_id"], "split": split, "frames": n, "source": str(path)})

    (out / "data.yaml").write_text(
        f"""path: {out.resolve().as_posix()}
train: images/train
val: images/val
names:
  0: person
kpt_shape: [17, 3]
flip_idx: {FLIP_IDX}
""",
        encoding="utf-8",
    )
    with (out / "manifest.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["clip_id", "split", "frames", "source"])
        writer.writeheader()
        writer.writerows(manifest)

    print(f"clips={len(files)} train={len(files)-len(val_set)} val={len(val_set)}")
    print(f"wrote {out / 'data.yaml'}")
    print("Put extracted frames in images/train and images/val with matching stems.")


if __name__ == "__main__":
    main()
