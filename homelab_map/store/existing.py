"""The containers that were there before: list, start, stop and remove them, one by one.

They aren't ours, so there is no compose file to work with: everything goes straight to the Docker API,
and only for a container that is in the list the page was given. The map's own containers never are.
"""
import re
import socket
import time

from . import recipe
from .recipe import RecipeError

PREFIX = "ctr:"                             # the job's and the page's id of such a container
OURS = "homelab-map"                        # container_name of everything in docker-compose.yml starts with it
ID_RE = re.compile(r"^[0-9a-f]{64}$")
STATES = {"running": "running", "restarting": "restarting", "paused": "paused"}


def _name(c):
    """With links, a container also has names like /other/alias."""
    names = [n.lstrip("/") for n in c.get("Names") or []]
    return next((n for n in names if "/" not in n), "") or c["Id"][:12]


def _project(c):
    return (c.get("Labels") or {}).get("com.docker.compose.project") or ""


def listed(containers, apps, hide, me=None):
    """What may be managed: not what the map hides, the store's own apps, or the stack the map runs in."""
    me = me or socket.gethostname()         # in a container, the start of its id
    mine = {_project(c) for c in containers if len(me) >= 12 and c["Id"].startswith(me)} - {""}
    skip = mine | {recipe.project(name) for name in apps}
    out = []
    for c in containers:
        name, labels = _name(c), c.get("Labels") or {}
        if _project(c) in skip or name.startswith(OURS) or len(me) >= 12 and c["Id"].startswith(me) or name in hide \
                or str(labels.get("homelab-map.hide", "")).lower() in ("1", "true", "yes"):
            continue
        out.append({"id": PREFIX + c["Id"], "name": name, "image": c.get("Image") or "", "project": _project(c),
                    "state": STATES.get(c.get("State"), "stopped")})
    return sorted(out, key=lambda c: c["name"].lower())


def pick(found, req):
    """The container a request means. Id and name have to match, so it is the very one the page showed."""
    for c in found:
        if c["id"] == req.get("container") and c["name"] == req.get("name") and ID_RE.match(c["id"][len(PREFIX):]):
            return c
    raise RecipeError("unknown", str(req.get("name"))[:100])


def vanishes(client, container):
    """Started with --rm: stopping it would delete it."""
    settings = client.get(f"/containers/{container[len(PREFIX):]}/json").get("HostConfig") or {}
    return bool(settings.get("AutoRemove"))


def _delete(client, path):
    """One started with --rm goes by itself once it's stopped: then it's gone already, or about to be."""
    for _ in range(60):
        try:
            return client.ask("DELETE", path, also=(404,), timeout=300)
        except RuntimeError as e:
            if "already in progress" not in str(e):
                raise
        time.sleep(.5)
    raise RuntimeError("Docker is still removing it")


def act(client, action, container):
    """'' when it worked, else what went wrong. Volumes are never deleted along with a container."""
    path = f"/containers/{container[len(PREFIX):]}"
    try:
        if action == "start":
            client.ask("POST", path + "/start", also=(304,))
        else:
            client.ask("POST", path + "/stop", also=(304,), timeout=300)  # some take their time to shut down
        if action == "remove":
            _delete(client, path)
    except (OSError, RuntimeError) as e:
        said = re.search(r'\{"message":"(.*?)"\}', str(e))
        return said[1] if said else str(e) or repr(e)
    return ""
