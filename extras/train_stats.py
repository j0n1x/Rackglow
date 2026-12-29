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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HEAD, TAIL = 256 * 1024, 4 * 1024 * 1024   # a log is far smaller; of a huge one, the start and the end are read
QUIET = 300   # seconds without a new line before a run counts as stopped, when the process can't be seen
LINE = re.compile(r"^(?:(?:Overriding: )?max_iters\s*=\s*(\d+)|iter (\d+): loss ([\d.]+), time ([\d.]+)ms"
                  r"|step \d+: train loss [\d.]+, val loss ([\d.]+))", re.M)


def writing(path):
    """Is a program still writing to the log? None if that can't be seen (not Linux, or someone else's process)."""
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return None
    seen = None
    for pid in pids:
        try:
            for fd in os.listdir(f"/proc/{pid}/fd"):
                if os.path.samefile(f"/proc/{pid}/fd/{fd}", path):
                    with open(f"/proc/{pid}/fdinfo/{fd}") as f:
                        flags = int(re.search(r"^flags:\s*(\d+)", f.read(), re.M).group(1), 8)
                    if flags & 3:   # opened for writing, so not someone just watching it with tail
                        return True
            seen = False
        except (OSError, AttributeError, ValueError):
            continue
    return seen


def read(path, max_iters=None, now=None, alive=writing):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        text = f.read(HEAD if size > HEAD + TAIL else size)
        if size > HEAD + TAIL:
            f.seek(size - TAIL)
            text += b"\n" + f.read()
    # Only the last run in the log counts: a new one starts with its settings, or with the steps going back down.
    total, steps, val = None, [], None
    for planned, step, loss, ms, check in LINE.findall(text.decode("utf8", "replace")):
        if planned:
            total, steps, val = int(planned), [], None
        elif step:
            if steps and int(step) < steps[-1][0]:
                total, steps, val = None, [], None
            steps.append((int(step), float(loss), float(ms)))
        else:
            val = float(check)
    if not steps:
        raise ValueError("no training steps in the log yet")
    total = max_iters or total
    step, loss = steps[-1][0], steps[-1][1]
    out = {"iter": step, "loss": loss}
    if val is not None:
        out["val_loss"] = val
    if total:
        out["max_iters"] = total
    # The last step is only printed if it falls on a logging step, so "at the end" means within one logging gap of it.
    gap = step - steps[-2][0] if len(steps) > 1 else 1
    at_end = bool(total) and step + gap > total
    busy = alive(path)
    if busy is None:
        busy = not at_end and (now if now is not None else time.time()) - os.path.getmtime(path) < QUIET
    if busy:
        out["state"] = "running"
        if total and not at_end:  # "time" is per step; the middle value skips the slow steps that include an evaluation
            out["eta"] = round((total - step) * statistics.median_low(s[2] for s in steps[-20:]) / 1000)
    else:
        out["state"] = "done" if at_end else "idle"
    return out


def handler(path, max_iters):
    class Handler(BaseHTTPRequestHandler):
        timeout = 5   # a caller that connects and then says nothing can't hold things up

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
    ThreadingHTTPServer((sys.argv[2], int(sys.argv[3])), handler(sys.argv[1], int(sys.argv[4]) if len(sys.argv) == 5 else None)).serve_forever()
