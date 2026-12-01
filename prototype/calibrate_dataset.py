"""Scan a calibration video folder and report whether each clip is usable.

This is the gate before expensive annotation:
  - Is a person detected in most frames?
  - Are the ankles visible (depth/balance need them)?
  - Is the view/variant what we asked for?
  - How many reps does the rule engine see?

Usage:
  python -m prototype.calibrate_dataset --input prototype/data/raw
  python -m prototype.calibrate_dataset --input prototype/data/raw --max-frames 120
"""

from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path

import numpy as np

from .form_engine import assess_lunge, assess_squat, load_thresholds
from .form_engine.types import KP, NUM_KP, PoseFrame, PoseSequence

VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
JOINTS = [
    "left_shoulder",
    "right_shoulder",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
]


def _pick_person(result) -> int | None:
    if result.boxes is None or len(result.boxes) == 0:
        return None
    boxes = result.boxes.xyxy.cpu().numpy()
    scores = result.boxes.conf.cpu().numpy() if result.boxes.conf is not None else np.ones(len(boxes))
    areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    order = np.lexsort((-scores, -areas))
    return int(order[0]) if len(order) else None


def _read_metadata(path: Path | None) -> tuple[dict[str, dict], list[str]]:
    if not path or not path.exists():
        return {}, []
    out: dict[str, dict] = {}
    duplicates: list[str] = []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            key = (row.get("clip_id") or "").strip()
            if key:
                if key in out:
                    duplicates.append(key)
                out[key] = row
    return out, sorted(set(duplicates))


def _coverage(frames: list[PoseFrame], joint: str) -> float:
    idx = KP[joint]
    vals = [(f.conf[idx] > 0.3) and np.isfinite(f.xy[idx]).all() for f in frames]
    return float(np.mean(vals)) if vals else 0.0


def _process_video(
    video: Path,
    model,
    meta: dict,
    *,
    stride: int,
    max_frames: int,
    conf_thr: float,
    meta_ok: bool = True,
    squat_thresholds: dict | None = None,
    depth_profile: str = "parallel",
) -> dict:
    import cv2
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return {"clip_id": video.stem, "file": str(video), "status": "无法打开", "notes": ""}, []
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if max_frames:
        total = min(total, max_frames)

    frames: list[PoseFrame] = []
    prev_xy = prev_conf = None
    missing = 0
    detected = 0
    for i in range(0, total, max(1, stride)):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, frame = cap.read()
        if not ok:
            break
        result = model.predict(frame, imgsz=640, conf=conf_thr, verbose=False)[0]
        idx = _pick_person(result)
        if idx is None:
            missing += 1
            if prev_xy is not None and missing <= 3:
                xy, conf = prev_xy.copy(), prev_conf.copy()
            else:
                xy = np.full((NUM_KP, 2), np.nan)
                conf = np.zeros(NUM_KP)
        else:
            missing = 0
            detected += 1
            xy = result.keypoints.xy[idx].cpu().numpy().astype(float) / np.array([w, h], dtype=float)
            conf = (
                result.keypoints.conf[idx].cpu().numpy().astype(float)
                if result.keypoints.conf is not None
                else np.ones(NUM_KP)
            )
            prev_xy, prev_conf = xy.copy(), conf.copy()
        xy[conf < 0.25] = np.nan
        frames.append(PoseFrame(t=len(frames) / max(1e-6, fps / max(1, stride)), xy=xy, conf=conf))
    cap.release()

    if not frames:
        return {"clip_id": video.stem, "file": str(video), "status": "无帧", "notes": ""}, []

    meta_reasons: list[str] = []
    if not meta_ok:
        meta_reasons.append("元数据缺失")

    view = (meta.get("view") or "").strip()
    if view not in {"side", "front", "side-front"}:
        meta_reasons.append("view 缺失/非法")
        view = "side"
    variant = (meta.get("variant") or "").strip()
    if variant not in {"bodyweight", "overhead", "goblet"}:
        if meta_ok:
            meta_reasons.append("variant 缺失/非法")
        variant = "unknown"
    exercise = (meta.get("exercise") or "squat").strip()
    if exercise not in {"squat", "lunge"}:
        meta_reasons.append("exercise 非深蹲/弓步")
    front_leg = (meta.get("front_leg") or "left").strip()
    subject_id = (meta.get("subject_id") or "").strip()
    if not subject_id:
        meta_reasons.append("缺 subject_id")
    seq = PoseSequence(
        frames=frames,
        fps=max(1e-6, fps / max(1, stride)),
        view=view,
        exercise=exercise,
        meta={"front_leg": front_leg, "synthetic": False},
    )

    person_rate = detected / max(1, len(frames))
    ankle_cov = min(_coverage(frames, "left_ankle"), _coverage(frames, "right_ankle"))
    knee_cov = min(_coverage(frames, "left_knee"), _coverage(frames, "right_knee"))
    hip_cov = min(_coverage(frames, "left_hip"), _coverage(frames, "right_hip"))
    shoulder_cov = min(_coverage(frames, "left_shoulder"), _coverage(frames, "right_shoulder"))

    reps = 0
    score = None
    metric_cov = 0.0
    report = None
    if variant == "bodyweight" and exercise == "squat":
        report = assess_squat(seq, thresholds=squat_thresholds, depth_profile=depth_profile)
        reps, score, metric_cov = len(report.reps), report.score, report.coverage
    elif variant == "bodyweight" and exercise == "lunge":
        report = assess_lunge(seq)
        reps, score, metric_cov = len(report.reps), report.score, report.coverage

    rep_rows = []
    if report is not None:
        clip_id = (meta.get("clip_id") or video.stem).strip()
        for rep in report.reps:
            rep_rows.append(
                {
                    "clip_id": clip_id,
                    "subject_id": subject_id,
                    "exercise": exercise,
                    "rep_index": rep.index,
                    "set_index": rep.set_index,
                    "start_t": round(rep.start_t, 3),
                    "end_t": round(rep.end_t, 3),
                    "bottom_t": round(rep.bottom_t, 3),
                    "score": round(rep.score, 1),
                    "confidence": round(rep.confidence, 3),
                    "metric_coverage": round(float(rep.metrics.get("coverage", 0.0)), 3),
                    "metrics_json": json.dumps(rep.metrics, ensure_ascii=False),
                    "checks_json": json.dumps([c.as_dict() for c in rep.checks], ensure_ascii=False),
                }
            )

    reasons: list[str] = list(meta_reasons)
    if exercise != "squat":
        reasons.append("非深蹲，本次校准只处理深蹲")
    if view != "side":
        reasons.append("机位不是侧面")
    if variant != "bodyweight":
        reasons.append("非徒手变式")
    if person_rate < 0.90:
        reasons.append(f"检测率低({person_rate:.0%})")
    if ankle_cov < 0.70:
        reasons.append(f"脚踝出画({ankle_cov:.0%})")
    if reps < 2:
        reasons.append(f"完整rep不足({reps})")
    status = "可标注" if not reasons else "需重拍"
    for r in rep_rows:
        r["clip_status"] = status
    row = {
        "clip_id": (meta.get("clip_id") or video.stem).strip(),
        "file": str(video),
        "subject_id": subject_id,
        "view": view,
        "variant": variant,
        "exercise": exercise,
        "fps": round(fps, 2),
        "frames": len(frames),
        "person_rate": round(person_rate, 3),
        "shoulder_cov": round(shoulder_cov, 3),
        "hip_cov": round(hip_cov, 3),
        "knee_cov": round(knee_cov, 3),
        "ankle_cov": round(ankle_cov, 3),
        "reps": reps,
        "score": None if score is None else round(float(score), 1),
        "metric_coverage": round(float(metric_cov), 3),
        "status": status,
        "notes": "；".join(reasons),
    }
    return row, rep_rows


def _subject_summary(rows: list[dict]) -> list[dict]:
    groups: dict[str, dict] = {}
    for r in rows:
        sid = (r.get("subject_id") or "未填").strip() or "未填"
        g = groups.setdefault(sid, {"subject_id": sid, "clips": 0, "usable": 0, "reps": 0, "scores": []})
        g["clips"] += 1
        if r.get("status") == "可标注":
            g["usable"] += 1
        g["reps"] += int(r.get("reps") or 0)
        if r.get("score") is not None:
            g["scores"].append(float(r["score"]))
    out = []
    for g in groups.values():
        scores = g.pop("scores")
        g["mean_score"] = round(sum(scores) / len(scores), 1) if scores else None
        out.append(g)
    out.sort(key=lambda s: s["subject_id"])
    return out


def _dataset_status(rows: list[dict], subjects: list[dict]) -> dict:
    good = sum(1 for r in rows if r.get("status") == "可标注")
    real = [s for s in subjects if s["subject_id"] != "未填"]
    usable_subjects = sum(1 for s in real if s["usable"] > 0)
    ready = usable_subjects >= 3 and good >= 6
    if ready:
        label = "可进入标注"
        message = f"{usable_subjects} 人有可标注片段，共 {good} 段；达到“≥3 人、≥6 段”门槛。"
    else:
        label = "数据不足"
        message = (
            f"{usable_subjects} 人有可标注片段，共 {good} 段；目标“≥3 人、≥6 段”。"
            "先按 09 脚本补拍，不要拿不足的数据冻结阈值。"
        )
    return {
        "ready": ready,
        "label": label,
        "message": message,
        "subjects": len(real),
        "usable_subjects": usable_subjects,
    }


def _write_html(
    rows: list[dict],
    out: Path,
    subject_rows: list[dict],
    dataset_status: dict,
    metadata_issues: list[dict],
) -> None:
    def chip(status: str) -> str:
        cls = "good" if status == "可标注" else "bad"
        return f'<span class="chip {cls}">{html.escape(status)}</span>'

    body = []
    for r in rows:
        body.append(
            "<tr>"
            f"<td>{html.escape(str(r.get('clip_id','')))}</td>"
            f"<td>{html.escape(str(r.get('subject_id','')))}</td>"
            f"<td>{html.escape(str(r.get('view','')))}</td>"
            f"<td>{html.escape(str(r.get('variant','')))}</td>"
            f"<td class='num'>{r.get('person_rate',0)*100:.0f}%</td>"
            f"<td class='num'>{r.get('knee_cov',0)*100:.0f}%</td>"
            f"<td class='num'>{r.get('ankle_cov',0)*100:.0f}%</td>"
            f"<td class='num'>{r.get('reps',0)}</td>"
            f"<td class='num'>{r.get('score') if r.get('score') is not None else '—'}</td>"
            f"<td>{chip(r.get('status',''))}</td>"
            f"<td class='muted'>{html.escape(str(r.get('notes','')))}</td>"
            "</tr>"
        )

    good = sum(1 for r in rows if r.get("status") == "可标注")
    def fmt_score(s: dict) -> str:
        return "—" if s["mean_score"] is None else f"{s['mean_score']:.1f}"

    subject_body = "".join(
        "<tr>"
        f"<td>{html.escape(s['subject_id'])}</td>"
        f"<td class='num'>{s['clips']}</td>"
        f"<td class='num'>{s['usable']}</td>"
        f"<td class='num'>{s['reps']}</td>"
        f"<td class='num'>{fmt_score(s)}</td>"
        "</tr>"
        for s in subject_rows
    )
    status_cls = "good" if dataset_status["ready"] else "bad"
    meta_note = ""
    if metadata_issues:
        meta_note = (
            f'<div class="banner bad"><b>元数据问题：{len(metadata_issues)} 条</b><br>'
            "缺元数据/重复 clip_id/孤儿行会导致片段被误判；详见 metadata_issues.csv。</div>"
        )
    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>校准数据覆盖率报告</title>
<style>
  :root{{color-scheme:dark}} body{{margin:0;background:#0b1220;color:#e5edf7;font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif}}
  .wrap{{max-width:1180px;margin:0 auto;padding:34px 20px 56px}}
  h1{{font-size:24px;margin:0 0 4px}} .sub{{color:#8ea0b8;font-size:13px}}
  .cards{{display:flex;gap:12px;flex-wrap:wrap;margin:22px 0}}
  .card{{background:#111c2e;border:1px solid #1f2f47;border-radius:14px;padding:14px 18px;min-width:150px}}
  .card .k{{font-size:12px;color:#8ea0b8}} .card .v{{font-size:26px;font-weight:800;margin-top:4px}}
  table{{width:100%;border-collapse:collapse;font-size:12px;background:#0f172a;border:1px solid #1f2f47;border-radius:12px;overflow:hidden}}
  th,td{{padding:8px 7px;border-bottom:1px solid #1f2f47;text-align:left;vertical-align:top}}
  th{{color:#8ea0b8;font-weight:500}} td.num{{font-variant-numeric:tabular-nums}}
  .chip{{font-size:10px;border-radius:999px;padding:2px 7px;border:1px solid #334155;white-space:nowrap}}
  .chip.good{{border-color:#166534;color:#86efac;background:#0b2417}}
  .chip.bad{{border-color:#991b1b;color:#fca5a5;background:#2a0f12}}
  .muted{{color:#8ea0b8}} .note{{margin-top:18px;color:#8ea0b8;font-size:12px;line-height:1.7}}
  .banner{{margin:14px 0 0;padding:12px 14px;border-radius:12px;font-size:13px;line-height:1.6;border:1px solid #334155;background:#111c2e}}
  .banner.good{{border-color:#166534;background:#0b2417;color:#86efac}}
  .banner.bad{{border-color:#92400e;background:#2a1c08;color:#fcd34d}}
</style></head><body><div class="wrap">
<h1>校准数据覆盖率报告</h1>
<div class="sub">先看“能不能用”，再决定标注。脚踝 &lt;70% 或 rep &lt;2 的片段不要送去标注。</div>
<div class="banner {status_cls}"><b>数据状态：{html.escape(dataset_status['label'])}</b><br>{html.escape(dataset_status['message'])}</div>
{meta_note}
<div class="cards">
  <div class="card"><div class="k">片段总数</div><div class="v">{len(rows)}</div></div>
  <div class="card"><div class="k">可标注</div><div class="v" style="color:#86efac">{good}</div></div>
  <div class="card"><div class="k">需重拍</div><div class="v" style="color:#fca5a5">{len(rows)-good}</div></div>
  <div class="card"><div class="k">受试者</div><div class="v">{dataset_status['subjects']}</div></div>
  <div class="card"><div class="k">有可用片段</div><div class="v">{dataset_status['usable_subjects']}</div></div>
</div>
<table><thead><tr><th>clip</th><th>subject</th><th>view</th><th>variant</th><th>检测</th><th>膝</th><th>踝</th><th>rep</th><th>分</th><th>状态</th><th>原因</th></tr></thead>
<tbody>{''.join(body)}</tbody></table>
<h2 style="font-size:15px;margin:26px 0 8px">按受试者汇总</h2>
<table><thead><tr><th>subject</th><th>片段</th><th>可标注</th><th>rep</th><th>平均分</th></tr></thead>
<tbody>{subject_body or '<tr><td colspan="5">没有填写 subject_id</td></tr>'}</tbody></table>
<div class="note">规则：机位=side、variant=bodyweight、检测率≥90%、踝覆盖≥70%、完整 rep≥2 才算“可标注”。<br/>
下一步：只给“可标注”的片段做关键点/教练评分标注；其余按 09 脚本重拍。</div>
</div></body></html>"""
    (out / "coverage.html").write_text(page, encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="prototype/data/raw")
    ap.add_argument("--metadata", default="prototype/data/raw/metadata.csv")
    ap.add_argument("--out", default="prototype/out/calibration")
    ap.add_argument("--model", default="models/yolo26n-pose.pt")
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--conf", type=float, default=0.3)
    ap.add_argument("--thresholds", default="", help="optional squat thresholds JSON")
    ap.add_argument("--depth-profile", default="parallel", choices=["parallel", "full"])
    args = ap.parse_args()

    from ultralytics import YOLO

    src = Path(args.input)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    videos = sorted(p for p in src.rglob("*") if p.suffix.lower() in VIDEO_EXTS)
    if not videos:
        raise SystemExit(f"no videos under {src}; put clips in prototype/data/raw/<subject>/")

    metadata, duplicates = _read_metadata(Path(args.metadata))
    video_stems = {v.stem for v in videos}
    metadata_issues: list[dict] = []
    for key in sorted(video_stems - set(metadata)):
        metadata_issues.append({"type": "missing_meta", "clip_id": key, "detail": "视频没有对应 metadata 行"})
    for key in sorted(set(metadata) - video_stems):
        metadata_issues.append({"type": "orphan_meta", "clip_id": key, "detail": "metadata 行没有对应视频"})
    for key in duplicates:
        metadata_issues.append({"type": "duplicate_clip_id", "clip_id": key, "detail": "clip_id 重复，后一行覆盖前一行"})

    model = YOLO(args.model)
    squat_thresholds = load_thresholds(args.thresholds or None, profile=args.depth_profile)
    rows = []
    all_reps: list[dict] = []
    for video in videos:
        meta = metadata.get(video.stem, {})
        print(f"processing {video.name} ...")
        row, rep_rows = _process_video(
            video,
            model,
            meta,
            stride=max(1, args.stride),
            max_frames=args.max_frames,
            conf_thr=args.conf,
            meta_ok=video.stem in metadata,
            squat_thresholds=squat_thresholds,
            depth_profile=args.depth_profile,
        )
        rows.append(row)
        all_reps.extend(rep_rows)

    fields = [
        "clip_id",
        "file",
        "subject_id",
        "view",
        "variant",
        "exercise",
        "fps",
        "frames",
        "person_rate",
        "shoulder_cov",
        "hip_cov",
        "knee_cov",
        "ankle_cov",
        "reps",
        "score",
        "metric_coverage",
        "status",
        "notes",
    ]
    with (out / "coverage.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    (out / "coverage.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    video_map = {}
    for r in rows:
        if not r.get("file"):
            continue
        p = Path(r["file"])
        try:
            p = p.resolve().relative_to(Path.cwd().resolve())
        except ValueError:
            pass
        video_map[r["clip_id"]] = str(p).replace("\\", "/")
    (out / "videos.json").write_text(json.dumps(video_map, ensure_ascii=False, indent=2), encoding="utf-8")
    subjects = _subject_summary(rows)
    dataset_status = _dataset_status(rows, subjects)
    _write_html(rows, out, subjects, dataset_status, metadata_issues)

    with (out / "metadata_issues.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["type", "clip_id", "detail"])
        writer.writeheader()
        writer.writerows(metadata_issues)

    with (out / "subjects.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["subject_id", "clips", "usable", "reps", "mean_score"])
        writer.writeheader()
        writer.writerows(subjects)

    rep_fields = [
        "clip_id",
        "subject_id",
        "exercise",
        "clip_status",
        "rep_index",
        "set_index",
        "start_t",
        "end_t",
        "bottom_t",
        "score",
        "confidence",
        "metric_coverage",
        "metrics_json",
        "checks_json",
    ]
    with (out / "reps.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=rep_fields)
        writer.writeheader()
        writer.writerows(all_reps)

    good = sum(1 for r in rows if r["status"] == "可标注")
    print(f"clips={len(rows)} usable={good} needs_reshoot={len(rows)-good} reps={len(all_reps)}")
    print(f"dataset={dataset_status['label']} subjects={dataset_status['subjects']} usable_subjects={dataset_status['usable_subjects']} meta_issues={len(metadata_issues)}")
    print(f"wrote {out / 'coverage.html'}")
    print(f"wrote {out / 'metadata_issues.csv'}")
    print(f"wrote {out / 'subjects.csv'}")
    print(f"wrote {out / 'reps.csv'}")


if __name__ == "__main__":
    main()



