"""Create a blank rater sheet from calibrated reps.

Input:  prototype/out/calibration/reps.csv
Output: prototype/out/calibration/annotation_sheet.csv

Each row is one rep. The `*_engine` columns are pre-filled with the current
rule-engine status; the rater fills `*_truth` with pass/warning/fail/not_assessed.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

STATUSES = {"pass", "warning", "fail", "not_assessed"}


def filter_usable(rows: list[dict]) -> list[dict]:
    """Only reps from clips that passed the coverage gate may be annotated."""
    return [r for r in rows if r.get("clip_status") == "可标注"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", default="prototype/out/calibration/reps.csv")
    ap.add_argument("--out", default="prototype/out/calibration/annotation_sheet.csv")
    ap.add_argument("--rater", default="")
    args = ap.parse_args()

    reps_path = Path(args.reps)
    if not reps_path.exists():
        raise SystemExit(f"missing {reps_path}; run calibrate_dataset first")
    rows = list(csv.DictReader(reps_path.open("r", encoding="utf-8-sig", newline="")))
    if not rows:
        raise SystemExit("no reps in reps.csv; check coverage first")
    total_rows = len(rows)
    if "clip_status" not in rows[0]:
        raise SystemExit("reps.csv is old (no clip_status); rerun calibrate_dataset")
    rows = filter_usable(rows)
    if not rows:
        raise SystemExit("no usable reps; only 可标注 clips are allowed into annotation")

    codes: set[str] = set()
    parsed: list[tuple[dict, list[dict]]] = []
    for row in rows:
        checks = json.loads(row.get("checks_json") or "[]")
        parsed.append((row, checks))
        codes.update(c.get("code", "") for c in checks if c.get("code"))
    codes_sorted = sorted(c for c in codes if c)

    fields = ["clip_id", "subject_id", "exercise", "clip_status", "rep_index", "set_index", "start_t", "end_t", "bottom_t"]
    for code in codes_sorted:
        fields += [f"{code}_engine", f"{code}_truth"]
    fields += ["rater_id", "confidence", "notes", "reviewed"]

    out_path = Path(args.out)
    with out_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for row, checks in parsed:
            status = {c.get("code"): c.get("status") for c in checks}
            out = {
                "clip_id": row.get("clip_id", ""),
                "subject_id": row.get("subject_id", ""),
                "exercise": row.get("exercise", ""),
                "clip_status": row.get("clip_status", ""),
                "rep_index": row.get("rep_index", ""),
                "set_index": row.get("set_index", ""),
                "start_t": row.get("start_t", ""),
                "end_t": row.get("end_t", ""),
                "bottom_t": row.get("bottom_t", ""),
                "rater_id": args.rater,
                "confidence": "",
                "notes": "",
                "reviewed": "",
            }
            for code in codes_sorted:
                eng = status.get(code, "")
                out[f"{code}_engine"] = eng if eng in STATUSES else ""
                out[f"{code}_truth"] = ""
            writer.writerow(out)

    print(f"rows={len(parsed)}/{total_rows} usable checks={len(codes_sorted)}")
    print(f"wrote {out_path}")
    print("Fill the *_truth columns with pass/warning/fail/not_assessed; leave blank if unsure.")


if __name__ == "__main__":
    main()


