"""Tiny static server with HTTP Range support for video review.

Python's http.server does not implement Range requests, so browsers may play
MP4 from the start but fail to seek to a rep. This handler adds single-range
206 responses.

Usage:
  python -m prototype.serve 8765 --directory .
"""

from __future__ import annotations

import argparse
import os
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)$")


class RangeHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def _range(self):
        header = self.headers.get("Range", "")
        m = RANGE_RE.match(header.strip())
        if not m:
            return None
        return m.group(1), m.group(2)

    def _serve_range(self, head: bool) -> bool:
        rng = self._range()
        if rng is None:
            return False
        path = Path(self.translate_path(self.path))
        if not path.is_file():
            return False
        size = path.stat().st_size
        start_s, end_s = rng
        if start_s == "" and end_s == "":
            return False
        if start_s == "":
            length = int(end_s)
            start = max(0, size - length)
            end = size - 1
        else:
            start = int(start_s)
            end = int(end_s) if end_s else size - 1
            end = min(end, size - 1)
        if start >= size or start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return True
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        if head:
            return True
        with path.open("rb") as fh:
            fh.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = fh.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)
        return True

    def do_GET(self) -> None:
        if self._serve_range(head=False):
            return
        super().do_GET()

    def do_HEAD(self) -> None:
        if self._serve_range(head=True):
            return
        super().do_HEAD()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("port", type=int, nargs="?", default=8765)
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--directory", default=".")
    args = ap.parse_args()
    directory = str(Path(args.directory).resolve())

    def factory(*a, **kw):
        return RangeHandler(*a, directory=directory, **kw)

    server = ThreadingHTTPServer((args.bind, args.port), factory)
    print(f"serving {directory} at http://{args.bind}:{args.port}/ (Range enabled)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
