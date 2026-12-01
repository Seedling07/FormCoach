"""Run the lunge rule engine on a synthetic set and write a report."""

from __future__ import annotations

from pathlib import Path

from .form_engine import assess_lunge, make_lunge_sequence
from .form_engine.report import to_html, to_json, to_markdown

OUT = Path(__file__).resolve().parent / "out"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    seq = make_lunge_sequence(3, seed=41)
    report = assess_lunge(seq)
    print(to_markdown(report))
    print(f"score={report.score} grade={report.grade} reps={len(report.reps)} coverage={report.coverage:.2f}")
    to_json(report, OUT / "demo-lunge.json")
    to_html(report, seq, OUT / "demo-lunge.html")
    print(f"wrote {OUT / 'demo-lunge.html'}")


if __name__ == "__main__":
    main()
