"""Live numbers for the animated map: CPU, memory and traffic from Proxmox, temperature from GPUs,
progress of a training run.

Read every few seconds in the background and written to stats.json. The map itself is only rebuilt
once per `interval`; these numbers never trigger a redraw. A source that's down just goes missing.
"""
import json
import threading
import time
from urllib.parse import urlsplit

from .sources import opener, request_json

EVERY = 10


class Stats:
    def __init__(self, cfg, write, log):
        self.cfg, self.write, self.log = cfg, write, log
        self.targets, self.gpus, self.trainings = {}, [], []
        self.last, self.failed = {}, set()

    def update_targets(self, graph):
        """Which node each number belongs to; called whenever the map is rebuilt."""
        self.targets = {n.extra["pve"]: n.id for n in graph.nodes.values() if n.extra.get("pve")}
        self.gpus = []
        for g in self.cfg["sources"]["gpu"]:
            node = graph.find(g.get("ip") or g.get("name") or "")
            if node is not None and g.get("url"):
                self.gpus.append((node.id, g["url"]))
        self.trainings = []
        for t in self.cfg["sources"]["training"]:
            node = graph.find(t.get("ip") or t.get("name") or "")
            if node is not None and t.get("url"):
                self.trainings.append((node.id, t["url"]))

    def _try(self, name, fn):
        try:
            result = fn()
            self.failed.discard(name)
            return result
        except Exception as e:
            if name not in self.failed:  # say it once, not every ten seconds
                self.log(f"live numbers: {name} unavailable ({e})")
                self.failed.add(name)

    def proxmox(self, out, now):
        c = self.cfg["sources"]["proxmox"]
        auth = {"Authorization": f"PVEAPIToken={c['token_id']}={c['token_secret']}"}
        url = c["url"].rstrip("/") + "/api2/json/cluster/resources"
        for r in request_json(opener(c["verify_tls"]), url, headers=auth)[0]["data"]:
            key = f"node/{r.get('node')}" if r.get("type") == "node" else f"guest/{r.get('vmid')}"
            node_id = self.targets.get(key)
            if not node_id or r.get("status") not in ("online", "running"):
                continue
            s = {"cpu": round(100 * (r.get("cpu") or 0), 1), "mem": r.get("mem") or 0, "maxmem": r.get("maxmem") or 0,
                 "uptime": r.get("uptime") or 0}
            total = (r.get("netin") or 0) + (r.get("netout") or 0)
            if r.get("type") != "node":
                then, before, rate = self.last.get(key, (now, total, 0))
                if total != before and now > then:  # Proxmox refreshes its counters less often than we look
                    rate = max(0, (total - before) / (now - then))
                    then, before = now, total
                elif now - then > 60:
                    rate = 0
                self.last[key] = (then, before, rate)
                s["net"] = round(rate)
            out[node_id] = s

    def gpu(self, out, node_id, url):
        g = request_json(opener(), url, timeout=5)[0]
        out.setdefault(node_id, {})["gpu"] = {k: float(g[k]) for k in ("temp", "util", "mem", "maxmem") if k in g}

    def training(self, out, node_id, url):
        t = request_json(opener(), url, timeout=5)[0]
        if t.get("state") not in ("running", "done"):  # nothing going on: no line on the map
            return
        train = {"state": t["state"], "iter": int(t["iter"]), "loss": float(t["loss"])}
        for key, kind in (("max_iters", int), ("eta", int), ("val_loss", float)):
            if t.get(key) is not None:
                train[key] = kind(t[key])
        out.setdefault(node_id, {})["train"] = train

    def once(self):
        out, now = {}, time.time()
        if self.cfg["sources"]["proxmox"]["enabled"]:
            self._try("Proxmox", lambda: self.proxmox(out, now))
        for node_id, url in self.gpus:
            self._try(f"GPU at {url}", lambda: self.gpu(out, node_id, url))
        for node_id, url in self.trainings:
            self._try(f"Training at {urlsplit(url).hostname}", lambda: self.training(out, node_id, url))
        self.write(json.dumps(out).encode())

    def start(self):
        def loop():
            while True:
                try:
                    self.once()
                except Exception as e:
                    self.log(f"live numbers failed: {e!r}")
                time.sleep(EVERY)
        threading.Thread(target=loop, daemon=True).start()
