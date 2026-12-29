"""Is it there? For things no source reports on: a TCP connection to the `check` address in config.yaml.

A device counts as up when it answers at all, so a refused connection is enough. A service has to
accept the connection.
"""
from concurrent.futures import ThreadPoolExecutor, wait
import socket

TIMEOUT = 3
TRIES = 2       # one lost packet shouldn't turn a card red
LIMIT = TIMEOUT * TRIES + 2     # for all of them together: looking up a host name has no timeout of its own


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
    pool = ThreadPoolExecutor(max_workers=len(todo))
    jobs = [pool.submit(answers, host, port, node.kind != "container") for node, host, port in todo]
    done, _ = wait(jobs, timeout=LIMIT)
    pool.shutdown(wait=False)
    for (node, _, _), job in zip(todo, jobs):
        # a machine its own source already reports as stopped keeps that state: no answer is expected
        if not (job in done and job.result()) and node.state == "running":
            node.state = "offline"
            graph.warn(f"WARNING: {node.name} does not answer at {node.extra['check']}")
