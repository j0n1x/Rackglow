"""Is it there? For things no source reports on: a TCP connection to the `check` address in config.yaml.

A device counts as up when it answers at all, so a refused connection is enough. A service has to
accept the connection.
"""
from concurrent.futures import ThreadPoolExecutor
import socket

TIMEOUT = 3
TRIES = 2       # one lost packet shouldn't turn a card red


def parse(target):
    """"host:port" or "[ipv6]:port" -> (host, port); ValueError if it's neither."""
    host, sep, port = str(target).strip().rpartition(":")
    bare = host.strip("[]")
    if not sep or not bare or (":" in host and not host.startswith("[")) or not port.isdecimal() \
            or not 0 < int(port) < 65536:
        raise ValueError(f"'{target}' should look like 192.168.1.20:22")
    return bare, int(port)


def answers(host, port, refused_is_up=False):
    for _ in range(TRIES):
        try:
            with socket.create_connection((host, port), timeout=TIMEOUT):
                return True
        except ConnectionRefusedError:
            if refused_is_up:
                return True
        except (OSError, UnicodeError):
            pass
    return False


def apply(graph):
    """Try every node with a `check`, all at the same time, and mark the silent ones offline."""
    todo = []
    for node in graph.nodes.values():
        target = node.extra.get("check")
        if not target:
            continue
        try:
            todo.append((node, *parse(target)))
        except ValueError as e:
            graph.warn(f"WARNING: {node.name}: check {e}")
    if not todo:
        return
    with ThreadPoolExecutor(max_workers=16) as pool:
        up = list(pool.map(lambda t: answers(t[1], t[2], refused_is_up=t[0].kind != "container"), todo))
    for (node, _, _), ok in zip(todo, up):
        if not ok and node.state == "running":
            node.state = "offline"
            graph.warn(f"WARNING: {node.name} does not answer at {node.extra['check']}")
