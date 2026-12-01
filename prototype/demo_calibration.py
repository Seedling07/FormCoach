"""Create a small synthetic calibration set to exercise the analysis tools.

This is NOT calibration data. It exists to test the workflow:
reps.csv -> annotation_sheet.csv -> agreement/threshold reports.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .form_engine import assess_squat, make_squat_sequence

OUT = Path(__file__).resolve().parent / "out" / "calibration-synthetic"

CASES = [
    ("good", {"depth": 95, "torso_lean": 30, "descent": 1.8}, {"SQUAT_DEPTH": "pass", "SQUAT_TORSO": "pass", "SQUAT_TEMPO": "pass", "SQUAT_BALANCE": "pass"}),
    ("shallow", {"depth": 118, "torso_lean": 35, "descent": 1.5}, {"SQUAT_DEPTH": "warning", "SQUAT_TORSO": "pass", "SQUAT_TEMPO": "pass", "SQUAT_BALANCE": "pass"}),
    ("lean", {"depth": 98, "torso_lean": 58, "descent": 1.6}, {"SQUAT_DEPTH": "pass", "SQUAT_TORSO": "fail", "SQUAT_TEMPO": "pass", "SQUAT_BALANCE": "pass"}),
    ("fast", {"depth": 98, "torso_lean": 32, "descent": 0.55}, {"SQUAT_DEPTH": "pass", "SQUAT_TORSO": "pass", "SQUAT_TEMPO": "fail", "SQUAT_BALANCE": "pass"}),
]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    reps = []
    ann = []
    for idx, (name, params, truth) in enumerate(CASES, start=1):
        seq = make_squat_sequence([params], seed=100 + idx)
        report = assess_squat(seq)
        rep = report.reps[0]
        clip = f"synthetic_{name}"
        reps.append(
            {
                "clip_id": clip,
                "subject_id": "SYN",
                "exercise": "squat",
                "rep_index": rep.index,
                "start_t": round(rep.start_t, 3),
                "end_t": round(rep.end_t, 3),
                "bottom_t": round(rep.bottom_t, 3),
                "score": round(rep.score, 1),
                "confidence": round(rep.confidence, 3),
                "metric_coverage": round(float(rep.metrics.get("coverage", 0)), 3),
                "metrics_json": json.dumps(rep.metrics, ensure_ascii=False),
                "checks_json": json.dumps([c.as_dict() for c in rep.checks], ensure_ascii=False),
            }
        )
        ann.append(
            {
                "clip_id": clip,
                "subject_id": "SYN",
                "exercise": "squat",
                "rep_index": rep.index,
                **{f"{code}_truth": status for code, status in truth.items()},
                "rater_id": "SYN",
                "confidence": "0.95",
                "notes": "",
                "reviewed": "1",
            }
        )

    with (OUT / "reps.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(reps[0].keys()))
        writer.writeheader()
        writer.writerows(reps)

    fields = ["clip_id", "subject_id", "exercise", "rep_index"]
    for code in ("SQUAT_DEPTH", "SQUAT_TORSO", "SQUAT_TEMPO", "SQUAT_BALANCE"):
        fields += [f"{code}_engine", f"{code}_truth"]
    fields += ["rater_id", "confidence", "notes", "reviewed"]
    with (OUT / "annotation_sheet.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for row, (_, _, truth) in zip(ann, CASES):
            engine = {}
            rep = next(r for r in reps if r["clip_id"] == row["clip_id"])
            for c in json.loads(rep["checks_json"]):
                engine[c["code"]] = c["status"]
            out = {k: row.get(k, "") for k in fields}
            for code in ("SQUAT_DEPTH", "SQUAT_TORSO", "SQUAT_TEMPO", "SQUAT_BALANCE"):
                out[f"{code}_engine"] = engine.get(code, "")
                out[f"{code}_truth"] = truth.get(code, "")
            writer.writerow(out)

    print(f"wrote {OUT / 'reps.csv'}")
    print(f"wrote {OUT / 'annotation_sheet.csv'}")


if __name__ == "__main__":
    main()
