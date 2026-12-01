"""Talk to the phone WebView via Chrome DevTools Protocol.

Usage (after `adb forward tcp:9222 localabstract:webview_devtools_remote_<pid>`):
  python scripts/phone_camera_test.py ws://127.0.0.1:9222/devtools/page/<id>
"""

from __future__ import annotations

import json
import sys
import time

import websocket

URL = sys.argv[1] if len(sys.argv) > 1 else ""
if not URL:
    raise SystemExit("pass the page webSocketDebuggerUrl")


def evaluate(ws, expr: str):
    ws.send(json.dumps({
        "id": 1,
        "method": "Runtime.evaluate",
        "params": {"expression": expr, "returnByValue": True, "awaitPromise": True},
    }))
    while True:
        msg = json.loads(ws.recv())
        if msg.get("id") == 1:
            return msg.get("result", {}).get("result", {}).get("value")


def main() -> None:
    ws = websocket.create_connection(URL, timeout=10, suppress_origin=True)
    print("before:", evaluate(ws, "document.getElementById('hudFps').textContent"))
    setup = (
        "(() => {"
        "document.getElementById('cameraBtn').click();"
        "document.getElementById('setupOk').click();"
        "document.getElementById('setupBodyweight').click();"
        "document.getElementById('setupStart').click();"
        "return [document.getElementById('setup').hidden,"
        "document.getElementById('setupStart').disabled];"
        "})()"
    )
    print("setup:", evaluate(ws, setup))
    time.sleep(6)
    print("after:", evaluate(ws, "({fps:document.getElementById('hudFps').textContent,"
                                 "state:document.getElementById('bigState').textContent,"
                                 "status:document.getElementById('status').textContent})"))
    ws.close()


if __name__ == "__main__":
    main()

