"""Read the phone demo badge/HUD via CDP."""

import json
import sys

import websocket

url = sys.argv[1]
ws = websocket.create_connection(url, timeout=10, suppress_origin=True)
expr = (
    "({badge:document.getElementById('modelBadge').textContent,"
    "fps:document.getElementById('hudFps').textContent,"
    "state:document.getElementById('bigState').textContent,"
    "status:document.getElementById('status').textContent})"
)
ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                    "params": {"expression": expr, "returnByValue": True}}))
while True:
    msg = json.loads(ws.recv())
    if msg.get("id") == 1:
        print(msg.get("result", {}).get("result", {}).get("value"))
        break
ws.close()
