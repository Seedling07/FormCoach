"""Suggest a single cutoff for monotonic checks from rater labels.

This is a first-pass calibration tool, not a replacement for coach review.
It only handles checks where "higher is worse" or "lower is worse"; tempo,
depth (two-sided: <50 or >105) and non-monotonic checks are skipped.

Input:
  reps.csv + annotation_sheet.csv (truth filled)
Output:
  thresholds.csv / thresholds.html
"""

from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path

from .score_agreement import binary_metrics

# code: (metric key, direction, current cutoff)
MONOTONIC = {
    "SQUAT_TORSO": ("torso_lean", "higher_worse", 40.0),
    "PUSHUP_BODY_LINE": ("body_line", "lower_worse", 165.0),
    "PLANK_BODY_LINE": ("body_line", "lower_worse", 170.0),
    "PLANK_SHOULDER": ("shoulder_offset", "higher_worse", 0.15),
    "PLANK_STABILITY": ("stability", "higher_worse", 0.03),
    "LUNGE_TORSO": ("torso_lean", "higher_worse", 15.0),
}


def issue_from_value(value: float, cutoff: float, direction: str) -> bool:
    return value > cutoff if direction == "higher_worse" else value < cutoff


def best_cutoff(values: list[float], truth_issue: list[bool], direction: str) -> tuple[float, float]:
    """Return (cutoff, f1) maximizing binary F1. Ties prefer the current-ish median."""
    candidates = sorted(set(values))
    candidates = [(a + b) / 2 for a, b in zip(candidates, candidates[1:])]
    if not candidates:
        candidates = sorted(set(values)) or [0.0]
    best = (candidates[0], -1.0)
    for cutoff in candidates:
        pred = [issue_from_value(v, cutoff, direction) for v in values]
        tp = sum(1 for p, t in zip(pred, truth_issue) if p and t)
        fp = sum(1 for p, t in zip(pred, truth_issue) if p and not t)
        fn = sum(1 for p, t in zip(pred, truth_issue) if not p and t)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        if f1 > best[1]:
            best = (cutoff, f1)
    return best


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", default="prototype/out/calibration/reps.csv")
    ap.add_argument("--annotations", default="prototype/out/calibration/annotation_sheet.csv")
    ap.add_argument("--out", default="prototype/out/calibration")
    args = ap.parse_args()

    reps = {}
    for row in csv.DictReader(Path(args.reps).open("r", encoding="utf-8-sig", newline="")):
        key = (row["clip_id"], row["subject_id"], str(row["rep_index"]))
        reps[key] = row

    pairs: dict[str, list[tuple[float, bool]]] = {}
    for row in csv.DictReader(Path(args.annotations).open("r", encoding="utf-8-sig", newline="")):
        key = (row["clip_id"], row["subject_id"], str(row["rep_index"]))
        rep = reps.get(key)
        if not rep:
            continue
        metrics = json.loads(rep.get("metrics_json") or "{}")
        for code, (metric, direction, _) in MONOTONIC.items():
            truth = (row.get(f"{code}_truth") or "").strip()
            value = metrics.get(metric)
            if truth not in {"pass", "warning", "fail"} or value is None:
                continue
            pairs.setdefault(code, []).append((float(value), truth in {"warning", "fail"}))

    results = []
    for code, items in pairs.items():
        values = [v for v, _ in items]
        truths = [t for _, t in items]
        metric, direction, current = MONOTONIC[code]
        pred_current = [issue_from_value(v, current, direction) for v in values]
        current_m = binary_metrics(["fail" if p else "pass" for p in pred_current], ["fail" if t else "pass" for t in truths])
        positives = sum(1 for t in truths if t)
        if positives == 0:
            suggested, f1 = "", None
        else:
            cutoff, f1 = best_cutoff(values, truths, direction)
            suggested = round(cutoff, 3)
        results.append(
            {
                "code": code,
                "metric": metric,
                "direction": direction,
                "n": len(items),
                "positives": positives,
                "current": current,
                "current_f1": current_m["f1"],
                "suggested": suggested,
                "suggested_f1": None if f1 is None else round(f1, 3),
            }
        )

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "thresholds.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        fields = ["code", "metric", "direction", "n", "positives", "current", "current_f1", "suggested", "suggested_f1"]
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)

    def g(x) -> str:
        return "—" if x is None or x == "" else f"{float(x):.3g}"

    row_parts = []
    for r in results:
        sf1 = "—" if r["suggested_f1"] is None else f"{r['suggested_f1']:.2f}"
        row_parts.append(
            "<tr>"
            f"<td>{html.escape(r['code'])}</td><td class='num'>{r['n']}</td>"
            f"<td class='num'>{r['positives']}</td>"
            f"<td>{html.escape(r['direction'])}</td><td class='num'>{g(r['current'])}</td>"
            f"<td class='num'>{r['current_f1']:.2f}</td><td class='num'><b>{g(r['suggested'])}</b></td>"
            f"<td class='num'>{sf1}</td>"
            "</tr>"
        )
    rows = "".join(row_parts)
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"/>
<title>阈值建议</title><style>
body{{margin:0;background:#0b1220;color:#e5edf7;font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif}}
.wrap{{max-width:960px;margin:0 auto;padding:32px 20px}} h1{{font-size:22px;margin:0 0 4px}}
.sub{{color:#8ea0b8;font-size:12px;line-height:1.7}}
table{{width:100%;border-collapse:collapse;margin-top:18px;font-size:12px;background:#0f172a;border:1px solid #1f2f47}}
th,td{{padding:8px;border-bottom:1px solid #1f2f47;text-align:left}} th{{color:#8ea0b8;font-weight:500}}
td.num{{font-variant-numeric:tabular-nums}} .note{{color:#8ea0b8;font-size:11px;margin-top:14px;line-height:1.7}}
</style></head><body><div class="wrap">
<h1>阈值建议（单变量扫描）</h1>
<div class="sub">只处理“越高越差/越低越差”的检查项；F1 是基于评分员 truth 的二分类。n 很小时不要直接改阈值。</div>
<table><thead><tr><th>检查项</th><th>n</th><th>正例</th><th>方向</th><th>当前 cutoff</th><th>当前 F1</th><th>建议 cutoff</th><th>建议 F1</th></tr></thead>
<tbody>{rows or '<tr><td colspan="8">没有可用的 truth/metric 组合</td></tr>'}</tbody></table>
<div class="note">建议值只是“在这批数据上 F1 最高”的切点；还要看教练意见、样本量和误报/漏报代价。n &lt; 20 时只作为讨论起点。</div>
</div></body></html>"""
    (out / "thresholds.html").write_text(page, encoding="utf-8")
    print(f"checks={len(results)}")
    for r in results:
        sug = "—" if r["suggested"] == "" else f"{r['suggested']:.3g}"
        sf1 = "—" if r["suggested_f1"] is None else f"{r['suggested_f1']:.2f}"
        print(f"{r['code']:20s} n={r['n']:3d} pos={r['positives']:3d} current={r['current']:.3g} F1={r['current_f1']:.2f} -> {sug} F1={sf1}")
    print(f"wrote {out / 'thresholds.html'}")


if __name__ == "__main__":
    main()


