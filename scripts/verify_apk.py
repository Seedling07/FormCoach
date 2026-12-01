"""Verify the APK packaging constraints that broke Android 11+ install.

Checks:
- resources.arsc is stored (not deflated);
- resources.arsc data offset is 4-byte aligned;
- asset paths use forward slashes;
- classes.dex and assets/web/index.html exist;
- dist/release.json hash/size match, when present.
"""

from __future__ import annotations

import hashlib
import re
import json
import struct
import sys
import zipfile
from pathlib import Path


def data_offset(zf: zipfile.ZipFile, info: zipfile.ZipInfo) -> int:
    with zf.open(info) as _:
        pass
    zf.fp.seek(info.header_offset)
    header = zf.fp.read(30)
    if len(header) != 30 or header[:4] != b"PK\x03\x04":
        raise ValueError(f"bad local header for {info.filename}")
    name_len, extra_len = struct.unpack_from("<HH", header, 26)
    return info.header_offset + 30 + name_len + extra_len


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    apk = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "dist" / "FormCoach-0.1.0-debug.apk"
    if not apk.exists():
        raise SystemExit(f"missing APK: {apk}")
    errors: list[str] = []
    with zipfile.ZipFile(apk) as zf:
        names = zf.namelist()
        if "classes.dex" not in names:
            errors.append("classes.dex missing")
        if "assets/web/index.html" not in names:
            errors.append("assets/web/index.html missing")
        else:
            html = zf.read("assets/web/index.html").decode("utf-8", "ignore")
            for ref in re.findall(r'(?:src|href)="([^"]+)"', html):
                if ref.startswith(("http", "#", "data:")):
                    continue
                asset = "assets/web/" + ref.lstrip("./")
                if asset not in names:
                    errors.append(f"missing asset referenced by index.html: {asset}")
        bad = [n for n in names if "\\" in n]
        if bad:
            errors.append(f"backslash entries: {bad[:3]}")
        arsc = zf.getinfo("resources.arsc")
        if arsc.compress_type != zipfile.ZIP_STORED:
            errors.append("resources.arsc is compressed; Android 11+ will reject it")
        off = data_offset(zf, arsc)
        if off % 4 != 0:
            errors.append(f"resources.arsc data offset {off} is not 4-byte aligned")

    release = root / "dist" / "release.json"
    if release.exists():
        meta = json.loads(release.read_text(encoding="utf-8-sig"))
        digest = hashlib.sha256(apk.read_bytes()).hexdigest().upper()
        if meta.get("sha256") and meta["sha256"].upper() != digest:
            errors.append(f"release.json sha256 mismatch: {digest}")
        if meta.get("size") and int(meta["size"]) != apk.stat().st_size:
            errors.append(f"release.json size mismatch: {apk.stat().st_size}")

    print(f"apk={apk}")
    print(f"size={apk.stat().st_size}")
    print(f"resources.arsc offset={off} compress={arsc.compress_type}")
    for e in errors:
        print(f"ERROR: {e}")
    print("apk_verify=ok" if not errors else "apk_verify=failed")
    raise SystemExit(1 if errors else 0)


if __name__ == "__main__":
    main()


