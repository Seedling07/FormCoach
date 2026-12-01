"""Check relative Markdown links resolve to existing files."""

from __future__ import annotations

import re
import sys
from pathlib import Path

LINK = re.compile(r"\]\(([^)#]+)(?:#[^)]*)?\)")


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    bad: list[tuple[str, str]] = []
    for md in root.rglob("*.md"):
        text = md.read_text(encoding="utf-8")
        for m in LINK.finditer(text):
            target = m.group(1).strip()
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            if not (md.parent / target).resolve().exists():
                bad.append((str(md.relative_to(root)), target))
    for md, target in bad:
        print(f"{md}: {target}")
    print(f"md_broken_links={len(bad)}")
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
