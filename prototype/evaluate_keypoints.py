"""Evaluate predicted keypoints against ground truth annotations.

Both folders contain JSON files with the same clip_id/stem:
  {"frames": [{"keypoints": [[x,y,v], ...17], "bbox": [x1,y1,x2,y2]}, ...]}
Coordinates are pixels; width/height are read from the annotation (or inferred).

Usage:
  python -m prototype.evaluate_keypoints --gt annotations/ --pred predictions/
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

import numpy as np

from .training.metrics import angle_mae, oks, pck


def _load(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    data = json.loads(path.read_text(encoding="utf-8"))
    frames = data.get("frames", data)
    kps = np.asarray([f["keypoints"] for f in frames], dtype=float)
    vis = kps[:, :, 2]
    bbox = None
    if all("bbox" in f for f in frames):
        bbox = np.asarray([f["bbox"] for f in frames], dtype=float)
    w = data.get("width")
    h = data.get("height")
    if w and h:
        kps[:, :, :2] /= np.array([w, h], dtype=float)
        if bbox is not None:
            bbox /= np.array([w, h, w, h], dtype=float)
    return kps[:, :, :2], vis, bbox


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gt", required=True)
    ap.add_argument("--pred", required=True)
    ap.add_argument("--out", default="prototype/out/keypoint-eval")
    args = ap.parse_args()

    gt_dir, pred_dir = Path(args.gt), Path(args.pred)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for gt_path in sorted(gt_dir.glob("*.json")):
        pred_path = pred_dir / gt_path.name
        if not pred_path.exists():
            continue
        gt, vis, bbox = _load(gt_path)
        pred, _, _ = _load(pred_path)
        n = min(len(gt), len(pred))
        if n == 0:
            continue
        gt, pred, vis = gt[:n], pred[:n], vis[:n]
        bb = bbox[:n] if bbox is not None else None
        p = pck(pred, gt, vis, bb, thr=0.2)
        o = oks(pred, gt, vis, bb)
        a = angle_mae(pred, gt, vis)
        rows.append(
            {
                "clip_id": gt_path.stem,
                "frames": n,
                "pck": p["pck"],
                "oks": o,
                **{f"mae_{k}": v for k, v in a.items()},
            }
        )

    if not rows:
        raise SystemExit("no matching gt/pred pairs")
    keys = ["clip_id", "frames", "pck", "oks"] + [k for k in rows[0] if k.startswith("mae_")]
    with (out_dir / "keypoints.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        import csv

        writer = csv.DictWriter(fh, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)

    body = "".join(
        "<tr>"
        + "".join(
            f"<td class='num'>{r[k]:.3f}</td>" if isinstance(r[k], float) else f"<td>{html.escape(str(r[k]))}</td>"
            for k in keys
        )
        + "</tr>"
        for r in rows
    )
    head = "".join(f"<th>{html.escape(k)}</th>" for k in keys)
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"/>
<title>关键点评测</title><style>
body{{margin:0;background:#0b1220;color:#e5edf7;font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif}}
.wrap{{max-width:1000px;margin:0 auto;padding:32px 20px}} h1{{font-size:22px}}
table{{width:100%;border-collapse:collapse;font-size:12px;background:#0f172a;border:1px solid #1f2f47;margin-top:18px}}
th,td{{padding:8px;border-bottom:1px solid #1f2f47;text-align:left}} th{{color:#8ea0b8}}
td.num{{font-variant-numeric:tabular-nums}} .note{{color:#8ea0b8;font-size:11px;margin-top:14px;line-height:1.7}}
</style></head><body><div class="wrap">
<h1>关键点评测（PCK@0.2 / OKS / 角度 MAE）</h1>
<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>
<div class="note">PCK 阈值按 bbox 对角线归一化；OKS 用 COCO sigmas。角度 MAE 只统计三个点都可见的帧。</div>
</div></body></html>"""
    (out_dir / "keypoints.html").write_text(page, encoding="utf-8")
    print(f"clips={len(rows)}")
    for r in rows:
        print(f"{r['clip_id']:24s} pck={r['pck']:.3f} oks={r['oks']:.3f}")
    print(f"wrote {out_dir / 'keypoints.html'}")


if __name__ == "__main__":
    main()
