"""The built-in web page: the animated live map, plus the rendered files (map.png, map.pdf, map.drawio).

It has no login. Keep the port on your LAN, or put it behind your reverse proxy and SSO.
"""
import functools
import http.server
import os
import shutil
import threading


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def start(directory, port):
    old = os.path.join(directory, "classic.html")  # written by earlier versions
    if os.path.exists(old):
        os.remove(old)
    shutil.copyfile(os.path.join(os.path.dirname(__file__), "live.html"), f"{directory}/index.html")
    server = http.server.ThreadingHTTPServer(("0.0.0.0", port), functools.partial(_Quiet, directory=directory))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
