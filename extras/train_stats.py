#!/usr/bin/env python3
"""Shows how far a nanoGPT training run is, as JSON, for rackglow. Needs only Python; it just reads the log.

  python3 train_stats.py train.log 192.168.1.30 9102     listen on this address only (use your LAN or VPN address)
  python3 train_stats.py train.log 192.168.1.30 9102 30000   if the log doesn't say how many steps there are

The log is what train.py prints, e.g. `python3 train.py ... > train.log 2>&1`.
"""
import json
import os
import re
import statistics
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

CHUNK = 256 * 1024   # the start says how many steps there are, the end says where it is now
QUIET = 300          # seconds without a new line before a run counts as stopped (evaluation takes a while)


def read(path, max_iters=None, now=None):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        head = f.read(CHUNK)
        f.seek(max(0, size - CHUNK))
        tail = f.read()
    head, tail = head.decode("utf8", "replace"), tail.decode("utf8", "replace")
    steps = re.findall(r"^iter (\d+): loss ([\d.]+), time ([\d.]+)ms", tail, re.M)
    if not steps:
        raise ValueError("no training steps in the log yet")
    planned = re.findall(r"^(?:Overriding: )?max_iters\s*=\s*(\d+)", head, re.M)
    total = max_iters or (int(planned[-1]) if planned else None)
    step, loss = int(steps[-1][0]), float(steps[-1][1])
    out = {"iter": step, "loss": loss}
    checks = re.findall(r"^step \d+: train loss [\d.]+, val loss ([\d.]+)", tail, re.M)
    if checks:
        out["val_loss"] = float(checks[-1])
    quiet = (now if now is not None else time.time()) - os.path.getmtime(path)
    if total:
        out["max_iters"] = total
    if total and step >= total:
        out["state"] = "done"
    elif quiet < QUIET:
        out["state"] = "running"
        if total:  # the median skips the slow steps that include an evaluation
            out["eta"] = round((total - step) * statistics.median_low(float(s[2]) for s in steps[-20:]) / 1000)
    else:
        out["state"] = "idle"
    return out


def handler(path, max_iters):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            try:
                code, body = 200, read(path, max_iters)
            except Exception:
                code, body = 503, {"error": "no training log to read"}
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass
    return Handler


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    HTTPServer((sys.argv[2], int(sys.argv[3])), handler(sys.argv[1], int(sys.argv[4]) if len(sys.argv) == 5 else None)).serve_forever()
