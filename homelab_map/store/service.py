"""Installs, starts, stops and removes store apps with docker compose. One job at a time.

data/store/apps/<name>/ holds the compose file and app.json of every installed app. Compose talks to
Docker through its own socket proxy (docker-store-proxy); the map itself keeps using the read-only one.
"""
import collections
import hmac
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse

from ..config import redact
from ..sources.docker import DockerClient
from . import existing, own, recipe
from .catalogue import Catalogue, write
from .recipe import RecipeError

ARCH = {"x86_64": "amd64", "aarch64": "arm64", "armv7l": "arm"}
JOB_LIMIT = 45 * 60        # seconds; big images on slow lines take a while
TRIES, PAUSE = 5, 60       # wrong passwords per address before it has to wait, and how long


def compose(args, env, on_line, limit=JOB_LIMIT):
    """Run docker compose; the exit code. The environment is only what's given: recipes may name any
    variable, and this container's hold passwords."""
    p = subprocess.Popen(["docker", "compose", "--progress", "json", *args], env=env, text=True, errors="replace",
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    timer = threading.Timer(limit, p.kill)
    timer.start()
    try:
        for line in p.stdout:
            on_line(line.rstrip())
        return p.wait()
    finally:
        timer.cancel()


class Store:
    def __init__(self, cfg, log=print, catalogue=None, run=compose, client=None):
        self.cfg = cfg["store"]
        self.dir = os.path.join(cfg["data_dir"], "store")
        os.makedirs(os.path.join(self.dir, "apps"), exist_ok=True)
        self.log, self.run = log, run
        self.hide = set(cfg["containers"]["hide"])
        self.catalogue = catalogue or Catalogue(os.path.join(self.dir, "cache"))
        self.client = client or DockerClient(self.cfg["endpoint"])
        self.folder = "/" + str(self.cfg["folder"]).strip("/")
        self.host = self._host(cfg["sources"]["docker"]["hosts"])
        self.lock, self.job, self.failed = threading.Lock(), None, {}

    @staticmethod
    def _host(hosts):
        """The address of the machine apps are installed on, if the config tells."""
        here = [h for h in hosts if urllib.parse.urlparse(h.get("endpoint", "")).hostname == "docker-proxy"
                or str(h.get("endpoint", "")).startswith("unix:")]
        return str((here or [{}])[0].get("ip") or "")

    # ---- password --------------------------------------------------------------------------------
    def login(self, password, address):
        with self.lock:
            now = time.time()
            self.failed = {a: f for a, f in self.failed.items() if now - f[1] < PAUSE}
            count = self.failed.get(address, (0, 0))[0]
            if count >= TRIES:
                raise RecipeError("wait")
            if not hmac.compare_digest(str(password).encode("utf8", "replace"), str(self.cfg["password"]).encode()):
                self.failed[address] = (count + 1, now)
                raise RecipeError("password")
            self.failed.pop(address, None)

    # ---- what's there ----------------------------------------------------------------------------
    def _containers(self):
        try:
            return self.client.containers()
        except Exception as e:
            raise RecipeError("docker", redact(e)[:200])

    def _networks(self):
        try:
            return {n["Name"] for n in self.client.get("/networks")}
        except Exception as e:
            raise RecipeError("docker", redact(e)[:200])

    def _records(self):
        out = {}
        root = os.path.join(self.dir, "apps")
        for name in sorted(os.listdir(root)):
            try:
                with open(os.path.join(root, name, "app.json"), encoding="utf8") as f:
                    out[name] = json.load(f)
            except (OSError, ValueError):
                pass
        return out

    def status(self):
        problem, containers = None, []
        try:
            containers = self._containers()
        except RecipeError as e:
            problem = {"error": e.code, "detail": e.detail}
        states, main = collections.defaultdict(list), collections.defaultdict(list)
        names = collections.defaultdict(list)
        for c in containers:
            labels = c.get("Labels") or {}
            names[labels.get("com.docker.compose.project")] += [n.lstrip("/") for n in c.get("Names") or []]
            for group in [states] + [main] * ("rackglow.main" in labels):
                group[labels.get("com.docker.compose.project")].append(c.get("State"))
        apps = []
        records = self._records()
        for name, r in records.items():
            found = main.get(recipe.project(name)) or states[recipe.project(name)]
            state = "unknown" if problem else next((s for s in ("restarting", "running") if s in found), "stopped")
            apps.append({"name": name, "id": r["id"], "title": r["title"], "web": r["web"], "state": state,
                         "own": bool(r.get("own")), "images": r.get("images") or [],
                         "containers": names[recipe.project(name)]})
        return {"apps": apps, "job": self.job, "host": self.host, "problem": problem,
                "own": bool(self.cfg["own_containers"]), "folder": self.folder,
                "manage": bool(self.cfg["manage_containers"]),
                "others": existing.listed(containers, records, self.hide) if self.cfg["manage_containers"] else []}

    def list(self, lang):
        keep = ("id", "title", "tagline", "category")
        arch = self._arch()
        return [{**{k: a.get(k) or "" for k in keep}, "icon": str(a.get("icon") or "").rsplit("/", 1)[-1],
                 "fits": self._fits(a, arch)} for a in self.catalogue.apps(lang).values()]

    def _arch(self):
        try:
            arch = self.client.get("/version").get("Arch", "")
            return ARCH.get(arch, arch)
        except Exception:
            return ""

    @staticmethod
    def _fits(app, arch):
        return not arch or not app.get("architectures") or arch in app["architectures"]

    @staticmethod
    def _busy(containers):
        return {(p["PublicPort"], p.get("Type", "tcp")) for c in containers for p in c.get("Ports") or [] if p.get("PublicPort")}

    def app(self, app_id, lang):
        app = self.catalogue.get(app_id, lang)
        doc = recipe.parse(self.catalogue.recipe(app))
        meta = self.catalogue.meta(app, lang)
        try:
            busy = sorted(self._busy(self._containers()))
        except RecipeError:
            busy = []  # said in the status already
        tips = meta.get("tips") or {}
        tips = tips.get("before_install", tips) if isinstance(tips, dict) else tips
        return {**recipe.describe(doc, self.folder), "id": app_id, "hash": app.get("content_hash"),
                "title": app.get("title") or app_id, "tagline": app.get("tagline") or "",
                "icon": str(app.get("icon") or "").rsplit("/", 1)[-1],
                "version": app.get("version") or meta.get("version") or "", "developer": app.get("developer") or "",
                "fits": self._fits(app, self._arch()), "busy": busy,
                "description": str(meta.get("description") or ""), "tips": _text(tips),
                "website": str(meta.get("website") or meta.get("repo") or ""),
                "screens": [str(s).rsplit("/", 1)[-1] for s in meta.get("screenshot_link") or []][:6]}

    # ---- changes ---------------------------------------------------------------------------------
    def install(self, req):
        app = self.catalogue.get(str(req.get("id")))
        if req.get("hash") != app.get("content_hash"):
            raise RecipeError("changed")
        if not self._fits(app, self._arch()):
            raise RecipeError("arch")
        doc = recipe.parse(self.catalogue.recipe(app))
        name, title = doc["name"], str(app.get("title") or doc["name"])
        wanted, networks = set(recipe.container_names(doc)), set(recipe.network_names(doc))
        text, web = recipe.build(doc, app["id"], title, _dict(req, "ports"), _dict(req, "folders"),
                                 _dict(req, "env"), self.folder)
        self._put("install", name, {"id": app["id"], "title": title, "version": app.get("version")},
                  text, web, wanted, networks)

    def create(self, req):
        """A container of the user's own, from the form or a compose file. Lives next to the store's apps."""
        if not self.cfg["own_containers"]:
            raise RecipeError("unknown", "create")
        doc, title, risks = own.read(req, {k: v for k, v in self._env("").items() if k in ("TZ", "PUID", "PGID")}, self.folder)
        accepted = req.get("accept") if isinstance(req.get("accept"), list) else []
        if any(r not in accepted for r in risks):
            raise RecipeError("risks", risks=risks)
        name, wanted, networks = doc["name"], set(recipe.container_names(doc)), set(recipe.network_names(doc))
        images = [str(s.get("image") or "") for s in doc["services"].values()]
        if not all(images):
            raise RecipeError("image")
        try:  # paths are kept as typed: nothing to move from /DATA here
            text, web = recipe.build(doc, f"own:{name}", title, keep=("homelab-map.group", "homelab-map.hide"))
        except (AttributeError, KeyError, TypeError, ValueError, IndexError) as e:
            raise RecipeError("recipe", e)
        self._put("create", name, {"id": f"own:{name}", "title": title, "version": None, "own": True, "images": images},
                  text, web, wanted, networks)

    def _put(self, action, name, record, text, web, wanted, networks):
        """Write the files of a new app and start it, unless it would get in the way of something."""
        with self.lock:
            self._idle()
            containers = self._containers()
            joined = networks & self._networks() if networks else None
            if name in self._records():
                raise RecipeError("installed", self._records()[name]["title"])
            for c in containers:
                if (c.get("Labels") or {}).get("com.docker.compose.project") == recipe.project(name):
                    raise RecipeError("container", (c.get("Names") or [recipe.project(name)])[0].lstrip("/"))
                taken = wanted & {n.lstrip("/") for n in c.get("Names") or []}
                if taken:
                    raise RecipeError("container", min(taken))
            if joined:  # compose would join it: other stacks' containers, or the Docker proxy, would be in reach
                raise RecipeError("network", min(joined))
            clash = set(map(tuple, web.pop("ports"))) & self._busy(containers)
            if clash:
                raise RecipeError("port_busy", ", ".join(str(p) for p, _ in sorted(clash)))
            folder = os.path.join(self.dir, "apps", name)
            write(os.path.join(folder, "docker-compose.yml"), text.encode())
            write(os.path.join(folder, "app.json"), json.dumps({**record, "web": web}, ensure_ascii=False).encode())
            self._start(action, name, record["title"], record["id"])

    def change(self, action, req):
        with self.lock:
            self._idle()
            if "container" in req:
                return self._manage(action, req)
            name = str(req.get("name"))
            record = self._records().get(name)
            if not record:
                raise RecipeError("unknown", name)
            self._start(action, name, record["title"], record["id"])

    def _manage(self, action, req):
        """A container that was there before. Only what the page lists, and only while that is switched on."""
        if not self.cfg["manage_containers"]:
            raise RecipeError("unknown", str(req.get("name"))[:100])
        found = existing.pick(existing.listed(self._containers(), self._records(), self.hide), req)
        if action == "stop":
            try:
                gone = existing.vanishes(self.client, found["id"])
            except Exception as e:
                raise RecipeError("docker", redact(e)[:200])
            if gone:
                raise RecipeError("vanishes", found["name"])
        self._start(action, found["name"], found["name"], found["id"])

    def _idle(self):
        if self.job and self.job["state"] == "busy":
            raise RecipeError("busy", self.job["title"])

    def _start(self, action, name, title, app_id):
        self.job = {"action": action, "name": name, "title": title, "id": app_id, "state": "busy",
                    "phase": "", "percent": None, "error": "", "n": (self.job or {}).get("n", 0) + 1}
        self.log(f"store: {action} {title}")
        threading.Thread(target=self._work, args=(self.job,), daemon=True).start()

    def _work(self, job):
        name, folder = job["name"], os.path.join(self.dir, "apps", job["name"])
        error = ""
        try:
            if job["id"].startswith(existing.PREFIX):
                error = existing.act(self.client, job["action"], job["id"])
            elif job["action"] in ("install", "create"):
                # an own image may only exist on this machine: there, only fetch what's missing
                pull = ["pull"] if job["action"] == "install" else ["pull", "--policy", "missing"]
                error = self._compose(job, "pull", *pull) or self._compose(job, "up", "up", "-d")
                if error:  # leave nothing half-installed behind; its folders stay
                    left = self._compose({}, "", "down")
                    if left:  # stays in the list, so it can be removed there
                        error += "\n" + left
                    else:
                        shutil.rmtree(folder, ignore_errors=True)
            elif job["action"] == "start":
                error = self._compose(job, "up", "up", "-d")
            elif job["action"] == "stop":
                error = self._compose(job, "stop", "stop")
            else:
                error = self._compose(job, "down", "down")
                if not error:
                    shutil.rmtree(folder)
        except Exception as e:
            error = repr(e)
        error = redact(error)[-600:]
        self.log(f"store: {job['action']} {job['title']}: {'failed: ' + error if error else 'done'}")
        job.update(error=error, phase="", percent=None, state="failed" if error else "done")

    def _compose(self, job, phase, *args):
        """'' when it worked, else what went wrong."""
        name = job.get("name") or self.job["name"]
        job.update(phase=phase, percent=None)
        layers, said = {}, collections.deque(maxlen=8)

        def on_line(line):
            try:
                event = json.loads(line)
                assert isinstance(event, dict)
            except (ValueError, AssertionError):
                said.append(line)
                return
            if event.get("status") == "Error" or event.get("error") or event.get("level") in ("error", "fatal"):
                said.append(" ".join(str(event[k]) for k in ("id", "text", "details", "message", "msg") if event.get(k)))
            if phase == "pull" and event.get("parent_id"):
                # downloading is most of the wait: unpacking starts at 80 %
                done = event.get("status") == "Done" and event.get("text") != "Download complete"
                part = 100 if done else 80 if event.get("text") in ("Download complete", "Extracting") else .8 * (event.get("percent") or 0)
                key = event["parent_id"], event.get("id")
                layers[key] = max(part, layers.get(key, 0))
                job["percent"] = max(job.get("percent") or 0, int(sum(layers.values()) / len(layers)))
        code = self.run(["-p", recipe.project(name), "-f", os.path.join(self.dir, "apps", name, "docker-compose.yml"), *args],
                        self._env(name), on_line)
        if code:
            return "\n".join(s for s in said if s.strip()) or f"docker compose {args[0]}: exit code {code}"
        return ""

    def _env(self, name):
        home = os.path.join(self.dir, "docker")
        os.makedirs(home, exist_ok=True)
        return {"PATH": os.environ.get("PATH", ""), "HOME": home, "DOCKER_CONFIG": home,
                "DOCKER_HOST": self.cfg["endpoint"], "AppID": name, "TZ": os.environ.get("TZ") or "UTC",
                "PUID": str(self.cfg["puid"]), "PGID": str(self.cfg["pgid"])}


def _dict(req, key):
    value = req.get(key)
    return value if isinstance(value, dict) else {}


def _text(tips):
    """Tips are plain text or {language: text}."""
    if isinstance(tips, dict):
        tips = tips.get("en_US") or next((v for v in tips.values() if isinstance(v, str)), "")
    return re.sub(r"\n{3,}", "\n\n", str(tips or "")).strip()
