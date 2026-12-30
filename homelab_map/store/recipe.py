"""One app from the catalogue: a compose file with an `x-casaos` block.

It comes from the internet and is run with write access to Docker, so it isn't passed on as it is:
only compose keys known to be harmless to *this* container get through (nothing that builds, reads
local files or runs a program here), and what the app may do to the host is listed as `risks`, for the
user to decide.
"""
import posixpath
import re

import yaml

TOP = {"name", "services", "networks", "volumes", "configs", "version", "x-casaos"}
SERVICE = {
    "annotations", "blkio_config", "cap_add", "cap_drop", "cgroup", "cgroup_parent", "command", "configs",
    "container_name", "cpu_count", "cpu_percent", "cpu_period", "cpu_quota", "cpu_rt_period", "cpu_rt_runtime",
    "cpu_shares", "cpus", "cpuset", "depends_on", "deploy", "device_cgroup_rules", "devices", "dns", "dns_opt",
    "dns_search", "domainname", "entrypoint", "environment", "expose", "extra_hosts", "gpus", "group_add",
    "healthcheck", "hostname", "image", "init", "ipc", "isolation", "labels", "links", "logging", "mac_address",
    "mem_limit", "mem_reservation", "mem_swappiness", "memswap_limit", "network_mode", "networks",
    "oom_kill_disable", "oom_score_adj", "pid", "pids_limit", "platform", "ports", "privileged", "profiles",
    "pull_policy", "read_only", "restart", "runtime", "scale", "security_opt", "shm_size", "stdin_open",
    "stop_grace_period", "stop_signal", "storage_opt", "sysctls", "tmpfs", "tty", "ulimits", "user",
    "userns_mode", "uts", "volumes", "working_dir", "x-casaos"}
CONFIG = {"content", "name"}                # not `file` or `environment`: those are read where compose runs
NETWORK = {"name", "driver", "internal", "ipam", "attachable", "enable_ipv6", "labels"}  # not `external`: other stacks' networks
VOLUME = {"driver", "driver_opts", "labels"}  # not `external` or `name`: other stacks' data
MOUNTS = {"bind", "volume", "tmpfs"}
RUNTIMES = {None, "", "runc", "nvidia"}      # others are programs of the host nobody was warned about
# Compose fills in variables after the risks were worked out. They are fine in plain settings; WITH_VARIABLES may use
# the ones the store sets; anywhere else there are none ($AppID is the recipe's own name, so it can be any word)
WITH_VARIABLES = {"volumes", "user", "container_name", "hostname"}
FREE_TEXT = {"environment", "command", "entrypoint", "healthcheck", "labels", "x-casaos"}
VARIABLE_RE = re.compile(r"\$\$|\$(?:(?:AppID|PUID|PGID|TZ)\b|\{(?:AppID|PUID|PGID|TZ)\})")
HARMLESS = {"/etc/localtime", "/etc/timezone"}
PORT_RE = re.compile(r"^(?:(?P<ip>.+):)?(?P<pub>\d+(?:-\d+)?):(?P<tgt>\d+(?:-\d+)?)(?:/(?P<proto>tcp|udp))?$")
PUBLISHED_RE = re.compile(r"^\d{1,5}(-\d{1,5})?$")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,60}$")
ROOT = "/DATA"                              # where the catalogue puts everything


class RecipeError(Exception):
    """`code` is shown translated by the page, `detail` as it is. `risks`: what has to be accepted first."""
    def __init__(self, code, detail="", risks=None):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail, self.risks = code, str(detail), risks


class _Loader(yaml.SafeLoader):
    """YAML the way compose reads it: `yes`, `22:22` and `2024-01-01` are text, not bool, number and date."""


_Loader.yaml_implicit_resolvers = {}
for _tag, _re, _first in (
        ("bool", r"^(?:true|True|TRUE|false|False|FALSE)$", "tTfF"),
        ("int", r"^[-+]?(?:0|[1-9][0-9]*)$", "-+0123456789"),
        ("float", r"^[-+]?(?:0|[1-9][0-9]*)\.[0-9]+$", "-+0123456789"),
        ("null", r"^(?:~|null|Null|NULL|)$", ["~", "n", "N", ""]),
        ("merge", r"^<<$", "<")):
    _Loader.add_implicit_resolver(f"tag:yaml.org,2002:{_tag}", re.compile(_re), list(_first))


class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


def parse(text, prepare=None):
    """`prepare` may change the document before anything in it is checked."""
    try:
        doc = yaml.load(text, _Loader)
    except (yaml.YAMLError, RecursionError) as e:
        raise RecipeError("recipe", str(e).split("\n")[0])
    services = doc.get("services") if isinstance(doc, dict) else None
    if not isinstance(services, dict) or not services or not all(isinstance(s, dict) for s in services.values()):
        raise RecipeError("recipe", "no services")
    if prepare:
        doc = prepare(doc)
        services = doc["services"]
    if not NAME_RE.match(str(doc.get("name"))):
        raise RecipeError("recipe", "name")
    bad = [k for k in doc if k not in TOP and not str(k).startswith("x-")]
    bad += [f"{n}.{k}" for n, s in services.items() for k in s if k not in SERVICE]
    bad += [f"configs.{n}.{k}" for n, c in (doc.get("configs") or {}).items() for k in (c or {}) if k not in CONFIG]
    for section, allowed in (("networks", NETWORK), ("volumes", VOLUME)):
        bad += [f"{section}.{n}.{k}" for n, v in (doc.get(section) or {}).items() for k in (v or {}) if k not in allowed]
    if not bad:
        bad = list(_escapes(doc))
    if bad:
        raise RecipeError("recipe", ", ".join(map(str, bad)))
    return doc


def _texts(value):
    if isinstance(value, dict):
        value = [*value, *value.values()]
    if isinstance(value, list):
        for v in value:
            yield from _texts(v)
    elif isinstance(value, str):
        yield value


def _escapes(doc):
    """Values that would hide a risk from risks(), reach into other stacks or read files where compose runs."""
    for section in ("networks", "volumes"):
        for text in _texts(doc.get(section)):
            if "$" in text:
                yield f"{section}: {text}"
    for name, net in (doc.get("networks") or {}).items():
        if (net or {}).get("driver") not in (None, "", "default", "bridge"):
            yield f"networks.{name}.driver"  # macvlan and the like sit directly on your network
    for name, vol in (doc.get("volumes") or {}).items():
        if (vol or {}).get("driver") not in (None, "", "local"):
            yield f"volumes.{name}.driver"  # a program of the host that can hand out anything
    for name, svc in doc["services"].items():
        if svc.get("runtime") not in RUNTIMES:
            yield f"{name}.runtime"
        for key, value in svc.items():
            if key not in FREE_TEXT:
                for text in _texts(value):
                    if "$" in (VARIABLE_RE.sub("", text) if key in WITH_VARIABLES else text):
                        yield f"{name}.{key}: {text}"
        for key in ("network_mode", "pid", "ipc"):
            if str(svc.get(key)).startswith("container:"):
                yield f"{name}.{key}"
        mode = str(svc.get("network_mode") or "bridge")
        if mode not in ("bridge", "default", "host", "none") and not mode.startswith(("service:", "container:")):
            yield f"{name}.network_mode: {mode}"
        for opt in svc.get("security_opt") or []:
            if "seccomp" in str(opt) and not re.match(r"^seccomp[:=]unconfined$", str(opt)):
                yield f"{name}.security_opt: {opt}"  # a profile is a file, read by compose
        for v in svc.get("volumes") or []:
            if isinstance(v, dict) and v.get("type") not in MOUNTS:
                yield f"{name}.volumes: {v.get('type')}"
    for name, _, source, _ in _binds(doc):
        if not source.startswith("/"):
            yield f"{name}.volumes: {source}"  # relative to the compose file, so it can end up anywhere


def _fill(text, doc):
    """$AppID is the only variable shown to the user; compose fills in the rest."""
    return re.sub(r"(?<!\$)\$(?:AppID\b|\{AppID\})", doc["name"], str(text))


def _ports(doc):
    """[(service, index, published, target, protocol)] for every fixed host port."""
    for name, svc in doc["services"].items():
        for i, p in enumerate(svc.get("ports") or []):
            if isinstance(p, dict):
                if p.get("published") not in (None, ""):
                    yield name, i, str(p["published"]), str(p.get("target")), p.get("protocol") or "tcp"
            elif m := PORT_RE.match(str(p)):
                yield name, i, m["pub"], m["tgt"], m["proto"] or "tcp"


def _binds(doc):
    """[(service, index, host path, container path)] for everything mounted from the host."""
    for name, svc in doc["services"].items():
        for i, v in enumerate(svc.get("volumes") or []):
            if isinstance(v, dict):
                source, target = _fill(v.get("source") or "", doc), str(v.get("target"))
                if v.get("type", "bind") != "bind":
                    continue
            else:
                source, colon, target = _fill(v, doc).partition(":")
                if not colon:
                    continue  # only a path in the container: a nameless volume
                target = target.split(":")[0]
            if isinstance(v, dict) or source.startswith(("/", ".", "~", "$")):
                yield name, i, source, target


def _env(doc):
    """[(service, name, value)]"""
    for name, svc in doc["services"].items():
        env = svc.get("environment") or {}
        pairs = env.items() if isinstance(env, dict) else (str(e).partition("=")[::2] for e in env)
        for k, v in pairs:
            yield name, str(k), "" if v is None else str(v).lower() if isinstance(v, bool) else str(v)


def _inside(path, root):
    return path == root or path.startswith(root + "/")


def risks(doc, binds=None):
    """What an app can do to the host beyond a normal container: [[code, detail]]."""
    out = []

    def add(code, detail=""):
        if [code, detail] not in out:
            out.append([code, detail])
    for svc in doc["services"].values():
        if svc.get("privileged") not in (None, False, "false"):
            add("privileged")
        if svc.get("network_mode") == "host":
            add("hostnet")
        for key in ("pid", "ipc", "userns_mode", "uts", "cgroup"):
            if svc.get(key) == "host":
                add("hostns", key)
        for cap in svc.get("cap_add") or []:
            add("cap", str(cap))
        for opt in svc.get("security_opt") or []:
            if re.search(r"unconfined|disable", str(opt)):
                add("unconfined", str(opt))
        for dev in svc.get("devices") or []:
            add("device", str(dev.get("source") if isinstance(dev, dict) else dev).split(":")[0])
        if svc.get("device_cgroup_rules"):
            add("device", "device_cgroup_rules")
        reserved = ((svc.get("deploy") or {}).get("resources") or {}).get("reservations") or {}
        if svc.get("gpus") or svc.get("runtime") == "nvidia" or reserved.get("devices"):
            add("device", "GPU")
    for source in binds if binds is not None else [b[2] for b in _binds(doc)]:
        if source in HARMLESS or _inside(posixpath.normpath(source), ROOT):
            continue
        add("docker" if source.endswith("docker.sock") or source in ("/var/run", "/run", "/") else "path", source)
    # volumes with a driver can mount any folder, too
    for vol in (doc.get("volumes") or {}).values():
        if isinstance(vol, dict) and vol.get("driver_opts"):
            add("path", str(vol["driver_opts"].get("device", "")))
    return out


def main_service(doc):
    x = doc.get("x-casaos") or {}
    if x.get("main") in doc["services"]:
        return x["main"]
    for name, _, pub, _, _ in _ports(doc):
        if pub == str(x.get("port_map")):
            return name
    return next(iter(doc["services"]))


def describe(doc, folder=ROOT):
    """What the app page shows: ports and folders to change, and the risks."""
    move = lambda p: folder + p[len(ROOT):] if _inside(p, ROOT) else p
    return {
        "name": doc["name"],
        "ports": [{"key": f"{s}/{i}", "port": pub, "target": tgt, "proto": proto} for s, i, pub, tgt, proto in _ports(doc)],
        "folders": [{"key": f"{s}/{i}", "path": move(src), "target": tgt}
                    for s, i, src, tgt in _binds(doc) if _inside(src, ROOT)],
        "env": [{"key": f"{s}/{k}", "name": k, "service": s, "value": v} for s, k, v in _env(doc)],
        "risks": risks(doc),
    }


def expand(published):
    """'8000-8002' -> 8000, 8001, 8002"""
    first, _, last = str(published).partition("-")
    return range(int(first), int(last or first) + 1)


def _check_port(value, old):
    value = str(value).strip()
    if not PUBLISHED_RE.match(value):
        raise RecipeError("port", value)
    ports = expand(value)
    if not ports or ports[0] < 1 or ports[-1] > 65535 or len(ports) != len(expand(old)):
        raise RecipeError("port", value)
    return value


def _check_path(value):
    value = str(value).strip()
    path = posixpath.normpath(value)
    if not value.startswith("/") or re.search(r"[:$\x00-\x1f]", value) or ".." in value.split("/") or path in ("/", "//"):
        raise RecipeError("folder", value)
    return path


def build(doc, app_id, title, ports=None, folders=None, env=None, folder=ROOT, keep=()):
    """The compose file to run, and where its web page will be: (text, web). Changes `doc`.
    `ports`, `folders` and `env` hold the user's own values, by the keys describe() gave.
    `keep`: labels for the map that may stay."""
    ports, folders, env = ports or {}, folders or {}, env or {}
    x = doc.pop("x-casaos", None) or {}
    main = main_service({**doc, "x-casaos": x})
    web, used = str(x.get("port_map") or ""), {}
    known = list(_ports(doc))
    new_web = None
    for s, i, pub, tgt, proto in known:
        new = _check_port(ports.get(f"{s}/{i}", pub), pub)
        for n in expand(new):
            if (n, proto) in used:
                raise RecipeError("port_twice", n)
            used[n, proto] = True
        if new_web is None and proto == "tcp" and (pub == web or not web.isdigit()):
            new_web = str(expand(new)[0])
        entry = doc["services"][s]["ports"]
        if isinstance(entry[i], dict):
            entry[i] = {**entry[i], "published": new}
        else:
            entry[i] = re.sub(rf"(^|:){re.escape(pub)}(?=:{re.escape(tgt)}(/|$))", rf"\g<1>{new}", str(entry[i]))
    web = new_web or (web if web.isdigit() else "")
    for s, i, src, _ in list(_binds(doc)):
        if _inside(src, ROOT):
            src = _check_path(folders.get(f"{s}/{i}", folder + src[len(ROOT):]))
        vols = doc["services"][s]["volumes"]
        if isinstance(vols[i], dict):
            vols[i] = {**vols[i], "source": src}
            if vols[i].get("type") == "bind" and "bind" not in vols[i]:
                vols[i]["bind"] = {"create_host_path": True}
        else:
            vols[i] = src + ":" + _fill(vols[i], doc).split(":", 1)[1]
    for s in {s for s, k, _ in _env(doc) if f"{s}/{k}" in env}:
        # what the user types is meant literally: $$ is a $ that compose leaves alone
        doc["services"][s]["environment"] = {k: str(env[f"{s}/{k}"]).replace("$", "$$") if f"{s}/{k}" in env else v
                                             for n, k, v in list(_env(doc)) if n == s}
    scheme = "https" if x.get("scheme") == "https" else "http"
    path = str(x.get("index") or "/")
    path = path if re.match(r"^/[\w./?=&#%~+-]*$", path) and not path.startswith("//") else "/"
    for name, svc in doc["services"].items():
        svc.pop("x-casaos", None)
        mine = {"rackglow.app": app_id}
        if name == main:
            mine.update({"rackglow.main": "true", "homelab-map.name": title.replace("$", "$$")})
            if web:
                mine["homelab-map.port"] = web
                if (scheme, path) != ("http", "/"):
                    mine.update({"homelab-map.scheme": scheme, "homelab-map.path": path.replace("$", "$$")})
        labels = svc.get("labels") or {}
        if isinstance(labels, list):
            labels = dict(str(v).partition("=")[::2] for v in labels)
        labels = {k: v for k, v in labels.items() if k in keep or not str(k).startswith(("homelab-map.", "rackglow.", "com.docker.compose."))}
        svc["labels"] = {**labels, **mine}
    doc.pop("version", None)  # obsolete, compose only warns about it
    doc["name"] = project(doc["name"])
    text = yaml.dump(doc, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=1000)
    return text, {"port": web, "scheme": scheme, "path": path, "ports": sorted(used)}


def essence(doc):
    """What decides whether a recipe is a new version: everything but the store's own texts. The catalogue's
    content_hash can't tell, it changes for nearly every app whenever the catalogue is built."""
    def plain(v):
        if isinstance(v, dict):
            return {str(k): plain(x) for k, x in v.items() if k != "x-casaos"}
        return [plain(x) for x in v] if isinstance(v, list) else str(v)
    return plain({k: v for k, v in doc.items() if k != "version"})


def images(doc):
    return {name: str(s.get("image")) for name, s in doc["services"].items()}


def _renamed(new, old):
    """{service: what it was called before}: the same name, else the same container name, else the same image."""
    out = {n: n for n in new["services"] if n in old["services"]}
    repo = lambda image: re.sub(r"(@.*|:[^/:]*)$", "", str(image))
    for same in (lambda a, b: a.get("container_name") and a.get("container_name") == b.get("container_name"),
                 lambda a, b: repo(a.get("image")) == repo(b.get("image"))):
        for n, svc in new["services"].items():
            found = [o for o, was in old["services"].items() if o not in out.values() and same(svc, was)]
            if n not in out and found:
                out[n] = found[0]
    return out


def _named(doc):
    """Names of the volumes in use: data that isn't in a folder."""
    for svc in doc["services"].values():
        for v in svc.get("volumes") or []:
            source = v.get("source") if isinstance(v, dict) else str(v).partition(":")[0] if ":" in str(v) else ""
            if source in (doc.get("volumes") or {}):
                yield source


def carry(new, old, installed):
    """An update: the values the app runs with, for the new recipe. `old` is the recipe it was installed from,
    `installed` what build() made of it (services, ports and mounts are in the same order in both).

    Returns (ports, folders, lost): the first two for build(), and what the user would miss: [[kind, value]].
    Environment variables are changed in `new` itself, since they are written the way compose reads them.
    Everything keeps its present value, not only what the user typed: a changed default for a password
    or a folder would lock the app out of the data it already has."""
    was, lost = _renamed(new, old), []

    # ports: the same port in the container, else the same default. Each one is given away once.
    now = {(s, i): pub for s, i, pub, _, _ in _ports(installed)}
    left = [(s, tgt, proto, pub, now.get((s, i), pub)) for s, i, pub, tgt, proto in _ports(old)]
    wanted, ports = [(f"{s}/{i}", was.get(s), tgt, proto, pub) for s, i, pub, tgt, proto in _ports(new)], {}
    for same in (lambda o, w: (o[0], o[1], o[2], o[3]) == w[1:], lambda o, w: (o[0], o[1], o[2]) == w[1:4],
                 lambda o, w: (o[2], o[3]) == w[3:]):
        for w in wanted:
            hit = next((o for o in left if w[0] not in ports and same(o, w) and len(expand(o[4])) == len(expand(w[4]))), None)
            if hit:
                left.remove(hit)
                ports[w[0]] = hit[4]
    lost += [["port", o[4]] for o in left if o[3] != o[4]]

    # folders: the same path in the container, else the same default. Two services may share one.
    now = {(s, i): src for s, i, src, _ in _binds(installed)}
    had = [(s, tgt, src, now.get((s, i), src)) for s, i, src, tgt in _binds(old)]
    folders = {}
    for s, i, src, tgt in _binds(new):
        if _inside(src, ROOT):
            hit = next((o for o in had if o[:2] == (was.get(s), tgt)), None) or next((o for o in had if o[2] == src), None)
            if hit:
                folders[f"{s}/{i}"] = hit[3]
    used = set(folders.values()) | {src for _, _, src, _ in _binds(new)}
    lost += [["folder", o[3]] for o in had if o[3] not in used and (_inside(o[2], ROOT) or o[2] != o[3])]
    lost += [["folder", v] for v in _named(installed) if v not in set(_named(new))]

    # settings
    now, default = ({(s, k): v for s, k, v in _env(d)} for d in (installed, old))
    gone = set(old["services"]) - set(new["services"])
    names = re.compile(r"(?<![\w-])(" + "|".join(map(re.escape, gone)) + r")(?![\w-])") if gone else None
    kept = set()
    for s, svc in new["services"].items():
        env, changed = {}, False
        for n, k, v in _env({"services": {s: svc}}):
            key = was.get(n), k
            kept.add(key)
            # the address of a service that's called something else now has to follow it
            stale = names and now.get(key) == default.get(key) and names.search(now.get(key, ""))
            env[k] = now[key] if key in now and not stale else v
            changed = changed or env[k] != v
        if changed:
            svc["environment"] = env
    lost += [["env", k] for (s, k), v in now.items() if (s, k) not in kept and v != default.get((s, k))]
    return ports, folders, [v for i, v in enumerate(lost) if v not in lost[:i]]


def project(name):
    """Store apps get compose projects of their own, so they can never take over a stack that's already there."""
    return f"rackglow-{name}"


def container_names(doc):
    return [_fill(s["container_name"], doc) for s in doc["services"].values() if s.get("container_name")]


def network_names(doc):
    """Networks with a name of their own; the others get the project's name in front."""
    return [_fill(n["name"], doc) for n in (doc.get("networks") or {}).values() if n and n.get("name")]
