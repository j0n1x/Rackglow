"""Build the graph: run every enabled source, add manual devices, then apply overrides."""
import json
import os

from . import checks
from .model import Graph, Node, KINDS, norm_mac
from .sources import caddy, docker, proxmox, unifi


def collect(cfg):
    graph = Graph(cfg["internet_label"])
    src, data_dir = cfg["sources"], cfg["data_dir"]
    if src["unifi"]["enabled"]:
        unifi.apply(graph, src["unifi"], data_dir)
    if src["proxmox"]["enabled"]:
        proxmox.apply(graph, src["proxmox"], data_dir)
    add_devices(graph, cfg["devices"])
    if src["docker"]["hosts"]:
        cache_file = os.path.join(data_dir, "cache", "descriptions.json")
        describe_cache = json.load(open(cache_file, encoding="utf8")) if os.path.exists(cache_file) else {}
        docker.apply(graph, src["docker"], cfg["containers"], data_dir, describe_cache)
        os.makedirs(os.path.dirname(cache_file), exist_ok=True)
        with open(cache_file, "w", encoding="utf8") as f:
            json.dump(describe_cache, f, indent=1)
        drop_known_services(graph)
    apply_overrides(graph, cfg["overrides"])
    if src["caddy"]["enabled"]:
        caddy.apply(graph, src["caddy"], data_dir)
    graph.repair()
    checks.apply(graph)
    return graph


def drop_known_services(graph):
    """Docker has the final say: a service from config.yaml that it reports too is drawn once."""
    for svc in [n for n in graph.nodes.values() if n.id.startswith("svc:")]:
        for c in graph.children(svc.parent):
            if c.source == "docker" and svc.name.lower() in (c.name.lower(), c.extra["container"].lower()):
                c.url = c.url or svc.url
                graph.remove(svc.id)
                break


def add_devices(graph, devices):
    """Devices from config.yaml: added, or merged into one a source already found (same MAC/IP/name)."""
    services = []
    for d in devices:
        if not d.get("name"):
            graph.warn(f"WARNING: a device in config.yaml has no name: {d}")
            continue
        node = (graph.by_mac(d["mac"]) if d.get("mac") else None) or (graph.by_ip(d["ip"]) if d.get("ip") else None) \
            or graph.by_name(d["name"])
        if node is None:
            node = graph.add(Node(f"manual:{d['name']}", d["name"], "physical", source="manual"))
        node.name = d["name"]
        for key in ("ip", "lane"):
            if d.get(key):
                setattr(node, key, str(d[key]))
        if d.get("mac"):
            node.mac = norm_mac(d["mac"])
        if d.get("kind"):
            node.kind = d["kind"] if d["kind"] in KINDS else "physical"
        if d.get("lane"):
            node.lane_kind = d.get("lane_kind", "network")
        if d.get("check"):
            node.extra["check"] = str(d["check"])
        node.extra["wanted_parent"] = d.get("parent", "")
        services.append((node, d.get("services") or []))
    for n in list(graph.nodes.values()):  # parents last, so a device can hang off one defined after it
        ref = n.extra.pop("wanted_parent", None)
        if ref:
            parent = graph.find(ref)
            if parent:
                n.parent = parent.id
            else:
                graph.warn(f"WARNING: {n.name}: parent '{ref}' in config.yaml matches no device")
    for node, listed in services:  # after every device, so a device is never mistaken for a service
        add_services(graph, node, listed)


def add_services(graph, device, services):
    """What runs on a device whose Docker can't be read: drawn like its containers."""
    for s in services:
        if not isinstance(s, dict) or not s.get("name"):
            graph.warn(f"WARNING: {device.name}: a service in config.yaml has no name: {s}")
            continue
        name, group, check = str(s["name"]), str(s.get("group") or "Services"), str(s.get("check") or "")
        port = s.get("port") or check.rpartition(":")[2]
        node_id = f"svc:{device.id}:{name}"
        while node_id in graph.nodes:  # two with the same name
            node_id += "+"
        graph.add(Node(node_id, name, "container", parent=device.id,
                       port=f":{port}" if port else "no web UI", url=str(s.get("url") or ""),
                       lane=group, lane_kind="group", source="manual",
                       extra={"container": name, "image": "", "private_ports": [],
                              "ports": [int(port)] if str(port).isdecimal() else [],
                              "labels": {"homelab-map.group": group}, "project": "", "check": check}))
        device.docker_host = True


def apply_overrides(graph, ov):
    before = {ref: graph.find(ref) for ref in ov.get("url") or {}}  # by the name from before a rename, too
    for ref, name in (ov.get("rename") or {}).items():
        node = graph.find(ref)
        if node:
            node.name = str(name)
        else:
            graph.warn(f"WARNING: overrides.rename: '{ref}' matches no device")
    for ref, kind in (ov.get("kind") or {}).items():
        node = graph.find(ref)
        if node and kind in KINDS:
            node.kind = kind
    for ref, parent_ref in (ov.get("parent") or {}).items():
        node, parent = graph.find(ref), graph.find(parent_ref)
        if node and parent:
            node.parent = parent.id
            node.lane, node.lane_kind = ("", "") if node.lane_kind == "network" else (node.lane, node.lane_kind)
        else:
            graph.warn(f"WARNING: overrides.parent: '{ref}' or '{parent_ref}' matches no device")
    for ref, url in (ov.get("url") or {}).items():  # what opens when you click the machine on the live map
        node = graph.find(ref) or before[ref]
        if node:
            node.url = str(url)
        else:
            graph.warn(f"WARNING: overrides.url: '{ref}' matches no device")
    for ref in ov.get("hide") or []:
        node = graph.find(ref)
        if node:
            graph.remove(node.id)
