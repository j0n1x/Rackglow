"""Containers the user describes: a short form, or a compose file they paste.

Both end up as the same kind of document a catalogue recipe is, and go through the same checks. What's
special here: variables are filled in before anything is checked (so nothing hides behind one), and
folders written as ./data get a place on the machine itself instead of inside the map's container.
"""
import posixpath
import re
import unicodedata

from . import recipe
from .recipe import RecipeError

IMAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@-]{0,300}$")
ENV_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
VAR_RE = re.compile(r"\$(?:(?P<esc>\$)|(?P<plain>[A-Za-z_]\w*)|\{(?P<name>[A-Za-z_]\w*)(?::?-(?P<default>[^${}]*))?\})?")
MAX = 100                                   # rows of one kind in the form


def slug(title):
    """'Mein Wörterbuch' -> mein-woerterbuch"""
    text = str(title).strip().lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    name = re.sub(r"[^a-z0-9_]+", "-", text).strip("-_")[:40].rstrip("-_")
    if not name:
        raise RecipeError("name", str(title)[:60])
    return name


def _resolve(value, known):
    """Fill in ${VARIABLES} like compose does. There is no .env here, so one without a value is an error."""
    if isinstance(value, dict):
        return {k: _resolve(v, known) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve(v, known) for v in value]
    if not isinstance(value, str):
        return value

    def fill(m):
        if m["esc"]:
            return "$$"
        name = m["plain"] or m["name"]
        if name in known:
            return known[name].replace("$", "$$")
        if m["default"] is None:
            raise RecipeError("variable", "$" + name if name else value[m.start():m.start() + 30])
        return m["default"]
    return VAR_RE.sub(fill, value)


def _place(path, base):
    """./data -> <base>/data; full paths stay."""
    if path.startswith("/"):
        return path
    clean = posixpath.normpath(path)
    if path.startswith("~") or clean == ".." or clean.startswith("../"):
        raise RecipeError("folder", path)
    return posixpath.normpath(posixpath.join(base, clean))


def from_compose(text, name, known, base):
    doc = _resolve(recipe.parse(text, name), known)
    for s, i, source, _ in list(recipe._binds(doc)):
        vols = doc["services"][s]["volumes"]
        if isinstance(vols[i], dict):
            vols[i] = {**vols[i], "source": _place(source, base)}
        else:
            vols[i] = _place(source, base) + ":" + vols[i].split(":", 1)[1]
    return doc


def _rows(form, key):
    rows = form.get(key) or []
    if not isinstance(rows, list) or len(rows) > MAX or not all(isinstance(r, dict) for r in rows):
        raise RecipeError("request")
    return [{k: str(v).strip() if k != "value" else str(v) for k, v in r.items()} for r in rows]


def from_form(form, name, base):
    image = str(form.get("image") or "").strip()
    if not IMAGE_RE.match(image):
        raise RecipeError("image", image[:100])
    svc = {"image": image, "container_name": name, "restart": "unless-stopped"}
    ports = []
    for r in _rows(form, "ports"):
        inner, proto = r.get("target", ""), r.get("proto") or "tcp"
        if proto not in ("tcp", "udp"):
            raise RecipeError("request")
        recipe._check_port(inner, inner if recipe.PUBLISHED_RE.match(inner) else "1")
        ports.append(f"{recipe._check_port(r.get('port') or inner, inner)}:{inner}/{proto}")
    folders = []
    for r in _rows(form, "folders"):
        target = recipe._check_path(r.get("target", ""))
        source = recipe._check_path(r["path"]) if r.get("path") else base + target  # empty: a place of its own
        folders.append({"type": "bind", "source": source, "target": target})
    env = {}
    for r in _rows(form, "env"):
        if not ENV_RE.match(r.get("name", "")):
            raise RecipeError("env", r.get("name", "")[:60])
        env[r["name"]] = r.get("value", "").replace("$", "$$")  # meant literally
    svc.update({k: v for k, v in (("ports", ports), ("volumes", folders), ("environment", env)) if v})
    return {"name": name, "services": {name: svc}}


def risks(doc, folder):
    """On top of what recipe.risks() finds: ties to things that were there before."""
    out = recipe.risks(doc, [b[2] for b in recipe._binds(doc) if not recipe._inside(posixpath.normpath(b[2]), folder)])

    def add(*risk):
        if list(risk) not in out:
            out.append(list(risk))
    for svc in doc["services"].values():
        for key in ("network_mode", "pid", "ipc"):
            value = str(svc.get(key) or "")
            if value.startswith("container:"):
                add("joins", value.partition(":")[2])
        mode = str(svc.get("network_mode") or "bridge")
        if mode not in ("bridge", "none", "host", "default") and not mode.startswith(("service:", "container:")):
            add("network", mode)
    for code, key in (("network", "networks"), ("volume", "volumes")):
        for name, v in (doc.get(key) or {}).items():
            if isinstance(v, dict) and (v.get("external") not in (None, False, "false") or v.get("name")):
                add(code, str(v.get("name") or name))
    return out


def read(req, known, folder):
    """The request of the page -> (document, title). `folder` is where new folders go."""
    title = " ".join(str(req.get("title") or "").split())[:60]
    name = slug(title)
    base = f"{folder}/AppData/{name}"
    known = {**known, "AppID": name}
    try:
        if isinstance(req.get("compose"), str):
            doc = from_compose(req["compose"], name, known, base)
        elif isinstance(req.get("form"), dict):
            doc = from_form(req["form"], name, base)
        else:
            raise RecipeError("request")
        if not isinstance(doc.get("x-casaos") or {}, dict):
            raise RecipeError("recipe", "x-casaos")
        x = doc["x-casaos"] = dict(doc.get("x-casaos") or {})
        web = next((s for s, _, _, _, proto in recipe._ports(doc) if proto == "tcp"), None)
        if web and not x.get("port_map"):
            x.setdefault("main", web)       # the one with a page, not its database
        return doc, title, risks(doc, folder)
    except (AttributeError, KeyError, TypeError, ValueError, IndexError) as e:
        raise RecipeError("recipe", e)      # valid YAML, but not what compose expects there
