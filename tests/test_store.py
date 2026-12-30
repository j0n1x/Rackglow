import copy
import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import yaml

from homelab_map import config
from homelab_map.config import ConfigError, DEFAULTS
from homelab_map.model import Graph
from homelab_map.outputs import web
from homelab_map.sources import docker
from homelab_map.store import existing, own, recipe
from homelab_map.store.catalogue import Catalogue
from homelab_map.store.recipe import RecipeError
from homelab_map.store.service import Store

RECIPE = """
name: demo
services:
  db:
    image: postgres:17
    environment: [POSTGRES_PASSWORD=change-me, ANSWER=yes]
    volumes: ["/DATA/AppData/$AppID/db:/var/lib/postgresql/data"]
  web:
    image: demo/web:1.0
    container_name: demo
    environment: {MODE: yes, PUID: $PUID, UMASK: 022, HASH: a$$b}
    ports:
      - {target: 80, published: "8097", protocol: tcp}
      - 22:22
      - 5000-5001:5000-5001/udp
    volumes:
      - {type: bind, source: /DATA/AppData/$AppID/config, target: /config}
      - {type: bind, source: /etc/localtime, target: /etc/localtime}
      - cache:/cache
volumes: {cache: {}}
x-casaos: {id: org.example.demo, main: web, port_map: "8097", scheme: https, index: /admin}
"""


def build(text=RECIPE, **kw):
    text, web_ = recipe.build(recipe.parse(text), "org.example.demo", "Demo", **kw)
    return yaml.load(text, recipe._Loader), web_


class Recipe(unittest.TestCase):
    def code(self, code, fn, *args, **kw):
        with self.assertRaises(RecipeError) as e:
            fn(*args, **kw)
        self.assertEqual(e.exception.code, code)

    def test_form_shows_ports_folders_and_settings(self):
        d = recipe.describe(recipe.parse(RECIPE), "/srv/apps")
        self.assertEqual([(p["key"], p["port"], p["target"], p["proto"]) for p in d["ports"]],
                         [("web/0", "8097", "80", "tcp"), ("web/1", "22", "22", "tcp"), ("web/2", "5000-5001", "5000-5001", "udp")])
        self.assertEqual([f["path"] for f in d["folders"]], ["/srv/apps/AppData/demo/db", "/srv/apps/AppData/demo/config"])
        self.assertIn({"key": "db/ANSWER", "name": "ANSWER", "service": "db", "value": "yes"}, d["env"])
        self.assertEqual(d["risks"], [])

    def test_own_values_end_up_in_the_compose_file(self):
        doc, where = build(ports={"web/0": "9000", "web/2": "6000-6001"}, folders={"web/0": "/mnt/big/config/"},
                           env={"db/POSTGRES_PASSWORD": "pa$$w$ord"})
        s = doc["services"]
        self.assertEqual((s["web"]["ports"][0]["published"], s["web"]["ports"][1:]), ("9000", ["22:22", "6000-6001:5000-5001/udp"]))
        self.assertEqual(s["web"]["volumes"][0]["source"], "/mnt/big/config")
        self.assertEqual(s["web"]["volumes"][2], "cache:/cache")
        self.assertEqual(s["db"]["volumes"], ["/DATA/AppData/demo/db:/var/lib/postgresql/data"])
        self.assertEqual(s["db"]["environment"], {"POSTGRES_PASSWORD": "pa$$$$w$$ord", "ANSWER": "yes"})
        self.assertEqual(s["web"]["environment"], {"MODE": "yes", "PUID": "$PUID", "UMASK": "022", "HASH": "a$$b"})
        self.assertEqual((where["port"], where["scheme"], where["path"]), ("9000", "https", "/admin"))
        self.assertEqual((doc["name"], s["web"]["labels"]["homelab-map.port"]), ("rackglow-demo", "9000"))
        self.assertNotIn("rackglow.main", s["db"]["labels"])

    def test_bad_values_are_refused(self):
        for v in ("0", "70000", "80;", "", "80-81", None):
            self.code("port", build, ports={"web/0": v})
        for v in ("relative", "/a/../etc", "/", "/a:b", "/a$HOME", "/a\nb"):
            self.code("folder", build, folders={"web/0": v})
        self.code("port_twice", build, ports={"web/0": "22"})

    def test_recipes_cannot_read_files_or_run_programs_in_the_maps_container(self):
        for extra in ("env_file: /config/config.yaml", "build: .", "extends: {file: /etc/passwd, service: a}",
                      "provider: {type: evil}", "secrets: [a]", "label_file: /x"):
            self.code("recipe", recipe.parse, f"name: a\nservices:\n  a:\n    image: x\n    {extra}\n")
        base = "name: a\nservices: {a: {image: x}}\n"
        for extra in ("include: [/x.yml]", "secrets: {a: {file: /x}}", "configs: {a: {file: /x}}", "configs: {a: {environment: X}}"):
            self.code("recipe", recipe.parse, base + extra)
        for text in ("", "[]", "name: a", "name: ../a\nservices: {a: {image: x}}", "a: [", "name: a\nservices: {a: x}"):
            self.code("recipe", recipe.parse, text)

    def test_recipes_cannot_get_around_the_warnings_or_into_other_stacks(self):
        service = "name: a\nservices: {a: {image: x, %s}}\n"
        for extra in (
                # compose fills these in only after the risks were worked out
                'network_mode: "${X:-host}"', 'volumes: [{type: "${X:-bind}", source: /etc, target: /h}]',
                'volumes: ["/DATA/${X:-../etc}:/h"]', 'volumes: ["/DATA/.$X./etc:/h"]', 'privileged: "$X"',
                # $AppID is the recipe's own name, so it can be any word
                "pid: $AppID", 'network_mode: "container:${AppID}"', "network_mode: $AppID", "uts: $AppID",
                "runtime: evil",
                # relative to the compose file, so they end up anywhere
                'volumes: [{type: bind, source: x/../../../etc, target: /h}]', 'volumes: ["./x:/h"]', 'volumes: ["~/x:/h"]',
                "volumes: [{type: image, source: x, target: /h}]",
                # another container's network is how the Docker write proxy is reached
                'network_mode: "container:homelab-map"', 'network_mode: homelab-map_store', 'pid: "container:homelab-map"', 'ipc: "container:homelab-map"',
                # compose reads this file where it runs, which is the map's container
                'security_opt: ["seccomp:/config/config.yaml"]', 'security_opt: [seccomp=/data/x.json]'):
            self.code("recipe", recipe.parse, service % extra)
        base = service % "networks: [n]"
        for extra in ("networks: {n: {external: true, name: rackglow_store}}", "networks: {n: {driver: macvlan}}",
                      "networks: {n: {driver_opts: {parent: eth0}}}", 'networks: {n: {name: "${X:-rackglow_store}"}}',
                      "volumes: {v: {external: true}}", "volumes: {v: {name: other_db}}",
                      "networks: {n: {name: $TZ}}", "networks: {n: {name: $AppID}}", "volumes: {v: {driver: plugin}}"):
            self.code("recipe", recipe.parse, base + extra)
        for fine in ('user: "$PUID:${PGID}"', "security_opt: [seccomp:unconfined, no-new-privileges:true]",
                     'environment: {A: "${B:-c}"}', "network_mode: bridge", "network_mode: host", 'network_mode: "service:a"'):
            recipe.parse(service % fine)

    def test_recipes_cannot_set_the_maps_own_labels(self):
        doc, _ = build("name: a\nservices: {a: {image: x}, b: {image: x, labels: [homelab-map.hide=true, rackglow.main=1, a.b=c]}}")
        self.assertEqual(doc["services"]["b"]["labels"], {"a.b": "c", "rackglow.app": "org.example.demo"})

    def test_graphics_cards_count_as_a_device(self):
        for extra in ("gpus: all", "runtime: nvidia", "deploy: {resources: {reservations: {devices: [{driver: nvidia, capabilities: [gpu]}]}}}"):
            doc = recipe.parse("name: a\nservices: {a: {image: x, %s}}" % extra)
            self.assertEqual(recipe.risks(doc), [["device", "GPU"]])

    def test_far_reaching_rights_are_listed(self):
        doc = recipe.parse("""
name: a
services:
  a:
    image: x
    privileged: true
    network_mode: host
    pid: host
    cap_add: [NET_ADMIN]
    devices: ["/dev/dri:/dev/dri"]
    volumes: ["/var/run/docker.sock:/var/run/docker.sock", "/:/host:ro", "/DATA/../etc:/x"]
""")
        self.assertEqual([r[0] for r in recipe.risks(doc)],
                         ["privileged", "hostnet", "hostns", "cap", "device", "docker", "docker", "path"])

    # ---- updates: what the user has now goes into the new recipe ----
    def carry(self, new, old=RECIPE, **own):
        """(compose file, lost) after installing `old` with the user's `own` values and updating to `new`."""
        installed, _ = recipe.build(recipe.parse(old), "org.example.demo", "Demo", **own)
        new = recipe.parse(new)
        ports, folders, lost = recipe.carry(new, recipe.parse(old), recipe.parse(installed))
        text, _ = recipe.build(new, "org.example.demo", "Demo", ports, folders)
        return yaml.load(text, recipe._Loader), lost

    def test_update_keeps_ports_folders_and_settings(self):
        new = (RECIPE.replace("web:1.0", "web:2.0").replace('"8097"', '"8100"').replace("change-me", "other-default")
               .replace("MODE: yes,", "MODE: yes, FRESH: 1,").replace("$AppID/config", "$AppID/conf"))
        doc, lost = self.carry(new, ports={"web/2": "6000-6001"}, folders={"web/0": "/mnt/big"}, env={"web/MODE": "a$b"})
        s = doc["services"]
        self.assertEqual(s["web"]["image"], "demo/web:2.0")
        self.assertEqual((s["web"]["ports"][0]["published"], s["web"]["ports"][2]), ("8097", "6000-6001:5000-5001/udp"))
        self.assertEqual((s["web"]["volumes"][0]["source"], s["db"]["volumes"]), ("/mnt/big", ["/DATA/AppData/demo/db:/var/lib/postgresql/data"]))
        self.assertEqual(s["web"]["environment"], {"MODE": "a$$b", "FRESH": "1", "PUID": "$PUID", "UMASK": "022", "HASH": "a$$b"})
        self.assertEqual(s["db"]["environment"]["POSTGRES_PASSWORD"], "change-me")  # its data was made with this one
        self.assertEqual(lost, [])

    def test_update_follows_renamed_services_and_moved_targets(self):
        old = """
name: demo
services:
  db: {image: "postgres:17", volumes: ["/DATA/AppData/demo/db:/var/lib/postgresql/data"]}
  app: {image: "x:1", container_name: demo, environment: {DB: "db:5432", KEEP: a}, ports: ["80:80"], volumes: ["/DATA/AppData/demo:/data"]}
"""
        new = """
name: demo
services:
  init: {image: "busybox:1", volumes: ["/DATA/AppData/demo:/x"]}
  postgres: {image: "postgres:18", volumes: ["/DATA/AppData/demo/db:/var/lib/postgresql"]}
  web: {image: "y:2", container_name: demo, environment: {DB: "postgres:5432", KEEP: b}, ports: ["80:8080"], volumes: ["/DATA/AppData/demo:/data"]}
"""
        doc, lost = self.carry(new, old, ports={"app/0": "9000"}, folders={"db/0": "/mnt/db", "app/0": "/mnt/app"})
        s = doc["services"]
        self.assertEqual((s["web"]["ports"], s["web"]["volumes"]), (["9000:8080"], ["/mnt/app:/data"]))
        self.assertEqual((s["init"]["volumes"], s["postgres"]["volumes"]), (["/mnt/app:/x"], ["/mnt/db:/var/lib/postgresql"]))
        self.assertEqual(s["web"]["environment"], {"DB": "postgres:5432", "KEEP": "a"})
        self.assertEqual(lost, [])

    def test_update_says_what_has_no_place_any_more(self):
        new = "name: demo\nservices: {web: {image: 'demo/web:2'}}\n"
        _, lost = self.carry(new, ports={"web/1": "2222"}, env={"web/MODE": "x"}, folders={"web/0": "/mnt/big"})
        self.assertEqual(lost, [["port", "2222"], ["folder", "/DATA/AppData/demo/db"], ["folder", "/mnt/big"], ["folder", "cache"], ["env", "MODE"]])

    def test_only_a_real_change_is_an_update(self):
        same = recipe.parse(RECIPE.replace("target: 80,", "target: '80',").replace("index: /admin", "index: /x"))
        self.assertEqual(recipe.essence(same), recipe.essence(recipe.parse(RECIPE)))
        self.assertNotEqual(recipe.essence(recipe.parse(RECIPE.replace("1.0", "1.1"))), recipe.essence(recipe.parse(RECIPE)))


KNOWN = {"TZ": "UTC", "PUID": "1000", "PGID": "1000"}
COMPOSE = """
services:
  db:
    image: postgres:17
    volumes: [./db:/var/lib/postgresql/data, /scratch]
  web:
    image: ${IMAGE:-demo/web}:1.0
    container_name: my-web
    environment: {USER_ID: $PUID, PRICE: 5$$, ZONE: "${TZ:-Europe/Berlin}"}
    ports: ["127.0.0.1:${PORT:-8088}:80"]
    volumes:
      - {type: bind, source: ./html, target: /html}
      - cache:/cache
volumes: {cache: }
"""


class Own(unittest.TestCase):
    def read(self, compose=None, title="Mein Büro!", folder="/srv", **form):
        return own.read({"title": title, **({"compose": compose} if compose is not None else {"form": form})}, KNOWN, folder)

    def code(self, code, **kw):
        with self.assertRaises(RecipeError) as e:
            self.read(**kw)
        self.assertEqual(e.exception.code, code, e.exception)
        return e.exception.detail

    def test_form_becomes_a_container(self):
        doc, title, risks = self.read(
            image="nginx:latest", ports=[{"port": "8088", "target": "80"}, {"target": "53", "proto": "udp"}],
            folders=[{"target": "/config/"}, {"path": "/srv/media", "target": "/media"}], env=[{"name": "PW", "value": " a$b "}])
        s = doc["services"]["mein-buero"]
        self.assertEqual((title, doc["name"], s["container_name"], s["restart"], risks),
                         ("Mein Büro!", "mein-buero", "mein-buero", "unless-stopped", []))
        self.assertEqual((s["ports"], s["environment"]), (["8088:80/tcp", "53:53/udp"], {"PW": " a$$b "}))
        self.assertEqual([v["source"] for v in s["volumes"]], ["/srv/AppData/mein-buero/config", "/srv/media"])

    def test_bad_form_values_are_refused(self):
        self.code("name", title=" ?! ", image="x")
        for image in ("", "a b", "$X", "-v", "a\nb"):
            self.code("image", image=image)
        for port in ({"target": ""}, {"port": "70000", "target": "80"}, {"port": "80", "target": "x"}, {"port": "80-81", "target": "80"}):
            self.code("port", image="x", ports=[port])
        for folder in ({"target": "data"}, {"path": "data", "target": "/x"}, {"path": "/a/../b", "target": "/x"}, {"path": "/a:b", "target": "/x"}):
            self.code("folder", image="x", folders=[folder])
        self.code("env", image="x", env=[{"name": "A B", "value": "1"}])
        self.code("request", image="x", env="x")

    def test_compose_file_is_filled_in_before_it_is_checked(self):
        doc, _, risks = self.read(COMPOSE)
        web_, db = doc["services"]["web"], doc["services"]["db"]
        self.assertEqual((web_["image"], web_["ports"], risks), ("demo/web:1.0", ["127.0.0.1:8088:80"], []))
        self.assertEqual(web_["environment"], {"USER_ID": "1000", "PRICE": "5$$", "ZONE": "UTC"})
        self.assertEqual(db["volumes"], ["/srv/AppData/mein-buero/db:/var/lib/postgresql/data", "/scratch"])
        self.assertEqual(web_["volumes"][0]["source"], "/srv/AppData/mein-buero/html")
        self.assertEqual(doc["x-casaos"]["main"], "web")
        text, where = recipe.build(doc, "own:x", "X")
        built = yaml.load(text, recipe._Loader)
        self.assertEqual((built["name"], where["port"], built["services"]["web"]["labels"]["homelab-map.port"]),
                         ("rackglow-mein-buero", "8088", "8088"))

    def test_compose_problems_are_named(self):
        svc = "services: {a: {image: x, %s}}"
        for v, name in (("$SECRET", "$SECRET"), ("${SECRET}", "$SECRET"), ("${A:?no}", "${A:?no}"), ("${A:-${B}}", "${A:-${B}}")):
            self.assertEqual(self.code("variable", compose=svc % f"environment: {{K: '{v}'}}"), name)
        for v in ("~/x:/x", "../x:/x", "./a/../../x:/x"):
            self.code("folder", compose=svc % f"volumes: ['{v}']")
        for v in ("build: .", "env_file: .env", "ports: 80", "volumes: 5", "security_opt: ['${S:-seccomp=/data/x}']"):
            self.code("recipe", compose=svc % v)
        for text in ("", "services: []", "a: [", "services: {a: {image: x}}\nvolumes: [a]", "services: {a: {image: x}}\nx-casaos: 5"):
            self.code("recipe", compose=text)

    def test_rights_are_listed_even_behind_a_default(self):
        _, _, risks = self.read("""
services:
  a: {image: x, privileged: "${P:-true}", volumes: ["${D:-/etc}:/x", "/srv/ok:/ok", "own:/own"]}
  b: {image: x, network_mode: "service:a"}
volumes: {own: }
""")
        self.assertEqual(sorted(risks), [["path", "/etc"], ["privileged", ""]])

    def test_other_stacks_are_out_of_reach(self):
        for text in ("services: {a: {image: x, network_mode: 'container:vpn'}}", "services: {a: {image: x, network_mode: homelab-map_store}}",
                     "services: {a: {image: x, network_mode: '${N:-homelab-map_store}'}}",
                     "services: {a: {image: x}}\nnetworks: {default: {external: true}}", "services: {a: {image: x}}\nvolumes: {a: {external: true}}"):
            self.code("recipe", compose=text)

    def test_only_harmless_map_labels_stay(self):
        doc, _, _ = self.read("services: {a: {image: x, labels: {homelab-map.group: Media, homelab-map.name: no, rackglow.app: no, a: b}}}")
        labels = yaml.safe_load(recipe.build(doc, "own:x", "X", keep=("homelab-map.group",))[0])["services"]["a"]["labels"]
        self.assertEqual(labels, {"homelab-map.group": "Media", "a": "b", "rackglow.app": "own:x", "rackglow.main": "true",
                                  "homelab-map.name": "X"})


INDEX = {"apps": [{"id": "org.example.demo", "title": "Demo", "tagline": "A demo", "category": "Media", "content_hash": "h1",
                   "architectures": ["amd64"], "icon": "/apps/org.example.demo/assets/icon.svg"},
                  {"id": "../evil", "title": "no"}]}


class FakeDocker:
    def __init__(self):
        self.list, self.nets, self.down, self.details = [], [], False, {}
        self.rm, self.asked, self.broken = False, [], False

    def containers(self):
        if self.down:
            raise OSError("refused")
        return self.list

    def get(self, path):
        if path.startswith("/containers/") and path.split("/")[2] in self.details:
            return self.details[path.split("/")[2]]
        return self.nets if path == "/networks" else {"Arch": "amd64", "HostConfig": {"AutoRemove": self.rm}}

    def ask(self, method, path, also=(), timeout=10):
        self.asked.append(f"{method} {path.replace('/containers/', '')}")
        if self.broken:
            raise RuntimeError('Docker API /x: HTTP 500 {"message":"port is already allocated"}')


class StoreCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.calls, self.fail, self.gate = Path(tmp.name), [], None, threading.Event()
        self.stuck = False
        self.gate.set()
        self.files_used, self.fail_until, self.after = [], 99, lambda args: None
        self.files = {"/index.json": json.dumps(INDEX).encode(),
                      "/index.de_DE.json": b'{"apps": [{"id": "org.example.demo", "tagline": "Eine Demo"}]}',
                      "/apps/org.example.demo/docker-compose.yml": RECIPE.encode(),
                      "/apps/org.example.demo/meta.json": b'{"description": "Long", "tips": {"before_install": "Hi"}}',
                      "/apps/org.example.demo/assets/icon.svg": b"<svg/>"}
        self.docker = FakeDocker()
        cfg = copy.deepcopy(DEFAULTS)
        cfg["data_dir"] = tmp.name
        cfg["store"].update(enabled=True, password="correct horse")
        cfg["sources"]["docker"]["hosts"] = [{"ip": "10.0.0.2", "endpoint": "tcp://docker-proxy:2375"}]
        self.store = Store(cfg, lambda m: None, Catalogue(str(self.dir / "cache"), self.fetch), self.run_, self.docker)
        self.store.steady, self.store.patience, self.store.pause = .03, .1, .01
        self.store.looked = time.time()  # no looking for updates in the background, unless a test wants it

    def fetch(self, path):
        if path not in self.files:
            raise urllib.error.HTTPError(path, 404, "not found", {}, None)
        return self.files[path]

    def run_(self, args, env, on_line):
        self.gate.wait(5)
        self.calls.append((args[4], env))
        self.files_used.append((args[4], Path(args[3]).name, yaml.safe_load(Path(args[3]).read_text("utf8"))))
        self.after(args)
        if args[4] == self.fail and len(self.calls) <= self.fail_until:
            on_line("no space left on device")
            return 1
        if args[4] == "down" and self.stuck:
            on_line("still in use")
            return 1
        return 0

    def wait(self):
        for _ in range(200):
            if self.store.job["state"] != "busy":
                return self.store.job
            time.sleep(.01)
        raise AssertionError("job never ended")

    def req(self, **kw):
        return {"id": "org.example.demo", "hash": "h1", **kw}

    def code(self, code, fn, *args):
        with self.assertRaises(RecipeError) as e:
            fn(*args)
        self.assertEqual(e.exception.code, code)


class Service(StoreCase):
    def test_from_catalogue_to_installed_to_removed(self):
        self.assertEqual([(a["title"], a["tagline"]) for a in self.store.list("de")], [("Demo", "Eine Demo")])
        self.assertEqual(self.store.app("org.example.demo", "de")["tips"], "Hi")
        self.store.install(self.req(ports={"web/0": "9000"}))
        self.assertEqual(self.wait()["state"], "done")
        self.assertEqual([c[0] for c in self.calls], ["pull", "up"])
        s = self.store.status()
        self.assertEqual((s["host"], s["apps"][0]["web"], s["apps"][0]["state"]),
                         ("10.0.0.2", {"port": "9000", "scheme": "https", "path": "/admin"}, "stopped"))
        self.docker.list = [{"State": "running", "Labels": {"com.docker.compose.project": "rackglow-demo"}}]
        self.assertEqual(self.store.status()["apps"][0]["state"], "running")
        self.docker.list[0]["State"] = "restarting"
        self.assertEqual(self.store.status()["apps"][0]["state"], "restarting")
        self.code("installed", self.store.install, self.req())
        self.store.change("remove", {"name": "demo"})
        self.assertEqual(self.wait()["state"], "done")
        self.assertEqual((self.calls[-1][0], self.store.status()["apps"]), ("down", []))

    def test_compose_never_sees_the_maps_own_secrets(self):
        import os
        with mock.patch.dict(os.environ, {"UNIFI_PASS": "hunter2", "COMPOSE_PROFILES": "store", "DOCKER_CONFIG": "/logins"}):
            self.store.install(self.req())
            self.wait()
        self.assertEqual(set(self.calls[0][1]), {"PATH", "HOME", "DOCKER_CONFIG", "DOCKER_HOST", "AppID", "TZ", "PUID", "PGID"})
        self.assertNotEqual(self.calls[0][1]["DOCKER_CONFIG"], "/logins")

    def test_a_failed_install_leaves_nothing_behind_and_says_why(self):
        self.fail = "up"
        self.store.install(self.req())
        job = self.wait()
        self.assertEqual((job["state"], job["error"]), ("failed", "no space left on device"))
        self.assertEqual(([c[0] for c in self.calls], self.store.status()["apps"]), (["pull", "up", "down"], []))

    def test_what_could_not_be_cleaned_up_can_still_be_removed(self):
        self.fail, self.stuck = "up", True
        self.store.install(self.req())
        self.assertIn("still in use", self.wait()["error"])
        self.assertEqual([a["name"] for a in self.store.status()["apps"]], ["demo"])
        self.stuck = False
        self.store.change("remove", {"name": "demo"})
        self.wait()
        self.assertEqual(self.store.status()["apps"], [])

    def test_state_is_that_of_the_main_container(self):
        self.store.install(self.req())
        self.wait()
        project = {"com.docker.compose.project": "rackglow-demo"}
        self.docker.list = [{"State": "running", "Labels": project},
                            {"State": "exited", "Labels": {**project, "rackglow.main": "true"}}]
        self.assertEqual(self.store.status()["apps"][0]["state"], "stopped")

    def test_existing_containers_and_ports_are_left_alone(self):
        self.docker.list = [{"Names": ["/x"], "Labels": {"com.docker.compose.project": "rackglow-demo"}}]
        self.code("container", self.store.install, self.req())
        self.docker.list = [{"Names": ["/demo"], "Ports": []}]
        self.code("container", self.store.install, self.req())
        self.docker.list = [{"Names": ["/x"], "Ports": [{"PublicPort": 8097, "Type": "tcp"}]}]
        self.code("port_busy", self.store.install, self.req())
        self.code("unknown", self.store.change, "remove", {"name": "x"})
        self.code("unknown", self.store.change, "remove", {"name": "../.."})
        self.docker.down = True
        self.code("docker", self.store.install, self.req())
        self.assertEqual(self.calls, [])

    def test_networks_of_other_stacks_are_not_joined(self):
        # compose only warns about a network that belongs to someone else, and joins it
        self.files["/apps/org.example.demo/docker-compose.yml"] = (RECIPE + "networks: {store: {name: rackglow_store}}\n").encode()
        self.docker.nets = [{"Name": "rackglow_store"}]
        self.code("network", self.store.install, self.req())
        self.assertEqual(self.calls, [])
        self.docker.nets = [{"Name": "bridge"}]
        self.store.install(self.req())
        self.assertEqual(self.wait()["state"], "done")

    def test_a_download_cut_short_falls_back_to_the_other_source(self):
        import http.client
        import io
        from homelab_map.store import catalogue
        with mock.patch.object(catalogue.urllib.request, "urlopen", side_effect=[http.client.IncompleteRead(b""), io.BytesIO(b"ok")]):
            self.assertEqual(catalogue.download("/index.json"), b"ok")

    def test_one_job_at_a_time_and_only_what_was_shown(self):
        self.code("changed", self.store.install, self.req(hash="old"))
        self.gate.clear()
        self.store.install(self.req())
        self.code("busy", self.store.change, "stop", {"name": "demo"})
        self.gate.set()
        self.wait()

    def test_download_progress(self):
        lines = [{"id": "a", "parent_id": "I", "status": "Working", "text": "Downloading", "percent": 50},
                 {"id": "b", "parent_id": "I", "status": "Done", "text": "Pull complete", "percent": 100}]
        seen = []

        def run(args, env, on_line):
            for l in lines if args[4] == "pull" else []:
                on_line(json.dumps(l))
                seen.append(self.store.job["percent"])
            return 0
        self.store.run = run
        self.store.install(self.req())
        self.wait()
        self.assertEqual(seen, [40, 70])

    def test_catalogue_source_down(self):
        self.store.list("")
        again = Catalogue(str(self.dir / "cache"), lambda p: (_ for _ in ()).throw(OSError("down")))
        self.assertEqual(list(again.apps()), ["org.example.demo"])
        self.code("catalogue", Catalogue(str(self.dir / "empty"), again.fetch).apps)


class OwnContainers(StoreCase):
    FORM = {"title": "Mein Web", "form": {"image": "nginx", "ports": [{"port": "8088", "target": "80"}]}}

    def test_off_unless_switched_on(self):
        self.assertFalse(self.store.status()["own"])
        self.code("unknown", self.store.create, self.FORM)
        self.assertEqual(self.calls, [])

    def test_create_stop_start_remove(self):
        self.store.cfg["own_containers"] = True
        self.store.create(self.FORM)
        self.assertEqual(self.wait()["state"], "done")
        app = self.store.status()["apps"][0]
        self.assertEqual((app["id"], app["name"], app["title"], app["own"], app["images"], app["web"]["port"]),
                         ("own:mein-web", "mein-web", "Mein Web", True, ["nginx"], "8088"))
        self.code("installed", self.store.create, self.FORM)
        for action in ("stop", "start", "remove"):
            self.store.change(action, {"name": "mein-web"})
            self.assertEqual(self.wait()["state"], "done")
        self.assertEqual([c[0] for c in self.calls], ["pull", "up", "stop", "up", "down"])
        self.assertEqual(self.store.status()["apps"], [])

    def test_existing_things_are_left_alone(self):
        self.store.cfg["own_containers"] = True
        for code, c in (("container", {"Names": ["/mein-web"]}), ("port_busy", {"Ports": [{"PublicPort": 8088, "Type": "tcp"}]}),
                        ("container", {"Labels": {"com.docker.compose.project": "rackglow-mein-web"}})):
            self.docker.list = [c]
            self.code(code, self.store.create, self.FORM)
        self.docker.list = []
        for svc in ("{image: x, environment: 5}", "{image: x, labels: 5}"):
            self.code("recipe", self.store.create, {"title": "x", "compose": f"services: {{a: {svc}}}"})
        self.code("image", self.store.create, {"title": "x", "compose": "services: {a: {command: x}}"})
        self.assertEqual(self.calls, [])

    def test_rights_have_to_be_accepted_exactly_as_shown(self):
        self.store.cfg["own_containers"] = True
        req = {"title": "x", "compose": "services: {a: {image: x, privileged: true, pid: host}}"}
        for accept in (None, True, [["privileged", ""]]):
            with self.assertRaises(RecipeError) as e:
                self.store.create({**req, "accept": accept})
            self.assertEqual((e.exception.code, e.exception.risks), ("risks", [["privileged", ""], ["hostns", "pid"]]))
        self.store.create({**req, "accept": e.exception.risks})
        self.assertEqual(self.wait()["state"], "done")


class Update(StoreCase):
    def setUp(self):
        super().setUp()
        self.store.install(self.req(ports={"web/0": "9000"}, folders={"web/0": "/mnt/big"}))
        self.wait()
        self.calls.clear()
        self.files_used.clear()
        self.containers("running")

    def containers(self, state, code=0, restarts=0):
        self.docker.list = [{"Id": "c1", "Names": ["/demo"], "State": state, "Ports": [{"PublicPort": 9000, "Type": "tcp"}],
                             "Labels": {"com.docker.compose.project": "rackglow-demo"}}]
        self.docker.details["c1"] = {"Name": "/demo", "Image": "sha256:old", "Config": {"Image": "demo/web:1.0"}, "RestartCount": restarts,
                                     "State": {"Status": state, "ExitCode": code}}

    def publish(self, text=RECIPE.replace("web:1.0", "web:2.0"), hash_="h2"):
        app = {**INDEX["apps"][0], "content_hash": hash_, "version": "2.0"}
        self.files["/index.json"] = json.dumps({"apps": [app]}).encode()
        self.files["/apps/org.example.demo/docker-compose.yml"] = text.encode()
        self.store.catalogue.loaded.clear()

    def update(self, **kw):
        self.store.update({"name": "demo", "hash": "h2", **kw})
        return self.wait()

    def installed(self):
        return yaml.safe_load((self.dir / "store/apps/demo/docker-compose.yml").read_text("utf8"))["services"]["web"]

    def seen(self):
        self.store.look()
        return self.store.status()["apps"][0]["update"]

    def test_only_shown_when_the_recipe_really_changed(self):
        self.assertIsNone(self.seen())
        self.publish(RECIPE + "\n# comment\n", "rebuilt")
        self.assertIsNone(self.seen())
        self.assertIsNone(self.store.app("org.example.demo", "")["update"])
        self.code("latest", self.store.update, {"name": "demo", "hash": "rebuilt"})
        self.publish()
        self.assertEqual(self.seen(), {"from": "", "to": "2.0"})
        self.assertEqual(self.store.app("org.example.demo", "")["update"], {"from": "", "to": "2.0", "risks": [], "lost": []})
        self.update()
        self.assertIsNone(self.seen())

    def test_looks_for_updates_in_the_background_when_the_page_asks(self):
        self.publish()
        self.assertIsNone(self.store.status()["apps"][0]["update"])
        self.store.looked = 0
        self.store.status()
        for _ in range(200):
            if self.store.updates:
                break
            time.sleep(.01)
        self.assertEqual(self.store.status()["apps"][0]["update"]["to"], "2.0")

    def test_apps_the_catalogue_does_not_know_are_skipped(self):
        self.publish()
        for i in ("own:demo", "org.example.gone"):
            record = self.dir / "store/apps/demo/app.json"
            record.write_text(json.dumps({**json.loads(record.read_text("utf8")), "id": i}), "utf8")
            self.assertIsNone(self.seen())
            self.code("unknown", self.store.update, {"name": "demo", "hash": "h2"})

    def test_catalogue_down_is_not_an_error(self):
        self.store.catalogue.fetch = lambda p: (_ for _ in ()).throw(OSError("down"))
        self.store.catalogue.loaded.clear()
        self.assertIsNone(self.seen())

    def test_installed_before_recipes_were_kept(self):
        record = self.dir / "store/apps/demo/app.json"
        old = json.loads(record.read_text("utf8"))
        del old["recipe"]
        record.write_text(json.dumps(old), "utf8")
        self.assertIsNone(self.seen())
        self.publish()
        self.assertEqual(self.seen()["to"], "2.0")
        self.assertEqual(self.update()["state"], "done")
        self.assertEqual((self.installed()["ports"][0]["published"], self.installed()["volumes"][0]["source"]), ("9000", "/mnt/big"))

    def test_update_downloads_first_and_keeps_the_users_values(self):
        self.publish()
        self.after = lambda args: args[4] == "pull" and self.assertEqual(self.installed()["image"], "demo/web:1.0")
        job = self.update()
        self.assertEqual((job["state"], job["error"]), ("done", ""))
        self.assertEqual([(c, d["services"]["web"]["image"]) for c, _, d in self.files_used], [("pull", "demo/web:2.0"), ("up", "demo/web:2.0")])
        web_ = self.installed()
        self.assertEqual((web_["image"], web_["ports"][0]["published"], web_["volumes"][0]["source"]), ("demo/web:2.0", "9000", "/mnt/big"))
        self.assertEqual(sorted(p.name for p in (self.dir / "store/apps/demo").iterdir()), ["app.json", "docker-compose.yml"])
        self.assertEqual(self.store.status()["apps"][0]["web"]["port"], "9000")

    def test_failed_download_leaves_the_old_version_running(self):
        self.publish()
        self.fail = "pull"
        job = self.update()
        self.assertEqual((job["state"], job["old"], job["error"]), ("failed", "kept", "no space left on device"))
        self.assertEqual(([c[0] for c in self.calls], self.installed()["image"]), (["pull"], "demo/web:1.0"))
        # a tag like :latest may already point to the new image: the next start would take that one
        self.assertEqual(self.docker.asked, ["POST /images/sha256:old/tag?repo=demo%2Fweb&tag=1.0"])
        self.assertEqual(self.seen()["to"], "2.0")

    def test_failed_start_brings_the_old_version_back(self):
        self.publish()
        self.fail, self.fail_until = "up", 2
        job = self.update()
        self.assertEqual((job["state"], job["old"], job["error"]), ("failed", "restored", "no space left on device"))
        self.assertEqual([(c, d["services"]["web"]["image"]) for c, _, d in self.files_used][1:], [("up", "demo/web:2.0"), ("up", "demo/web:1.0")])
        self.assertEqual((self.installed()["image"], len(self.docker.asked)), ("demo/web:1.0", 1))

    def test_a_service_under_a_new_name_can_have_the_old_containers_name_and_port(self):
        # compose only removes what's left over after it has created the new container, which is too late
        self.publish(RECIPE.replace("  web:\n", "  app:\n").replace("main: web", "main: app"))
        orders = []
        self.after = lambda args: orders.append([Path(args[3]).name, *args[4:]])
        self.fail, self.fail_until = "up", 3
        self.assertEqual(self.update()["old"], "restored")
        up = ["up", "-d", "--remove-orphans"]
        self.assertEqual(orders[1:], [["docker-compose.yml", "rm", "-s", "-f", "web"], ["update.yml", *up],
                                      ["update.yml", "rm", "-s", "-f", "app"], ["docker-compose.yml", *up]])

    def test_a_version_that_keeps_crashing_is_taken_back(self):
        self.publish()
        self.after = lambda args: args[4] == "up" and self.containers("restarting", 1, 3)
        job = self.update()
        self.assertEqual((job["state"], job["old"], [c[0] for c in self.calls]), ("failed", "restored", ["pull", "up", "up"]))
        self.assertIn("demo", job["error"])

    def test_a_helper_that_ran_once_is_no_crash(self):
        self.publish()
        self.after = lambda args: args[4] == "up" and self.containers("exited", 0)
        self.assertEqual(self.update()["state"], "done")

    def test_says_so_when_the_old_version_does_not_come_back_either(self):
        self.publish()
        self.fail = "up"
        self.assertEqual(self.update()["old"], "broken")

    def test_a_stopped_app_stays_stopped(self):
        self.containers("exited", 137)
        self.publish()
        self.assertEqual(self.update()["state"], "done")
        self.assertEqual([c[0] for c in self.calls], ["pull", "create"])

    def test_refused_before_anything_happens(self):
        self.publish()
        self.code("changed", self.store.update, {"name": "demo", "hash": "h1"})
        self.code("unknown", self.store.update, {"name": "../x", "hash": "h2"})
        self.publish(RECIPE.replace("- 22:22", "- 22:22\n      - 7000:7000"), "h3")
        self.docker.list.append({"Names": ["/x"], "Ports": [{"PublicPort": 7000, "Type": "tcp"}]})
        self.code("port_busy", self.store.update, {"name": "demo", "hash": "h3"})
        self.publish(RECIPE.replace("container_name: demo", "container_name: x"), "h4")
        self.code("container", self.store.update, {"name": "demo", "hash": "h4"})
        self.publish(RECIPE + "networks: {n: {name: shared}}\n", "h5")
        self.docker.nets = [{"Name": "shared", "Labels": {"com.docker.compose.project": "other"}}]
        self.code("network", self.store.update, {"name": "demo", "hash": "h5"})
        self.assertEqual(self.calls, [])
        self.docker.nets[0]["Labels"]["com.docker.compose.project"] = "rackglow-demo"
        self.assertEqual(self.update(hash="h5")["state"], "done")

    def test_new_rights_are_named(self):
        self.publish(RECIPE.replace("image: demo/web:1.0", "image: demo/web:2.0\n    privileged: true"))
        self.assertEqual(self.store.app("org.example.demo", "")["update"]["risks"], [["privileged", ""]])


def container(n, name, project="", **more):
    return {"Id": f"{n:x}{"0" * 63}", "Names": [f"/other/{name}-alias", f"/{name}"], "Image": "img", "State": "running",
            "Labels": {"com.docker.compose.project": project} if project else {}, **more}


class Existing(StoreCase):
    def setUp(self):
        super().setUp()
        self.docker.list = [container(1, "pihole", "dns"), container(2, "db", State="exited"), container(3, "secret"),
                            container(4, "x", Labels={"homelab-map.hide": "true"}), container(5, "homelab-map-docker-store-proxy")]
        self.store.hide = {"secret"}
        self.req = {"name": "pihole", "container": f"ctr:{1:x}{"0" * 63}"}

    def test_off_unless_switched_on(self):
        s = self.store.status()
        self.assertEqual((s["manage"], s["others"]), (False, []))
        for action in ("start", "stop", "remove"):
            self.code("unknown", self.store.change, action, self.req)
        self.assertEqual(self.docker.asked, [])

    def test_only_what_is_listed_can_be_changed(self):
        self.store.cfg["manage_containers"] = True
        self.assertEqual([(c["name"], c["state"], c["project"]) for c in self.store.status()["others"]],
                         [("db", "stopped", ""), ("pihole", "running", "dns")])
        for bad in ({"name": "secret", "container": f"ctr:{3:x}{"0" * 63}"}, {"name": "x", "container": f"ctr:{4:x}{"0" * 63}"},
                    {"name": "homelab-map-docker-store-proxy", "container": f"ctr:{5:x}{"0" * 63}"},
                    {"name": "db", "container": f"ctr:{1:x}{"0" * 63}"}, {"name": "pihole", "container": "ctr:../x"},
                    {"name": "pihole"}, {"name": "pihole", "container": None}, {"name": "pihole", "container": [1]}):
            self.code("unknown", self.store.change, "remove", bad)
        self.assertEqual(self.docker.asked, [])

    def test_the_maps_own_stack_and_store_apps_are_left_out(self):
        found = [container(1, "a", "maps"), container(2, "b", "maps"), container(3, "c", "rackglow-demo"), container(4, "d", "rackglow-gone")]
        self.assertEqual([c["name"] for c in existing.listed(found, {"demo": {}}, set(), me=f"{1:x}{"0" * 63}"[:12])], ["d"])
        self.assertEqual([c["name"] for c in existing.listed(found, {}, set(), me="0")], ["a", "b", "c", "d"])

    def test_start_stop_remove(self):
        self.store.cfg["manage_containers"] = True
        for action, asked in (("stop", ["POST /stop"]), ("start", ["POST /start"]), ("remove", ["POST /stop", "DELETE "])):
            self.docker.asked = []
            self.store.change(action, self.req)
            self.assertEqual(self.wait()["state"], "done")
            self.assertEqual([a.replace(f"{1:x}{"0" * 63}", "") for a in self.docker.asked], asked)
        self.assertEqual(self.calls, [])  # no compose involved
        self.docker.broken, self.docker.asked = True, []
        self.store.change("remove", self.req)
        self.assertEqual((self.wait()["error"], len(self.docker.asked)), ("port is already allocated", 1))

    def test_a_container_that_deletes_itself_counts_as_removed(self):
        answers = ["", RuntimeError('HTTP 409 {"message":"removal of container x is already in progress"}'), ""]
        client = mock.Mock(ask=mock.Mock(side_effect=answers))
        with mock.patch.object(existing.time, "sleep"):
            self.assertEqual(existing.act(client, "remove", self.req["container"]), "")
        self.assertEqual(client.ask.call_count, 3)

    def test_stopping_never_deletes_by_accident(self):
        self.store.cfg["manage_containers"] = self.docker.rm = True
        self.code("vanishes", self.store.change, "stop", self.req)
        self.assertEqual(self.docker.asked, [])


class Http(StoreCase):
    def setUp(self):
        super().setUp()
        self.out = self.dir / "output"
        self.out.mkdir()
        self.server = web.start(str(self.out), 0, self.store)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def call(self, path, body=None, kind="application/json"):
        r = urllib.request.Request(self.base + path, json.dumps(body).encode() if body is not None else None, {"Content-Type": kind})
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, resp.read(), resp.headers
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read(), e.headers

    def test_every_change_needs_the_password(self):
        for what in ("install", "update", "create", "start", "stop", "remove"):
            self.store.failed.clear()
            self.assertEqual(self.call(f"/api/store/{what}", self.req(name="demo"))[0], 403)
        self.store.failed.clear()
        self.assertEqual(self.call("/api/store/install", self.req(password="correct horse"), "text/plain")[0], 409)
        self.assertEqual(self.calls, [])
        self.store.failed.clear()
        self.assertEqual(self.call("/api/store/install", self.req(password="correct horse"))[0], 200)
        self.wait()

    def test_risks_reach_the_page(self):
        self.store.cfg["own_containers"] = True
        body = {"password": "correct horse", "title": "x", "compose": "services: {a: {image: x, privileged: true}}"}
        code, data, _ = self.call("/api/store/create", body)
        self.assertEqual((code, json.loads(data)["risks"], self.calls), (409, [["privileged", ""]], []))

    def test_guessing_is_slowed_down(self):
        codes = [self.call("/api/store/stop", {"password": "x"})[0] for _ in range(7)]
        self.assertEqual(codes, [403] * 5 + [429] * 2)
        self.assertEqual(self.call("/api/store/install", self.req(password="correct horse"))[0], 429)

    def test_pictures_only_from_the_catalogue_and_never_as_a_page(self):
        code, data, head = self.call("/api/store/asset?id=org.example.demo&file=icon.svg")
        self.assertEqual((code, data, head["Content-Type"]), (200, b"<svg/>", "image/svg+xml"))
        self.assertIn("sandbox", head["Content-Security-Policy"])
        for q in ("id=org.example.demo&file=../docker-compose.yml", "id=../evil&file=icon.svg", "id=org.example.demo&file=a.html"):
            self.assertEqual(self.call(f"/api/store/asset?{q}")[0], 404)

    def test_without_the_store_nothing_of_it_is_there(self):
        self.assertIn("store.js", (self.out / "index.html").read_text("utf8"))
        off = web.start(str(self.out), 0)
        self.addCleanup(off.server_close)
        self.addCleanup(off.shutdown)
        self.base = f"http://127.0.0.1:{off.server_address[1]}"
        self.assertEqual((self.call("/api/store/status")[0], self.call("/api/store/install", {})[0]), (404, 404))
        self.assertNotIn("store.js", (self.out / "index.html").read_text("utf8"))
        self.assertFalse((self.out / "store.js").exists())


class Config(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "c.yaml").write_text(text, "utf8")
            return config.load(str(Path(d) / "c.yaml"))["store"]

    def test_off_unless_configured_and_never_without_a_password(self):
        self.assertFalse(self.load("title: x")["enabled"])
        self.assertTrue(self.load("store: {password: long enough}")["enabled"])
        for bad in ("{}", "{password: short}", "{password: long enough, folder: data}", "{password: long enough, folder: /}"):
            with self.assertRaises(ConfigError):
                self.load(f"store: {bad}")


class OnTheMap(unittest.TestCase):
    def test_store_app_is_drawn_with_its_name_and_address(self):
        labels = {"rackglow.main": "true", "homelab-map.name": "MariaDB", "homelab-map.port": "9000",
                  "homelab-map.scheme": "https", "homelab-map.path": "/admin"}

        class Client:
            def __init__(self, endpoint): pass
            def image_labels(self, image): return {}
            def containers(self):
                return [{"Names": ["/mariadb"], "State": "running", "Labels": labels, "Ports": []}]
        g, cfg = Graph(), copy.deepcopy(DEFAULTS)
        cfg["containers"]["lookup_online"] = False
        with tempfile.TemporaryDirectory() as d, mock.patch.object(docker, "DockerClient", Client):
            docker.apply(g, {"hosts": [{"ip": "10.0.0.2", "endpoint": "tcp://x:1"}]}, cfg["containers"], d, {})
        n = next(n for n in g.nodes.values() if n.kind == "container")
        self.assertEqual((n.name, n.port, n.url), ("MariaDB", ":9000", "https://10.0.0.2:9000/admin"))
        g = Graph()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(docker, "DockerClient", Client):
            docker.apply(g, {"hosts": [{"ip": "fd00::2", "endpoint": "tcp://x:1"}]}, cfg["containers"], d, {})
        self.assertIn("https://[fd00::2]:9000/admin", [n.url for n in g.nodes.values()])


if __name__ == "__main__":
    unittest.main()
