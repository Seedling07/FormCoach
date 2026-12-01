"""Run the real YOLO26-pose -> rule-engine pipeline on a video.

Usage (from the project root):
    python -m prototype.run_video_demo --video prototype/data/source/squat-overhead-752.mp4 --view side

Outputs (prototype/out/video-demo/):
    report.html, report.json, keypoints.json, annotated.mp4, contact-sheet.jpg
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np

from .form_engine import assess_lunge, assess_plank, assess_pushup, assess_squat, load_thresholds
from .form_engine.guardrails import check_guardrails
from .form_engine.report import to_html, to_json
from .form_engine.rules import _knee_angles
from .form_engine.types import KP, NUM_KP, PoseFrame, PoseSequence

SKELETON = [
    ("left_shoulder", "right_shoulder"),
    ("left_shoulder", "left_elbow"),
    ("left_elbow", "left_wrist"),
    ("right_shoulder", "right_elbow"),
    ("right_elbow", "right_wrist"),
    ("left_shoulder", "left_hip"),
    ("right_shoulder", "right_hip"),
    ("left_hip", "right_hip"),
    ("left_hip", "left_knee"),
    ("left_knee", "left_ankle"),
    ("right_hip", "right_knee"),
    ("right_knee", "right_ankle"),
]

COLORS = {
    "pass": (80, 220, 120),
    "warning": (40, 190, 250),
    "fail": (80, 80, 245),
    "not_assessed": (160, 160, 160),
}


def _pick_person(result) -> int | None:
    if result.boxes is None or len(result.boxes) == 0:
        return None
    boxes = result.boxes.xyxy.cpu().numpy()
    scores = result.boxes.conf.cpu().numpy() if result.boxes.conf is not None else np.ones(len(boxes))
    areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    # Prefer the largest person with a reasonable confidence; ties go to the score.
    order = np.lexsort((-scores, -areas))
    return int(order[0]) if len(order) else None


def _draw_skeleton(frame, xy, conf, threshold=0.35):
    h, w = frame.shape[:2]
    pts = {}
    for name, idx in KP.items():
        if conf[idx] < threshold or not np.isfinite(xy[idx]).all():
            continue
        x, y = int(xy[idx][0]), int(xy[idx][1])
        if 0 <= x < w and 0 <= y < h:
            pts[name] = (x, y)
    for a, b in SKELETON:
        if a in pts and b in pts:
            cv2.line(frame, pts[a], pts[b], (235, 245, 255), 2, cv2.LINE_AA)
    for p in pts.values():
        cv2.circle(frame, p, 4, (60, 200, 255), -1, cv2.LINE_AA)
    return frame


def _draw_hud(frame, exercise, rep_count, knee_angle, cue, quality):
    h, w = frame.shape[:2]
    cv2.rectangle(frame, (0, 0), (w, 78), (8, 12, 20), -1)
    cv2.putText(frame, f"FormCoach / {exercise} / {quality}", (16, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (210, 230, 250), 1, cv2.LINE_AA)
    cv2.putText(frame, f"REP {rep_count}", (16, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.15, (90, 220, 255), 2, cv2.LINE_AA)
    if knee_angle is not None and np.isfinite(knee_angle):
        cv2.putText(frame, f"knee {knee_angle:5.1f} deg", (w - 260, 38), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (200, 220, 240), 1, cv2.LINE_AA)
    if cue:
        cv2.rectangle(frame, (12, h - 58), (w - 12, h - 14), (20, 35, 55), -1)
        cv2.putText(frame, cue, (24, h - 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (120, 235, 255), 2, cv2.LINE_AA)
    return frame


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--model", default="yolo26n-pose.pt")
    ap.add_argument("--view", default="side", choices=["side", "front", "side-front"])
    ap.add_argument("--exercise", default="squat", choices=["squat", "pushup", "plank", "lunge"])
    ap.add_argument("--variant", default="bodyweight", choices=["bodyweight", "overhead", "goblet", "other"])
    ap.add_argument("--thresholds", default="", help="optional squat thresholds JSON")
    ap.add_argument("--depth-profile", default="parallel", choices=["parallel", "full"], help="parallel (D20) or independent full-squat profile")
    ap.add_argument("--allow-variant", action="store_true", help="score a non-bodyweight variant anyway (debug only)")
    ap.add_argument("--guardrails", action="store_true", help="run experimental view/overhead heuristics (advisory)")
    ap.add_argument("--enforce-guardrails", action="store_true", help="refuse if the experimental heuristics disagree")
    ap.add_argument("--out", default="prototype/out/video-demo")
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--conf", type=float, default=0.30)
    ap.add_argument("--variant-note", default="", help="e.g. overhead squat: thresholds not applicable")
    ap.add_argument("--min-ankle-coverage", type=float, default=0.70)
    args = ap.parse_args()

    from ultralytics import YOLO

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.exercise == "squat" and args.variant != "bodyweight" and not args.allow_variant:
        print(
            f"REFUSED: variant={args.variant!r} is outside the bodyweight-squat rule set. "
            "Use --allow-variant only for debugging; do not show this score to users."
        )
        raise SystemExit(2)

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise SystemExit(f"cannot open {args.video}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if args.max_frames:
        total = min(total, args.max_frames)

    model = YOLO(args.model)
    frames: list[PoseFrame] = []
    raw: list[dict] = []
    prev_xy: np.ndarray | None = None
    prev_conf: np.ndarray | None = None
    missing = 0
    infer_ms: list[float] = []

    writer = cv2.VideoWriter(
        str(out_dir / "annotated.mp4"),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (w, h),
    )

    for i in range(total):
        ok, frame = cap.read()
        if not ok:
            break
        t0 = time.perf_counter()
        result = model.predict(frame, imgsz=640, conf=args.conf, verbose=False)[0]
        infer_ms.append((time.perf_counter() - t0) * 1000.0)
        idx = _pick_person(result)
        if idx is None:
            missing += 1
            if prev_xy is not None and missing <= 5:
                xy, conf = prev_xy.copy(), prev_conf.copy()
            else:
                xy = np.full((NUM_KP, 2), np.nan)
                conf = np.zeros(NUM_KP)
        else:
            missing = 0
            xy = result.keypoints.xy[idx].cpu().numpy().astype(float)
            if result.keypoints.conf is not None:
                conf = result.keypoints.conf[idx].cpu().numpy().astype(float)
            else:
                conf = np.ones(NUM_KP)
            xy = xy / np.array([w, h], dtype=float)
            prev_xy, prev_conf = xy.copy(), conf.copy()

        # Drop very low confidence points so the rule engine treats them as missing.
        low = conf < 0.25
        xy[low] = np.nan
        t = i / fps
        frames.append(PoseFrame(t=t, xy=xy, conf=conf))
        raw.append({"t": round(t, 3), "xy": np.round(xy, 4).tolist(), "conf": np.round(conf, 3).tolist()})

    cap.release()

    seq = PoseSequence(
        frames=frames,
        fps=fps,
        view=args.view,
        exercise=args.exercise,
        meta={"synthetic": False, "video": str(args.video), "model": str(args.model)},
    )

    guard = None
    if args.guardrails:
        guard = check_guardrails(seq, args.view, args.variant)
        print(
            f"guardrails (advisory): view={guard.view} (shoulder/torso={guard.shoulder_ratio:.2f}) "
            f"overhead={guard.overhead_fraction:.0%} issues={len(guard.issues)}"
        )
        for issue in guard.issues:
            print(f"  - {issue}")
        if guard.issues and args.enforce_guardrails:
            print("REFUSED: guardrails disagree with the selected view/variant.")
            raise SystemExit(2)

    squat_thresholds = load_thresholds(args.thresholds or None, profile=args.depth_profile)
    if args.exercise == "squat":
        report = assess_squat(seq, thresholds=squat_thresholds, depth_profile=args.depth_profile)
    elif args.exercise == "pushup":
        report = assess_pushup(seq)
    elif args.exercise == "lunge":
        report = assess_lunge(seq)
    else:
        report = assess_plank(seq)

    if args.variant_note:
        report.meta["variant_note"] = args.variant_note
    if guard is not None and guard.issues:
        report.meta["guardrail_note"] = "；".join(guard.issues) + "（实验性提示，不作为硬门槛）"

    # Camera-framing gate: if the ankles are out of frame for most of the clip,
    # depth/balance cannot be trusted even if a few reps were segmented.
    ankle_ok = [
        (f.conf[KP["left_ankle"]] > 0.3)
        and (f.conf[KP["right_ankle"]] > 0.3)
        and np.isfinite(f.xy[KP["left_ankle"]]).all()
        and np.isfinite(f.xy[KP["right_ankle"]]).all()
        for f in frames
    ]
    ankle_cov = float(np.mean(ankle_ok)) if ankle_ok else 0.0
    if ankle_cov < args.min_ankle_coverage:
        report.meta["ankle_coverage"] = round(ankle_cov, 3)
        report.meta["quality_note"] = (
            f"脚踝仅在 {ankle_cov * 100:.0f}% 的帧中可见（目标 ≥{args.min_ankle_coverage * 100:.0f}%）。"
            "请后退/降低机位，让脚踝和脚掌完整入镜；本次不给出总分。"
        )
        report.score = None
        report.grade = "拍摄质量不足"
        report.summary = "脚踝出画，无法可靠评估深度/平衡；请按机位引导调整后重试。"

    to_html(report, seq, out_dir / "report.html")
    to_json(report, out_dir / "report.json")
    (out_dir / "keypoints.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")

    # Re-render with the final report data: rep count and a simple cue.
    cap = cv2.VideoCapture(args.video)
    rep_count = 0
    cue = report.top_issues[0].message if report.top_issues else "保持"
    knee = _knee_angles(seq) if args.exercise == "squat" else np.full(len(frames), np.nan)
    for i, f in enumerate(frames):
        ok, frame = cap.read()
        if not ok:
            break
        # Count a rep once its window has ended.
        rep_count = sum(1 for r in report.reps if r.end_t <= f.t)
        frame = _draw_skeleton(frame, f.xy * np.array([w, h]), f.conf)
        frame = _draw_hud(frame, args.exercise, rep_count, knee[i], cue, f"{report.score:.0f}" if report.score is not None else "N/A")
        writer.write(frame)
    cap.release()
    writer.release()

    # Contact sheet: four key frames with overlay.
    picks = [0, len(frames) // 3, 2 * len(frames) // 3, max(0, len(frames) - 1)]
    cap = cv2.VideoCapture(args.video)
    thumbs = []
    for i in picks:
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, frame = cap.read()
        if not ok:
            continue
        f = frames[i]
        frame = _draw_skeleton(frame, f.xy * np.array([w, h]), f.conf)
        frame = cv2.resize(frame, (480, 270))
        cv2.putText(frame, f"t={f.t:.1f}s", (8, 250), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
        thumbs.append(frame)
    cap.release()
    if thumbs:
        sheet = np.zeros((270, 480 * len(thumbs), 3), dtype=np.uint8)
        for i, th in enumerate(thumbs):
            sheet[:, i * 480 : (i + 1) * 480] = th
        cv2.imwrite(str(out_dir / "contact-sheet.jpg"), sheet)

    print(f"frames={len(frames)} fps={fps:.2f} size={w}x{h}")
    print(f"inference_ms mean={np.mean(infer_ms):.1f} p95={np.percentile(infer_ms, 95):.1f} (desktop CPU)")
    print(f"score={report.score} grade={report.grade} reps={len(report.reps)} coverage={report.coverage:.2f}")
    print(f"wrote {out_dir}")


if __name__ == "__main__":
    main()

