"""One-page calibration status: subjects, usable clips, reps, truth fill, next action."""

from __future__ import annotations

import argparse
import csv
import html
from pathlib import Path


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="prototype/data/raw")
    ap.add_argument("--coverage", default="prototype/out/calibration-raw/coverage.csv")
    ap.add_argument("--annotations", default="prototype/out/calibration-raw/annotation_sheet.csv")
    ap.add_argument("--out", default="prototype/out/calibration-raw/status.html")
    args = ap.parse_args()

    raw = Path(args.raw)
    videos = [p for p in raw.rglob("*") if p.suffix.lower() in {".mp4", ".mov", ".avi", ".mkv"}]
    val_dir = raw.parent / "validation"
    val_videos = [p for p in val_dir.rglob("*") if p.suffix.lower() in {".mp4", ".mov", ".avi", ".mkv"}] if val_dir.exists() else []
    meta = _read(raw / "metadata.csv")
    subjects = sorted({r.get("subject_id", "").strip() for r in meta if r.get("subject_id", "").strip()})
    coverage = _read(Path(args.coverage))
    usable = [r for r in coverage if r.get("status") == "可标注"]
    reps = sum(int(r.get("reps") or 0) for r in usable)
    ann = _read(Path(args.annotations))

    codes = []
    if ann:
        codes = [k[: -len("_engine")] for k in ann[0] if k.endswith("_engine")]
    required = filled = 0
    per_clip: dict[str, dict] = {}
    for r in ann:
        cid = r.get("clip_id", "unknown")
        st = per_clip.setdefault(cid, {"reps": 0, "required": 0, "filled": 0})
        st["reps"] += 1
        for c in codes:
            if r.get(f"{c}_engine") in {"pass", "warning", "fail"}:
                required += 1
                st["required"] += 1
                if r.get(f"{c}_truth") in {"pass", "warning", "fail", "not_assessed"}:
                    filled += 1
                    st["filled"] += 1
    fill_pct = (filled / required * 100) if required else 0.0
    same = compared = 0
    for r in ann:
        for c in codes:
            e = r.get(f"{c}_engine")
            t = r.get(f"{c}_truth")
            if e in {"pass", "warning", "fail"} and t in {"pass", "warning", "fail", "not_assessed"}:
                compared += 1
                if e == t:
                    same += 1
    if compared and same == compared:
        quality_note = (
            f"⚠ truth 与 engine {same}/{compared} 完全一致。κ=1.0 只能说明复现了当前规则，"
            "不能用来校准阈值；需要一位不看 engine 的盲评，或明确哪些 rep 你判得不同。"
        )
    elif compared:
        quality_note = f"truth 与 engine 一致 {same}/{compared}；可用于分歧分析。"
    else:
        quality_note = "尚未填写 truth。"

    need_people = max(0, 3 - len(subjects))
    need_clips = max(0, 6 - len(usable))
    need_truth = max(0, required - filled)
    ready = need_people == 0 and need_clips == 0 and fill_pct >= 80

    if ready:
        next_action = "数据达标：可以跑 κ/F1 + 阈值建议，再请教练评审。"
    else:
        parts = []
        if need_people:
            parts.append(f"再拍 {need_people} 名受试者")
        if need_clips:
            parts.append(f"再补 {need_clips} 段可标注视频")
        if fill_pct < 80:
            parts.append(f"再填 {need_truth} 个 truth（当前 {fill_pct:.0f}%）")
        next_action = "；".join(parts) + "。"

    cls = "good" if ready else "bad"
    cards = f"""
      <div class="card"><div class="k">受试者</div><div class="v">{len(subjects)}<small> / 3</small></div></div>
      <div class="card"><div class="k">可标注片段</div><div class="v">{len(usable)}<small> / 6</small></div></div>
      <div class="card"><div class="k">rep</div><div class="v">{reps}</div></div>
      <div class="card"><div class="k">truth 填写</div><div class="v">{fill_pct:.0f}<small>%</small></div></div>
      <div class="card"><div class="k">验证片段</div><div class="v">{len(val_videos)}</div></div>
    """
    checklist = f"""
      <tr><td>≥3 名受试者</td><td>{len(subjects)}</td><td>{'✅' if len(subjects) >= 3 else '❌'}</td></tr>
      <tr><td>≥6 段可标注</td><td>{len(usable)}</td><td>{'✅' if len(usable) >= 6 else '❌'}</td></tr>
      <tr><td>truth ≥80%</td><td>{fill_pct:.0f}%</td><td>{'✅' if fill_pct >= 80 else '❌'}</td></tr>
    """
    clip_rows = "".join(
        f"<tr><td>{html.escape(cid)}</td><td>{st['reps']}</td>"
        f"<td>{st['filled']} / {st['required']}</td>"
        f"<td>{'✅' if st['required'] and st['filled'] == st['required'] else '❌'}</td></tr>"
        for cid, st in sorted(per_clip.items())
    )
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>校准数据状态</title>
<style>
  body{{margin:0;background:#0b1220;color:#e5edf7;font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif}}
  .wrap{{max-width:900px;margin:0 auto;padding:32px 20px}}
  h1{{font-size:22px;margin:0 0 4px}} .sub{{color:#8ea0b8;font-size:12px}}
  .banner{{margin:18px 0;padding:12px 14px;border-radius:12px;font-size:13px;line-height:1.6;border:1px solid #334155;background:#111c2e}}
  .banner.good{{border-color:#166534;background:#0b2417;color:#86efac}}
  .banner.bad{{border-color:#92400e;background:#2a1c08;color:#fcd34d}}
  .cards{{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}}
  .card{{background:#111c2e;border:1px solid #1f2f47;border-radius:14px;padding:14px 18px;min-width:150px}}
  .card .k{{font-size:12px;color:#8ea0b8}} .card .v{{font-size:26px;font-weight:800;margin-top:4px}}
  .card small{{font-size:12px;color:#8ea0b8;font-weight:400}}
  table{{width:100%;border-collapse:collapse;margin-top:14px;font-size:13px;background:#0f172a;border:1px solid #1f2f47}}
  th,td{{padding:9px 10px;border-bottom:1px solid #1f2f47;text-align:left}} th{{color:#8ea0b8;font-weight:500}}
  .note{{color:#8ea0b8;font-size:11px;line-height:1.7;margin-top:14px}}
</style></head><body><div class="wrap">
<h1>校准数据状态</h1>
<div class="sub">M01–M03 实拍 + 当前门禁；状态每次跑完 calibrate_dataset 后更新。</div>
<div class="banner {cls}"><b>{'可以进入标注一致性分析' if ready else '还不能冻结阈值'}</b><br>{html.escape(next_action)}</div>
<div style="border:1px solid #a16207;background:#1c1607;color:#fde68a;padding:10px 14px;border-radius:10px;margin:10px 0;font-size:12px;line-height:1.7">{html.escape(quality_note)}</div>
<div class="cards">{cards}</div>
<table><thead><tr><th>门槛</th><th>当前</th><th>状态</th></tr></thead><tbody>{checklist}</tbody></table>
<h2 style="font-size:15px;margin:24px 0 8px">按片段</h2>
<table><thead><tr><th>clip</th><th>rep</th><th>truth</th><th>状态</th></tr></thead><tbody>{clip_rows or '<tr><td colspan="4">没有标注行</td></tr>'}</tbody></table>
<div class="note">视频 {len(videos)} 个 / metadata {len(meta)} 行 / 可标注 {len(usable)} 段 / 标注表 {len(ann)} 行 / 验证片段 {len(val_videos)} 个（不参与校准）。<br>
门槛：≥3 人、≥6 段可标注、truth ≥80%。未达标时不要改默认阈值。</div>
</div></body></html>"""
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"subjects={len(subjects)} usable={len(usable)} reps={reps} truth={fill_pct:.0f}% ready={ready}")
    print(next_action)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()



