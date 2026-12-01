"""Rewrite backslash entry names in an APK zip to forward slashes.

Windows aapt2 can emit assets/web\\index.html; Android AssetManager expects
assets/web/index.html. Run this on the unsigned APK, then zipalign/sign.
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path


def main() -> None:
    if len(sys.argv) not in (2, 3):
        raise SystemExit("usage: fix_apk_assets.py <in.apk> [out.apk]")
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2]) if len(sys.argv) == 3 else src.with_name(src.stem + "-fixed.apk")
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            name = info.filename.replace("\\", "/")
            data = zin.read(info.filename)
            # Android 11 (targetSdk R+) requires resources.arsc uncompressed
            # and 4-byte aligned; zipalign handles alignment after this step.
            compression = zipfile.ZIP_STORED if name == "resources.arsc" else zipfile.ZIP_DEFLATED
            zout.writestr(name, data, compress_type=compression)
    print(f"wrote {dst}")


if __name__ == "__main__":
    main()
