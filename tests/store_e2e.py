"""Installs, stops, starts and removes a real app through the running stack, the way the page does it.

Not one of the unit tests: it needs Docker, the internet and the stack from docker-compose.yml with the
store switched on. CI runs it. Set STORE_PASSWORD, or have it in .env.
"""
import json
import os
import subprocess
import time
import urllib.error
import urllib.request

BASE, APP, NAME, PORT = "http://127.0.0.1:8080", "org.icewhale.memos", "memos", "15230"


def password():
    if os.environ.get("STORE_PASSWORD"):
        return os.environ["STORE_PASSWORD"]
    with open(".env", encoding="utf8") as f:
        return next(line.split("=", 1)[1].strip() for line in f if line.startswith("STORE_PASSWORD="))


def call(what, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(f"{BASE}/api/store/{what}", data, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        with e:
            return e.code, json.load(e)


def docker(*args, ok=True):
    p = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=120)
    if ok and p.returncode:
        raise SystemExit(f"docker {' '.join(args)}: {p.stderr}")
    return p.stdout.strip() if ok else p.returncode


def until(what, seconds, check):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if check():
                print("ok     ", what, flush=True)
                return
        except OSError:
            pass
        time.sleep(1)
    raise SystemExit(f"FAILED  {what}")


def expect(what, found, wanted):
    if found != wanted:
        raise SystemExit(f"FAILED  {what}: {found!r}, not {wanted!r}")
    print("ok     ", what, flush=True)


def change(action, **body):
    code, answer = call(action, {"password": password(), **body})
    expect(f"{action} is accepted", (code, answer.get("error")), (200, None))

    def finished():
        job = call("status")[1]["job"]
        if job["state"] == "failed":
            raise SystemExit(f"FAILED  {action}: {job['error']}")
        return job["state"] == "done"
    until(f"{action} finishes", 400, finished)


def state():
    return next((a["state"] for a in call("status")[1]["apps"] if a["name"] == NAME), None)


def answers():
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/", timeout=5) as r:
        return r.status == 200


def main():
    until("the store reaches Docker", 60, lambda: call("status")[1]["problem"] is None)
    docker("run", "-d", "--name", "bystander", "busybox", "sleep", "3600")
    try:
        bystander = docker("inspect", "bystander", "--format", "{{.Id}} {{.State.StartedAt}}")

        # who may reach the proxy that can write
        net = docker("inspect", "homelab-map-docker-proxy", "--format", "{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}")
        ask = ("run", "--rm", "--network", net, "busybox", "wget", "-q", "-T", "5", "-O", "-")
        expect("other containers reach the read-only proxy", docker(*ask, "http://docker-proxy:2375/version", ok=False), 0)
        expect("but not the one that can write", docker(*ask, "http://docker-store-proxy:2375/version", ok=False), 1)
        expect("the read-only proxy refuses changes",
               docker(*ask, "--post-data=", "http://docker-proxy:2375/containers/bystander/stop", ok=False), 1)

        code, app = call(f"app?id={APP}")
        expect("the app opens and fits this processor", (code, app.get("fits")), (200, True))
        order = {"id": APP, "hash": app["hash"], "ports": {app["ports"][0]["key"]: PORT}}
        expect("a wrong password changes nothing", call("install", {**order, "password": "wrong"})[0], 403)
        change("install", **order)
        until("the app answers on the port that was asked for", 90, answers)
        expect("it runs", state(), "running")
        change("stop", name=NAME)
        expect("it is stopped", state(), "stopped")
        change("start", name=NAME)
        until("it answers again", 90, answers)
        change("remove", name=NAME)
        expect("it is gone from the store", state(), None)
        expect("and so are its containers", docker("ps", "-aq", "--filter", f"label=com.docker.compose.project=rackglow-{NAME}"), "")
        expect("its data is still there", docker("run", "--rm", "-v", f"{app['folders'][0]['path']}:/d:ro", "busybox", "sh", "-c",
                                                "ls -A /d | grep -q . && echo yes"), "yes")
        expect("other containers were left alone", docker("inspect", "bystander", "--format", "{{.Id}} {{.State.StartedAt}}"), bystander)
    finally:
        docker("rm", "-f", "bystander", ok=False)


if __name__ == "__main__":
    main()
