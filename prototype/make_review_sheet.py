"""Build a printable, per-clip review sheet from reps.csv.

This is the human-readable companion to annotation_sheet.csv: one row per rep,
engine status pre-filled, blank space for the rater's pass/warning/fail and notes.

Usage:
  python -m prototype.make_review_sheet --clip S01_M_175_70_standard_t1
"""

from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path

STATUS_LABEL = {"pass": "pass", "warning": "warn", "fail": "FAIL", "not_assessed": "未评估"}


def _check_map(raw: str) -> dict[str, dict]:
    return {c.get("code"): c for c in json.loads(raw or "[]")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", default="prototype/out/calibration-raw/reps.csv")
    ap.add_argument("--clip", default="S01_M_175_70_standard_t1")
    ap.add_argument("--out", default="prototype/out/calibration-raw/review_sheet.html")
    ap.add_argument("--blind", action="store_true", help="hide engine statuses; blank boxes per check")
    args = ap.parse_args()

    rows = [
        r
        for r in csv.DictReader(Path(args.reps).open("r", encoding="utf-8-sig", newline=""))
        if r.get("clip_id") == args.clip
    ]
    if not rows:
        raise SystemExit(f"no reps for clip {args.clip}")

    body = []
    depth_counts = {"pass": 0, "warning": 0, "fail": 0, "not_assessed": 0}
    for r in rows:
        checks = _check_map(r.get("checks_json", ""))
        depth = checks.get("SQUAT_DEPTH", {})
        torso = checks.get("SQUAT_TORSO", {})
        tempo = checks.get("SQUAT_TEMPO", {})
        depth_counts[depth.get("status", "not_assessed")] += 1

        def cell(c: dict) -> str:
            status = c.get("status", "not_assessed")
            value = c.get("value")
            value_text = "—" if value is None else f"{value:.1f}{c.get('unit','') }"
            return f"<span class='chip {status}'>{STATUS_LABEL.get(status,status)}</span> {value_text}"

        if args.blind:
            blank = "<td class='blank'>☐ pass　☐ warn　☐ fail</td>"
            body.append(
                "<tr>"
                f"<td class='num'>{r.get('set_index','')}</td>"
                f"<td class='num'>{r['rep_index']}</td>"
                f"<td class='num'>{float(r['start_t']):.1f}–{float(r['end_t']):.1f}s</td>"
                f"{blank}{blank}{blank}"
                "<td class='blank'></td>"
                "</tr>"
            )
            continue
        body.append(
            "<tr>"
            f"<td class='num'>{r.get('set_index','')}</td>"
            f"<td class='num'>{r['rep_index']}</td>"
            f"<td class='num'>{float(r['start_t']):.1f}–{float(r['end_t']):.1f}s</td>"
            f"<td class='num'>{float(r['score']):.0f}</td>"
            f"<td>{cell(depth)}</td><td>{cell(torso)}</td><td>{cell(tempo)}</td>"
            "<td class='blank'>☐ pass　☐ warn　☐ fail</td>"
            "<td class='blank'></td>"
            "</tr>"
        )

    scores = [float(r["score"]) for r in rows]
    avg = sum(scores) / len(scores)
    depth_values = [
        float(c["value"])
        for r in rows
        for c in [_check_map(r.get("checks_json", "")).get("SQUAT_DEPTH", {})]
        if c.get("value") is not None
    ]
    depth_range = f"{min(depth_values):.0f}–{max(depth_values):.0f}°" if depth_values else "—"
    set_count = len({r.get("set_index", "") for r in rows})
    if args.blind:
        cards = (
            f'<div class="card"><div class="k">rep</div><div class="v">{len(rows)}</div></div>'
            f'<div class="card"><div class="k">组</div><div class="v">{set_count}</div></div>'
        )
        head = "<tr><th>组</th><th>#</th><th>时间</th><th>深度判定</th><th>躯干判定</th><th>节奏判定</th><th>备注</th></tr>"
        sub = "盲评：engine 状态已隐藏。只看视频，独立判断；空白表示不确定。规则 v0.1-provisional，未冻结。"
        note = f"<b>盲评：</b>共 {len(rows)} rep / {set_count} 组；先看完整组，再逐 rep 勾选；不要参考报告/引擎结果。"
    else:
        cards = f"""
  <div class="card"><div class="k">rep</div><div class="v">{len(rows)}</div></div>
  <div class="card"><div class="k">平均分</div><div class="v">{avg:.1f}</div></div>
  <div class="card"><div class="k">深度 fail</div><div class="v">{depth_counts['fail']}</div></div>
  <div class="card"><div class="k">深度 warn</div><div class="v">{depth_counts['warning']}</div></div>
  <div class="card"><div class="k">深度 pass</div><div class="v">{depth_counts['pass']}</div></div>
"""
        head = "<tr><th>组</th><th>#</th><th>时间</th><th>分</th><th>深度</th><th>躯干</th><th>节奏</th><th>评分员判定</th><th>备注</th></tr>"
        sub = "边看视频边勾。引擎状态仅供参照，以你的判定为准；空白表示不确定。规则 v0.1-provisional，未冻结。"
        note = f"<b>重点看：</b>深度 {depth_range}、共 {len(rows)} rep / {set_count} 组；核对是否有热身/额外组、全蹲是否按同一标准；机位是用户自拍，未验证严格侧面。"
    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<title>M01 动作评审表</title>
<style>
  @page {{ size: A4 landscape; margin: 10mm; }}
  body {{ margin:0; color:#111827; background:#fff; font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif; font-size:9.5pt; }}
  .wrap {{ max-width: 275mm; margin: 0 auto; padding: 6mm; }}
  h1 {{ font-size: 17pt; margin: 0 0 2mm; }}
  .sub {{ color:#4b5563; font-size:9pt; line-height:1.6; }}
  .cards {{ display:flex; gap:3mm; margin:4mm 0; }}
  .card {{ border:1px solid #d1d5db; border-radius:2mm; padding:2.5mm 4mm; }}
  .card .k {{ color:#6b7280; font-size:8pt; }} .card .v {{ font-size:15pt; font-weight:700; }}
  table {{ width:100%; border-collapse:collapse; margin-top:3mm; }}
  th,td {{ border:1px solid #d1d5db; padding:1.4mm 2mm; vertical-align:middle; text-align:left; }}
  th {{ background:#f3f4f6; font-size:8.5pt; }}
  td.num {{ font-variant-numeric:tabular-nums; white-space:nowrap; }}
  td.blank {{ min-width:28mm; color:#9ca3af; }}
  .chip {{ display:inline-block; padding:0.5mm 1.6mm; border-radius:999px; font-size:7.5pt; border:1px solid #d1d5db; }}
  .chip.pass {{ border-color:#166534; color:#166534; background:#f0fdf4; }}
  .chip.warning {{ border-color:#92400e; color:#92400e; background:#fffbeb; }}
  .chip.fail {{ border-color:#991b1b; color:#991b1b; background:#fef2f2; }}
  .chip.not_assessed {{ color:#6b7280; background:#f9fafb; }}
  .note {{ margin-top:4mm; padding:2.5mm 3mm; border:1px solid #f59e0b; background:#fffbeb; font-size:8.5pt; line-height:1.6; }}
  .sign {{ display:flex; gap:10mm; margin-top:8mm; font-size:9pt; }}
  .line {{ flex:1; border-bottom:1px solid #111827; height:7mm; }}
</style></head><body><div class="wrap">
<h1>动作评审表 · {html.escape(args.clip)}</h1>
<div class="sub">{sub}</div>
<div class="cards">{cards}</div>
<table>
<thead>{head}</thead>
<tbody>{''.join(body)}</tbody></table>
<div class="note">{note}</div>
<div class="sign"><div><div class="line"></div>评分员 / 日期</div><div><div class="line"></div>复核人 / 日期</div></div>
</div></body></html>"""
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"wrote {out} reps={len(rows)} avg={avg:.1f} depth_fail={depth_counts['fail']}")


if __name__ == "__main__":
    main()


