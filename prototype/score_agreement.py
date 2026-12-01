"""Score rater agreement against the rule engine.

Input:
  prototype/out/calibration/reps.csv
  prototype/out/calibration/annotation_sheet.csv   (truth columns filled)

Output:
  prototype/out/calibration/agreement.csv
  prototype/out/calibration/agreement.html

The 3-class agreement is useful for "does the engine see the same thing as the
rater"; the binary issue metrics tell us whether the current thresholds are
too strict/loose.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import random
from collections import Counter
from pathlib import Path

STATUSES = ("pass", "warning", "fail", "not_assessed")


def cohen_kappa(a: list[str], b: list[str]) -> float:
    if not a or len(a) != len(b):
        return 0.0
    n = len(a)
    labels = sorted(set(a) | set(b))
    if len(labels) <= 1:
        return 1.0 if a == b else 0.0
    observed = sum(1 for x, y in zip(a, b) if x == y) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum((ca[k] / n) * (cb[k] / n) for k in labels)
    if expected >= 1.0:
        return 0.0
    return (observed - expected) / (1.0 - expected)


def binary_metrics(engine: list[str], truth: list[str]) -> dict:
    tp = fp = fn = tn = 0
    for e, t in zip(engine, truth):
        ei = e in {"warning", "fail"}
        ti = t in {"warning", "fail"}
        if ei and ti:
            tp += 1
        elif ei and not ti:
            fp += 1
        elif not ei and ti:
            fn += 1
        else:
            tn += 1
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    if tp + fp + fn == 0:
        # Perfect agreement on "no issues"; F1 is conventionally undefined,
        # but 1.0 is more useful in the report than 0.0.
        f1 = 1.0
    else:
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "positives": tp + fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "issue_rate": (tp + fp) / max(1, len(engine)),
    }


def bootstrap_ci(
    engine: list[str],
    truth: list[str],
    metric,
    *,
    n_boot: int = 500,
    seed: int = 0,
) -> tuple[float, float]:
    """Percentile bootstrap 95% CI for a rep-level metric."""
    n = len(engine)
    if n < 2:
        value = float(metric(engine, truth))
        return value, value
    rng = random.Random(seed)
    vals = []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        vals.append(float(metric([engine[i] for i in idx], [truth[i] for i in idx])))
    vals.sort()
    lo = vals[int(0.025 * (n_boot - 1))]
    hi = vals[int(0.975 * (n_boot - 1))]
    return lo, hi


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", default="prototype/out/calibration/reps.csv")
    ap.add_argument("--annotations", nargs="+", default=["prototype/out/calibration/annotation_sheet.csv"])
    ap.add_argument("--out", default="prototype/out/calibration")
    args = ap.parse_args()

    reps_path = Path(args.reps)
    ann_paths = [Path(p) for p in args.annotations]
    out_dir = Path(args.out)
    if not reps_path.exists() or not ann_paths or not all(p.exists() for p in ann_paths):
        raise SystemExit("need reps.csv and at least one annotation CSV; run the previous steps first")

    reps = {}
    for row in csv.DictReader(reps_path.open("r", encoding="utf-8-sig", newline="")):
        key = (row.get("clip_id", ""), row.get("subject_id", ""), str(row.get("rep_index", "")))
        reps[key] = row

    pairs: dict[str, list[tuple[str, str]]] = {}
    completeness: dict[str, dict] = {}
    ann_rows: list[dict] = []
    for p in ann_paths:
        ann_rows.extend(csv.DictReader(p.open("r", encoding="utf-8-sig", newline="")))
    matched = with_truth = 0
    seen_keys = set()
    duplicate_rows = 0
    for row in ann_rows:
        key = (row.get("clip_id", ""), row.get("subject_id", ""), str(row.get("rep_index", "")))
        if key in seen_keys:
            duplicate_rows += 1
        seen_keys.add(key)
        rep = reps.get(key)
        if not rep:
            continue
        matched += 1
        checks = {c.get("code"): c.get("status") for c in json.loads(rep.get("checks_json") or "[]")}
        row_has_truth = False
        for code, engine in checks.items():
            # Only engine-assessed checks require a rater label.
            if engine not in {"pass", "warning", "fail"}:
                continue
            truth = (row.get(f"{code}_truth") or "").strip()
            st = completeness.setdefault(code, {"assessed": 0, "filled": 0, "missing": 0, "invalid": 0})
            st["assessed"] += 1
            if not truth:
                st["missing"] += 1
            elif truth not in STATUSES:
                st["invalid"] += 1
            else:
                st["filled"] += 1
                row_has_truth = True
                if truth in {"pass", "warning", "fail"}:
                    pairs.setdefault(code, []).append((engine, truth))
        if row_has_truth:
            with_truth += 1

    completeness_rows = []
    for code, st in sorted(completeness.items()):
        st = dict(st)
        st["fill_rate"] = st["filled"] / st["assessed"] if st["assessed"] else 0.0
        completeness_rows.append({"code": code, **st})
    min_fill = min((r["fill_rate"] for r in completeness_rows), default=1.0)

    results = []
    for code, items in pairs.items():
        engine = [p[0] for p in items]
        truth = [p[1] for p in items]
        acc = sum(1 for e, t in zip(engine, truth) if e == t) / len(items)
        kappa = cohen_kappa(engine, truth)
        bm = binary_metrics(engine, truth)
        k_lo, k_hi = bootstrap_ci(engine, truth, cohen_kappa)
        f_lo, f_hi = bootstrap_ci(engine, truth, lambda e, t: binary_metrics(e, t)["f1"])
        results.append(
            {
                "code": code,
                "n": len(items),
                "accuracy": acc,
                "kappa": kappa,
                "kappa_lo": k_lo,
                "kappa_hi": k_hi,
                "f1_lo": f_lo,
                "f1_hi": f_hi,
                **bm,
            }
        )
    results.sort(key=lambda r: (r["kappa"], r["f1"]))

    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "agreement.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        fields = ["code", "n", "accuracy", "kappa", "kappa_lo", "kappa_hi", "precision", "recall", "f1", "f1_lo", "f1_hi", "positives", "issue_rate", "tp", "fp", "fn", "tn"]
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)

    with (out_dir / "annotation_completeness.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        fields = ["code", "assessed", "filled", "missing", "invalid", "fill_rate"]
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(completeness_rows)

    def fmt(x: float) -> str:
        return f"{x:.2f}"

    body_parts = []
    for r in results:
        note = " <span class='ci'>探索性</span>" if r["n"] < 20 else ""
        body_parts.append(
            "<tr>"
            f"<td>{html.escape(r['code'])}</td><td class='num'>{r['n']}{note}</td>"
            f"<td class='num'>{r['positives']}</td>"
            f"<td class='num'>{fmt(r['accuracy'])}</td>"
            f"<td class='num'>{fmt(r['kappa'])} <span class='ci'>[{fmt(r['kappa_lo'])}, {fmt(r['kappa_hi'])}]</span></td>"
            f"<td class='num'>{fmt(r['precision'])}</td><td class='num'>{fmt(r['recall'])}</td>"
            f"<td class='num'>{fmt(r['f1'])} <span class='ci'>[{fmt(r['f1_lo'])}, {fmt(r['f1_hi'])}]</span></td>"
            f"<td class='num'>{fmt(r['issue_rate'])}</td>"
            "</tr>"
        )
    body = "".join(body_parts)

    if not ann_rows:
        ann_banner = '<div class="banner">没有标注行：先让评分员填 annotation_sheet.csv。</div>'
    else:
        cls = "banner" if (min_fill >= 0.8 and with_truth == matched and duplicate_rows == 0) else "banner bad"
        ann_banner = (
            f'<div class="{cls}"><b>标注完整性</b>：{with_truth}/{matched} rep 至少填了一项；'
            f"最低检查项填写率 {min_fill*100:.0f}%；重复行 {duplicate_rows}。"
            "低于 80% 时 κ/F1 只代表已填子集，不能当全量结论。</div>"
        )
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>规则 vs 评分员一致性</title>
<style>
  body{{margin:0;background:#0b1220;color:#e5edf7;font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif}}
  .wrap{{max-width:1000px;margin:0 auto;padding:32px 20px}}
  h1{{font-size:22px;margin:0 0 4px}} .sub{{color:#8ea0b8;font-size:12px;line-height:1.7}}
  table{{width:100%;border-collapse:collapse;margin-top:20px;font-size:12px;background:#0f172a;border:1px solid #1f2f47}}
  th,td{{padding:8px;border-bottom:1px solid #1f2f47;text-align:left}} th{{color:#8ea0b8;font-weight:500}}
  td.num{{font-variant-numeric:tabular-nums}} .note{{color:#8ea0b8;font-size:11px;margin-top:14px;line-height:1.7}}
  .ci{{color:#8ea0b8;font-size:10px}} .banner{{margin-top:14px;padding:10px 12px;border-radius:10px;background:#2a1c08;border:1px solid #92400e;color:#fcd34d;font-size:11px}}
  .banner.bad{{border-color:#991b1b;background:#2a0f12;color:#fca5a5}}
</style></head><body><div class="wrap">
<h1>规则 vs 评分员一致性</h1>
<div class="sub">κ &lt; 0.6 的检查项需要先改定义/阈值；F1 低说明二分类“有无问题”不一致。n 是已填写的 rep 数；`not_assessed` 不计入一致性，见覆盖率报告。</div>
{ann_banner}
{('<div class="banner">有检查项 n &lt; 20：κ/F1 的 95% CI 很宽，只能当探索性结论，不要据此冻结阈值。</div>' if any(r['n'] < 20 for r in results) else '')}
<table><thead><tr><th>检查项</th><th>n</th><th>正例</th><th>3类一致率</th><th>κ [95%CI]</th><th>precision</th><th>recall</th><th>F1 [95%CI]</th><th>引擎判问题率</th></tr></thead>
<tbody>{body or '<tr><td colspan="9">没有填写的 truth 列</td></tr>'}</tbody></table>
<div class="note">结论顺序：先看 κ 最低的项，再看 F1 和 precision/recall。不要用总体一致率掩盖某个检查项的失效。</div>
</div></body></html>"""
    (out_dir / "agreement.html").write_text(page, encoding="utf-8")

    print(f"codes={len(results)}")
    for r in results:
        print(f"{r['code']:20s} n={r['n']:3d} acc={r['accuracy']:.2f} kappa={r['kappa']:.2f} F1={r['f1']:.2f}")
    print(f"wrote {out_dir / 'agreement.html'}")


if __name__ == "__main__":
    main()
