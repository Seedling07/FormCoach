"""Print phone WebView capabilities via CDP."""

import json
import sys

import websocket

url = sys.argv[1]
ws = websocket.create_connection(url, timeout=10, suppress_origin=True)
expr = (
    "({gpu:!!navigator.gpu,"
    "webgl2:!!document.createElement('canvas').getContext('webgl2'),"
    "ua:navigator.userAgent,"
    "cores:navigator.hardwareConcurrency,"
    "deviceMemory:navigator.deviceMemory})"
)
ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                    "params": {"expression": expr, "returnByValue": True}}))
while True:
    msg = json.loads(ws.recv())
    if msg.get("id") == 1:
        print(msg.get("result", {}).get("result", {}).get("value"))
        break
ws.close()
