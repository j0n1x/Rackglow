"""The built-in web page: the animated live map, plus the rendered files (map.png, map.pdf, map.drawio).

It has no login. Keep the port on your LAN, or put it behind your reverse proxy and SSO. Only the app
store (off by default) can change something, and every change needs its password.
"""
import functools
import http.server
import json
import os
import shutil
import threading
import urllib.parse

from ..store.recipe import RecipeError

TYPES = {"svg": "image/svg+xml", "png": "image/png", "webp": "image/webp", "jpg": "image/jpeg", "jpeg": "image/jpeg",
         "gif": "image/gif"}
API = "/api/store/"
STORE_FILES = ("store.css", "store.js")


class _Quiet(http.server.SimpleHTTPRequestHandler):
    timeout = 60

    def __init__(self, *args, store=None, **kw):
        self.store, self.cache = store, "no-store"
        super().__init__(*args, **kw)

    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", self.cache)
        super().end_headers()

    def do_GET(self):
        if self.store and self.path.startswith(API):
            return self._api(self._read)
        super().do_GET()

    def do_POST(self):
        if not (self.store and self.path.startswith(API)):
            return self.send_error(404)
        self._api(self._change)

    # ---- the app store ---------------------------------------------------------------------------
    def _api(self, answer):
        url = urllib.parse.urlparse(self.path)
        query = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        try:
            code, body = 200, answer(url.path[len(API):], query)
        except RecipeError as e:
            code = {"password": 403, "wait": 429, "unknown": 404}.get(e.code, 409)
            body = {"error": e.code, "detail": e.detail, **({"risks": e.risks} if e.risks else {})}
        if body is None:
            return
        self._send(code, "application/json", json.dumps(body, ensure_ascii=False).encode())

    def _send(self, code, kind, data):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; sandbox")  # an SVG is only a picture
        self.end_headers()
        self.wfile.write(data)

    def _read(self, what, query):
        lang = query.get("lang", "")
        if what == "status":
            return self.store.status()
        if what == "apps":
            return self.store.list(lang)
        if what == "app":
            return self.store.app(query.get("id", ""), lang)
        if what == "asset":
            name = query.get("file", "")
            data = self.store.catalogue.asset(query.get("id", ""), name)
            self.cache = "max-age=86400"
            self._send(200, TYPES[name.rsplit(".", 1)[-1]], data)
            return None
        raise RecipeError("unknown", what)

    def _change(self, what, query):
        # Other sites can't send this content type without asking first, and that is never allowed here
        length = self.headers.get("Content-Length", "")
        if self.headers.get_content_type() != "application/json" or not length.isdigit() or int(length) > 65536:
            self.close_connection = True
            raise RecipeError("request")
        try:
            req = json.loads(self.rfile.read(int(length)))
        except ValueError:
            raise RecipeError("request")
        if not isinstance(req, dict):
            raise RecipeError("request")
        if what not in ("install", "update", "create", "start", "stop", "remove"):
            raise RecipeError("unknown", what)
        self.store.login(req.get("password", ""), self.client_address[0])
        if what == "install":
            self.store.install(req)
        elif what == "create":
            self.store.create(req)
        elif what == "update":
            self.store.update(req)
        else:
            self.store.change(what, req)
        return self.store.status()


def start(directory, port, store=None):
    old = os.path.join(directory, "classic.html")  # written by earlier versions
    if os.path.exists(old):
        os.remove(old)
    here = os.path.dirname(__file__)
    with open(os.path.join(here, "live.html"), encoding="utf8") as f:
        page = f.read()
    for name in STORE_FILES:
        if store:
            shutil.copyfile(os.path.join(here, name), os.path.join(directory, name))
        elif os.path.exists(os.path.join(directory, name)):
            os.remove(os.path.join(directory, name))
    if store:
        page = page.replace("</head>", '<link rel="stylesheet" href="store.css"></head>', 1)
        page = page.replace("</body>", '<script src="store.js"></script></body>', 1)
    with open(os.path.join(directory, "index.html"), "w", encoding="utf8") as f:
        f.write(page)
    handler = functools.partial(_Quiet, directory=directory, store=store)
    server = http.server.ThreadingHTTPServer(("0.0.0.0", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
