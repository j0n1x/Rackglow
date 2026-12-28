#!/usr/bin/env python3
"""Shows an NVIDIA GPU's temperature and load as JSON, for rackglow. Needs only Python and nvidia-smi.

  python3 gpu_stats.py 192.168.1.30 9101     listen on this address only (use your LAN or VPN address)
"""
import json
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer


def read():
    line = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu,utilization.gpu,memory.used,memory.total",
                           "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5, check=True).stdout
    values = [float(v) for v in line.splitlines()[0].split(",")]
    return dict(zip(("temp", "util", "mem", "maxmem"), values))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            code, body = 200, read()
        except Exception:
            code, body = 503, {"error": "nvidia-smi gave no answer"}
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    HTTPServer((sys.argv[1], int(sys.argv[2])), Handler).serve_forever()
