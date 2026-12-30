"""The app catalogue of ZimaOS/CasaOS, as built by its own project: one index, then one folder per app.

Everything goes through a cache in data/store/cache, so the store still opens when the source is down,
and browsers load icons from here, not from a third party.
"""
import http.client
import json
import os
import re
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.request

from .recipe import RecipeError

SOURCES = ("https://cdn.jsdelivr.net/gh/IceWhaleTech/CasaOS-AppStore@gh-pages",
           "https://raw.githubusercontent.com/IceWhaleTech/CasaOS-AppStore/gh-pages")
REFRESH = 6 * 3600
LIMIT = 8 * 1024 * 1024
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*(\.[a-z0-9_-]+)+$")
ASSET_RE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9_. -]*\.(svg|png|webp|jpe?g|gif)$")
LANGS = {"de": "de_DE"}


def download(path):
    error = None
    for base in SOURCES:
        try:
            with urllib.request.urlopen(base + path, timeout=15) as r:
                data = r.read(LIMIT + 1)
            if len(data) > LIMIT:
                raise OSError("file too large")
            return data
        except http.client.HTTPException as e:  # cut short
            error = error or OSError(repr(e))
        except OSError as e:  # URLError and timeouts included
            error = e if not isinstance(error, urllib.error.HTTPError) else error
    raise error


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


class Catalogue:
    def __init__(self, directory, fetch=download):
        self.dir, self.fetch = directory, fetch
        self.lock, self.loaded = threading.Lock(), {}

    def _index(self, name):
        """An index file: from memory, else downloaded, else the last good copy."""
        with self.lock:
            when, apps = self.loaded.get(name, (0, None))
            if apps is not None and time.time() - when < REFRESH:
                return apps
            path = os.path.join(self.dir, name)
            try:
                data = self.fetch(f"/{name}")
                fresh = json.loads(data)["apps"]
                apps = {a["id"]: a for a in fresh if ID_RE.match(str(a.get("id")))}
                write(path, data)
                self.loaded[name] = (time.time(), apps)
            except (OSError, ValueError, KeyError, TypeError) as e:
                if apps is None and os.path.exists(path):
                    with open(path, "rb") as f:
                        apps = {a["id"]: a for a in json.load(f)["apps"] if ID_RE.match(str(a.get("id")))}
                if apps is None:
                    raise RecipeError("catalogue", e)
                self.loaded[name] = (time.time() - REFRESH + 300, apps)  # try again in 5 minutes
            return apps

    def apps(self, lang=""):
        """{id: app}, with texts in `lang` where the catalogue has them."""
        apps = self._index("index.json")
        if lang in LANGS:
            try:
                local = self._index(f"index.{LANGS[lang]}.json")
                apps = {i: {**a, **{k: v for k, v in local.get(i, {}).items() if k in ("title", "tagline") and v}}
                        for i, a in apps.items()}
            except RecipeError:
                pass  # English is better than nothing
        return apps

    def get(self, app_id, lang=""):
        app = self.apps(lang).get(app_id)
        if app is None:
            raise RecipeError("unknown", app_id)
        return app

    def file(self, app, name):
        """A file of one app. Cached per version of the app; older versions are thrown away."""
        version = re.sub(r"\W", "", str(app.get("content_hash"))) or "0"
        folder = os.path.join(self.dir, app["id"], version)
        path = os.path.join(folder, name.replace("/", "_"))
        if os.path.exists(path):
            with open(path, "rb") as f:
                return f.read()
        try:
            data = self.fetch(f"/apps/{app['id']}/{urllib.request.quote(name)}")
        except OSError as e:
            raise RecipeError("catalogue", e)
        write(path, data)
        parent = os.path.dirname(folder)
        for old in os.listdir(parent):
            if old != version:
                shutil.rmtree(os.path.join(parent, old), ignore_errors=True)
        return data

    def recipe(self, app):
        try:
            return self.file(app, "docker-compose.yml").decode("utf8")
        except UnicodeDecodeError as e:
            raise RecipeError("recipe", e)

    def meta(self, app, lang=""):
        meta = {}
        for name in ["meta.json"] + ([f"meta.{LANGS[lang]}.json"] if lang in LANGS else []):
            try:
                found = json.loads(self.file(app, name))
                meta.update({k: v for k, v in found.items() if v})
            except (RecipeError, ValueError, AttributeError):
                pass  # not every app has every language
        return meta

    def asset(self, app_id, name):
        if not ASSET_RE.match(name):
            raise RecipeError("unknown", name)
        return self.file(self.get(app_id), f"assets/{name}")
