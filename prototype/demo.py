"""Run the rule engine on a synthetic mixed-quality squat set and write a report.

Usage (from the project root):
    python -m prototype.demo
"""

from __future__ import annotations

from pathlib import Path

from .form_engine import assess_squat, make_squat_sequence
from .form_engine.report import to_html, to_json, to_markdown

OUT = Path(__file__).resolve().parent / "out"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    seq = make_squat_sequence(
        [
            {"depth": 92, "torso_lean": 28, "descent": 1.8, "ascent": 1.4},
            {"depth": 115, "torso_lean": 48, "descent": 0.9, "ascent": 0.9, "balance": 0.09},
            {"depth": 98, "torso_lean": 34, "descent": 2.0, "ascent": 1.5},
        ],
        seed=42,
    )
    report = assess_squat(seq)

    print(to_markdown(report))
    print()
    print(f"frames={seq.n} fps={seq.fps} view={seq.view}")
    print(f"score={report.score} grade={report.grade} coverage={report.coverage:.2f}")

    to_json(report, OUT / "demo-report.json")
    to_html(report, seq, OUT / "demo-report.html")
    print(f"wrote {OUT / 'demo-report.json'}")
    print(f"wrote {OUT / 'demo-report.html'}")


if __name__ == "__main__":
    main()
