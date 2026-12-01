"""Render a prototype report as Markdown / JSON / standalone HTML."""

from __future__ import annotations

import html
import json
from pathlib import Path

from .rules import _knee_angles, _elbow_angles, _lunge_knee_angle
from .feedback import recommend
from .types import PoseSequence, Report

EXERCISE_LABELS = {
    "squat": "深蹲",
    "squat-front": "深蹲（正面检查）",
    "pushup": "俯卧撑",
    "plank": "平板支撑",
    "lunge": "弓步蹲",
}
VIEW_LABELS = {"side": "侧面", "front": "正面", "side-front": "侧前 30–45°"}


def _label_exercise(name: str) -> str:
    return EXERCISE_LABELS.get(name, name)


def _label_view(name: str) -> str:
    return VIEW_LABELS.get(name, name)


def _source_note(report: Report) -> str:
    if report.meta.get("synthetic", True):
        return "使用合成骨骼序列"
    return "使用真实视频 + YOLO26n-pose 关键点"


def to_json(report: Report, path: str | Path) -> None:
    Path(path).write_text(json.dumps(report.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


def to_markdown(report: Report) -> str:
    d = report.as_dict()
    lines = [
        f"# 动作评估报告 · {_label_exercise(d['exercise'])}",
        "",
        f"- 机位：{_label_view(d['view'])}",
        f"- 总分：{d['score'] if d['score'] is not None else '未评估'}（{d['grade']}）",
        f"- 有效次数：{d['valid_reps']} / {len(d['reps'])}",
        f"- 覆盖率：{d['coverage'] * 100:.0f}%",
        f"- 结论：{d['summary']}",
        "",
        "## 逐次",
        "",
        "| # | 时间 | 分数 | 置信度 | 问题 |",
        "|---:|---|---:|---:|---|",
    ]
    if d["meta"].get("variant_note"):
        lines.insert(5, f"- **变式提示**：{d['meta']['variant_note']}")
    if d["meta"].get("quality_note"):
        lines.insert(5, f"- **拍摄质量**：{d['meta']['quality_note']}")
    if d["meta"].get("guardrail_note"):
        lines.insert(5, f"- **机位/变式校验**：{d['meta']['guardrail_note']}")
    for r in d["reps"]:
        issues = ", ".join(c["label"] for c in r["checks"] if c["status"] in {"warning", "fail"}) or "—"
        lines.append(
            f"| {r['index']} | {r['start_t']:.2f}–{r['end_t']:.2f}s | {r['score']:.0f} | {r['confidence']:.2f} | {issues} |"
        )
    lines += ["", "## 优先纠正", ""]
    if d["top_issues"]:
        for c in d["top_issues"]:
            lines.append(f"- **{c['label']}**（{c['status']}，{c['value']}{c['unit']}）：{c['message']}。目标：{c['target']}")
    else:
        lines.append("- 没有明显问题。")
    lines += ["", "## 建议练习", ""]
    drills = recommend(report)
    if not drills:
        lines.append("- 本次拍摄质量不足/没有完整动作；先按机位引导重拍，暂不建议训练动作。")
    for d in drills:
        lines.append(f"- **{d.title}**（{d.dose}）：{d.why} 提示：{d.cue}。退阶：{d.regression}；进阶：{d.progression}")
    lines += ["", f"> 原型输出（{_source_note(report)}），阈值未经过教练评审，不能作为真实训练建议。"]
    return "\n".join(lines)


def _series_for(report: Report, seq: PoseSequence) -> tuple[list[float], str]:
    if report.exercise.startswith("squat"):
        return list(_knee_angles(seq)), "膝角（°）"
    if report.exercise == "pushup":
        return list(_elbow_angles(seq)), "肘角（°）"
    if report.exercise == "lunge":
        front = report.meta.get("front_leg", "left")
        return [_lunge_knee_angle(f, front) for f in seq.frames], "前膝角（°）"
    # plank: body line angle
    from .geometry import angle, midpoint

    vals = []
    for f in seq.frames:
        s = midpoint(f.xy[5], f.xy[6])
        h = midpoint(f.xy[11], f.xy[12])
        a = midpoint(f.xy[15], f.xy[16])
        vals.append(angle(s, h, a))
    return vals, "肩-髋-踝角（°）"


def _svg_chart(report: Report, seq: PoseSequence, width: int = 920, height: int = 260) -> str:
    vals, label = _series_for(report, seq)
    times = list(seq.times)
    if not vals:
        return ""
    lo, hi = 30.0, 190.0
    left, right, top, bottom = 52, 16, 18, 34
    pw = width - left - right
    ph = height - top - bottom
    tmax = max(times) if times and max(times) > 0 else 1.0

    def x(t: float) -> float:
        return left + (t / tmax) * pw

    def y(v: float) -> float:
        return top + (hi - v) / (hi - lo) * ph

    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="角度曲线">']
    parts.append(f'<rect x="0" y="0" width="{width}" height="{height}" fill="#0f172a"/>')
    for v in (60, 90, 120, 150, 180):
        yy = y(v)
        parts.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{width-right}" y2="{yy:.1f}" stroke="#243247" stroke-width="1"/>')
        parts.append(f'<text x="{left-8}" y="{yy+4:.1f}" fill="#7f8ea3" font-size="11" text-anchor="end">{v}</text>')
    for r in report.reps:
        x1, x2 = x(r.start_t), x(r.end_t)
        parts.append(f'<rect x="{x1:.1f}" y="{top}" width="{max(1.0, x2-x1):.1f}" height="{ph}" fill="#38bdf8" opacity="0.06"/>')
        bx = x(r.bottom_t)
        parts.append(f'<line x1="{bx:.1f}" y1="{top}" x2="{bx:.1f}" y2="{top+ph}" stroke="#f59e0b" stroke-width="1" stroke-dasharray="3 4"/>')
        parts.append(f'<text x="{bx:.1f}" y="{top+12}" fill="#f59e0b" font-size="10" text-anchor="middle">R{r.index}</text>')
    pts = []
    for t, v in zip(times, vals):
        if v is not None and v == v:
            pts.append(f"{x(t):.1f},{y(max(lo, min(hi, v))):.1f}")
    if len(pts) >= 2:
        parts.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="#38bdf8" stroke-width="2.2" stroke-linejoin="round"/>')
    parts.append(f'<text x="{left+pw/2:.1f}" y="{height-8}" fill="#7f8ea3" font-size="11" text-anchor="middle">时间（秒）</text>')
    parts.append(f'<text x="{left}" y="{top-4}" fill="#94a3b8" font-size="11">{html.escape(label)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def _set_summary(reps: list[dict]) -> list[dict]:
    groups: dict[int, list[dict]] = {}
    for r in reps:
        groups.setdefault(int(r.get("set_index", 0) or 0), []).append(r)
    out = []
    for set_index, items in sorted(groups.items()):
        scores = [float(r["score"]) for r in items]
        depth_status = []
        depth_values = []
        for r in items:
            for c in r.get("checks", []):
                if c.get("code") == "SQUAT_DEPTH":
                    depth_status.append(c.get("status"))
                    if c.get("value") is not None:
                        depth_values.append(float(c["value"]))
        out.append(
            {
                "set_index": set_index,
                "reps": len(items),
                "valid": sum(1 for r in items if float(r.get("confidence", 0)) >= 0.5 and float(r.get("score", 0)) > 0),
                "mean_score": sum(scores) / len(scores) if scores else 0.0,
                "depth_fail": depth_status.count("fail"),
                "depth_warning": depth_status.count("warning"),
                "depth_min": min(depth_values) if depth_values else None,
            }
        )
    return out


def to_html(report: Report, seq: PoseSequence, path: str | Path) -> None:
    d = report.as_dict()
    score_text = "—" if d["score"] is None else f"{d['score']:.0f}"
    sets = max((r.get("set_index", 0) for r in d["reps"]), default=0)
    profile_note = " · 全蹲模式（实验）" if d["meta"].get("depth_profile") == "full" else ""
    rows = []
    for r in d["reps"]:
        chips = []
        for c in r["checks"]:
            if c["status"] == "not_assessed":
                chips.append(
                    f'<span class="chip not_assessed" title="{html.escape(c["message"], quote=True)}">'
                    f'{html.escape(c["label"])} 未评估</span>'
                )
            else:
                chips.append(
                    f'<span class="chip {c["status"]}">{html.escape(c["label"])} '
                    f'{c["value"] if c["value"] is not None else "—"}{html.escape(c["unit"])}</span>'
                )
        rows.append(
            f"<tr><td>{r.get('set_index',0)}</td><td>{r['index']}</td><td>{r['start_t']:.2f}–{r['end_t']:.2f}s</td>"
            f"<td class='num'>{r['score']:.0f}</td><td class='num'>{r['confidence']:.2f}</td><td>{''.join(chips)}</td></tr>"
        )
    issues = []
    for c in d["top_issues"]:
        issues.append(
            f"<li><b>{html.escape(c['label'])}</b> <span class='chip {c['status']}'>{c['status']}</span><br>"
            f"测量：{c['value']}{html.escape(c['unit'])} · 目标：{html.escape(c['target'])}<br>"
            f"<span class='muted'>{html.escape(c['message'])}</span></li>"
        )
    if not issues:
        if not d["reps"]:
            issues.append("<li>没有检测到完整动作。请确认全身入镜、光线充足，并按引导完成一次完整动作。</li>")
        else:
            issues.append("<li>没有明显问题。保持动作质量，逐步增加次数/难度。</li>")

    set_rows = []
    for s in _set_summary(d["reps"]):
        depth_min_text = "—" if s["depth_min"] is None else f"{s['depth_min']:.1f}°"
        set_rows.append(
            f"<tr><td>{s['set_index']}</td><td class='num'>{s['reps']}</td>"
            f"<td class='num'>{s['valid']}</td>"
            f"<td class='num'>{s['mean_score']:.0f}</td>"
            f"<td class='num'>{s['depth_fail']}</td><td class='num'>{s['depth_warning']}</td>"
            f"<td class='num'>{depth_min_text}</td></tr>"
        )
    set_block = (
        '<h2>按组汇总</h2><table><thead><tr><th>组</th><th>rep</th><th>有效</th><th>平均分</th>'
        '<th>深度 fail</th><th>深度 warn</th><th>最低膝角</th></tr></thead>'
        f"<tbody>{''.join(set_rows)}</tbody></table>"
    ) if d["reps"] else ""

    drills_html = "".join(
        f'<div class="drill"><div class="dt">{html.escape(d.title)}</div>'
        f'<div class="dd">{html.escape(d.dose)}</div>'
        f'<div class="dw">{html.escape(d.why)}</div>'
        f'<div class="dc">提示：{html.escape(d.cue)}</div>'
        f'<div class="dp">退阶：{html.escape(d.regression)} · 进阶：{html.escape(d.progression)}</div></div>'
        for d in recommend(report)
    )
    drills_block = drills_html or (
        '<div class="muted" style="font-size:12px;line-height:1.7">'
        "本次拍摄质量不足/没有完整动作；先按机位引导重拍，暂不建议训练动作。</div>"
    )

    notes = []
    if d["meta"].get("variant_note"):
        notes.append(("变式提示", d["meta"]["variant_note"]))
    if d["meta"].get("quality_note"):
        notes.append(("拍摄质量", d["meta"]["quality_note"]))
    if d["meta"].get("guardrail_note"):
        notes.append(("机位/变式校验", d["meta"]["guardrail_note"]))
    note_html = "".join(
        f'<div class="warnbox"><b>{html.escape(title)}</b>：{html.escape(text)}</div>' for title, text in notes
    )
    missing = sorted(
        {
            c["label"]
            for r in d["reps"]
            for c in r["checks"]
            if c["status"] == "not_assessed"
        }
    )
    coverage_note = ""
    if d["coverage"] < 0.85:
        coverage_note = (
            f'<div class="warnbox"><b>部分评估</b>：指标覆盖率 {d["coverage"]*100:.0f}%'
            + (f"，未评估：{html.escape('、'.join(missing))}" if missing else "")
            + "。分数只代表已评估项，不是全身动作结论。</div>"
        )

    page = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>形准 FormCoach · 动作评估报告</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: #0b1220; color: #e5edf7; font-family: "Noto Sans SC", "Microsoft YaHei", system-ui, sans-serif; }}
  .wrap {{ max-width: 980px; margin: 0 auto; padding: 36px 22px 56px; }}
  h1 {{ font-size: 24px; margin: 0 0 4px; letter-spacing: .5px; }}
  h2 {{ font-size: 16px; margin: 32px 0 12px; color: #cbd5e1; }}
  .sub {{ color: #8ea0b8; font-size: 13px; }}
  .cards {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 24px 0 8px; }}
  .card {{ background: #111c2e; border: 1px solid #1f2f47; border-radius: 14px; padding: 16px; }}
  .card .k {{ color: #8ea0b8; font-size: 12px; }}
  .card .v {{ font-size: 30px; font-weight: 700; margin-top: 6px; }}
  .card .v small {{ font-size: 14px; color: #8ea0b8; font-weight: 400; }}
  .summary {{ margin-top: 14px; padding: 14px 16px; border-radius: 12px; background: #10243a; border: 1px solid #1d4ed8; color: #dbeafe; }}
  .warnbox {{ margin-top: 12px; padding: 12px 14px; border-radius: 12px; background: #2a1c08; border: 1px solid #92400e; color: #fcd34d; font-size: 13px; line-height: 1.6; }}
  .chart {{ background: #0f172a; border: 1px solid #1f2f47; border-radius: 14px; padding: 8px; overflow: hidden; }}
  .chart svg {{ width: 100%; height: auto; display: block; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 10px 8px; border-bottom: 1px solid #1f2f47; vertical-align: top; }}
  th {{ color: #8ea0b8; font-weight: 500; }}
  td.num {{ font-variant-numeric: tabular-nums; }}
  .chip {{ display: inline-block; margin: 2px 4px 2px 0; padding: 3px 7px; border-radius: 999px; font-size: 11px; border: 1px solid #2a3b55; color: #cbd5e1; background: #142033; white-space: nowrap; }}
  .chip.pass {{ border-color: #166534; color: #86efac; background: #0b2417; }}
  .chip.warning {{ border-color: #92400e; color: #fcd34d; background: #2a1c08; }}
  .chip.fail {{ border-color: #991b1b; color: #fca5a5; background: #2a0f12; }}
  .chip.not_assessed {{ border-color: #334155; color: #94a3b8; background: #111827; }}
  ul {{ margin: 0; padding-left: 20px; line-height: 1.75; }}
  li {{ margin-bottom: 12px; }}
  .muted {{ color: #8ea0b8; }}
  .drill {{ background: #0f1c2e; border: 1px solid #1d3049; border-left: 3px solid #22d3ee; border-radius: 12px; padding: 12px 14px; margin-bottom: 10px; }}
  .drill .dt {{ font-size: 15px; font-weight: 700; }}
  .drill .dd {{ font-size: 12px; color: #7dd3fc; margin-top: 2px; }}
  .drill .dw {{ font-size: 12px; color: #cbd5e1; line-height: 1.65; margin-top: 6px; }}
  .drill .dc {{ font-size: 12px; color: #fcd34d; margin-top: 4px; }}
  .drill .dp {{ font-size: 11px; color: #8ea0b8; margin-top: 4px; }}
  .note {{ margin-top: 32px; padding: 14px 16px; border-radius: 12px; background: #1a1408; border: 1px solid #78350f; color: #fcd34d; font-size: 12px; line-height: 1.6; }}
  @media (max-width: 640px) {{ .cards {{ grid-template-columns: repeat(2, 1fr); }} h1 {{ font-size: 20px; }} }}
</style>
</head>
<body>
<div class="wrap">
  <h1>形准 FormCoach · 动作评估报告</h1>
  <div class="sub">动作：{html.escape(_label_exercise(d['exercise']))} · 机位：{html.escape(_label_view(d['view']))} · {len(d['reps'])} 次 · {sets} 组{profile_note} · 规则 v0.1-provisional（原型）</div>
  {note_html}

  <div class="cards">
    <div class="card"><div class="k">总分</div><div class="v">{score_text}<small> / 100</small></div></div>
    <div class="card"><div class="k">等级</div><div class="v" style="font-size:22px">{html.escape(d['grade'])}</div></div>
    <div class="card"><div class="k">有效次数</div><div class="v">{d['valid_reps']}<small> / {len(d['reps'])}</small></div></div>
    <div class="card"><div class="k">指标覆盖率</div><div class="v">{d['coverage']*100:.0f}<small>%</small></div></div>
  </div>

  <div class="summary">{html.escape(d['summary'])}</div>
  {coverage_note}

  <h2>角度曲线</h2>
  <div class="chart">{_svg_chart(report, seq)}</div>

  <h2>逐次明细</h2>
  <table>
    <thead><tr><th>组</th><th>#</th><th>时间</th><th>分数</th><th>置信度</th><th>检查项</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>

  {set_block}

  <h2>优先纠正</h2>
  <ul>{''.join(issues)}</ul>

  <h2>建议练习</h2>
  {drills_block}

  <div class="note">
    这是规则引擎原型输出：{html.escape(_source_note(report))}，阈值未经教练评审，<b>不能作为真实训练建议</b>。
    真实产品中每个结论都会关联到具体帧、机位和置信度；机位不满足的指标显示“未评估”，不会猜测。
  </div>
</div>
</body>
</html>"""
    Path(path).write_text(page, encoding="utf-8")


