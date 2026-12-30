"""Installs, updates, stops, starts and removes a real app, an own container and one that was there before through the running stack, the way the page does it.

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


def state(name=NAME):
    return next((a["state"] for a in call("status")[1]["apps"] if a["name"] == name), None)


def answers():
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/", timeout=5) as r:
        return r.status == 200


def own_container():
    compose = """
services:
  web:
    image: busybox:${TAG:-latest}
    command: sh -c 'echo hello > /www/index.html; exec httpd -f -h /www'
    init: true
    cap_add: [NET_ADMIN]
    ports: ["%s:80"]
    volumes: ["./www:/www"]
""" % PORT
    order = {"title": "CI Web", "compose": compose}
    code, answer = call("create", {"password": password(), **order})
    expect("rights are shown before anything starts", (code, answer.get("risks"), state("ci-web")), (409, [["cap", "NET_ADMIN"]], None))
    change("create", **order, accept=answer["risks"])
    until("the own container answers", 60, answers)
    change("stop", name="ci-web")
    expect("it is stopped", state("ci-web"), "stopped")
    change("start", name="ci-web")
    until("it answers again", 60, answers)
    change("remove", name="ci-web")
    expect("it is gone", (state("ci-web"), docker("ps", "-aq", "--filter", "label=com.docker.compose.project=rackglow-ci-web")), (None, ""))
    change("create", title="CI Form", form={"image": "busybox", "env": [{"name": "A", "value": "$b"}], "folders": [{"target": "/data"}]})
    expect("the form's settings arrive", docker("inspect", "ci-form", "--format", "{{index .Config.Env 0}} {{(index .Mounts 0).Source}}"),
           "A=$b /DATA/AppData/ci-form/data")
    expect("the bystander can't be removed", call("remove", {"password": password(), "name": "bystander"})[0], 404)
    change("remove", name="ci-form")


def existing_containers():
    docker("volume", "create", "ci-keep")
    docker("run", "-d", "--init", "--name", "ci-old", "-v", "ci-keep:/v", "busybox", "sh", "-c", "echo kept > /v/f; sleep 3600")
    docker("run", "-d", "--init", "--rm", "--name", "ci-fleeting", "busybox", "sleep", "3600")

    def listed():
        return {c["name"]: c for c in call("status")[1]["others"]}

    def running(name):
        return docker("ps", "-a", "--filter", f"name=^{name}$", "--format", "{{.State}}")
    found = listed()
    expect("the map's own containers are not in the list", [n for n in found if n.startswith("homelab-map")], [])
    old, fleeting = ({"name": n, "container": found[n]["id"]} for n in ("ci-old", "ci-fleeting"))
    for name in ("homelab-map", "homelab-map-docker-store-proxy"):
        own = {"name": name, "container": "ctr:" + docker("inspect", name, "--format", "{{.Id}}")}
        expect(f"{name} can't be stopped", call("stop", {"password": password(), **own})[0], 404)
    change("stop", **old)
    expect("it is stopped", (running("ci-old"), listed()["ci-old"]["state"]), ("exited", "stopped"))
    change("start", **old)
    expect("it runs again", running("ci-old"), "running")
    change("remove", **old)
    expect("it is gone", (running("ci-old"), "ci-old" in listed()), ("", False))
    expect("its volume is still there", docker("run", "--rm", "-v", "ci-keep:/v", "busybox", "cat", "/v/f"), "kept")
    expect("one started with --rm is not stopped by accident", call("stop", {"password": password(), **fleeting})[1]["error"], "vanishes")
    change("remove", **fleeting)
    expect("but can be removed", running("ci-fleeting"), "")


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

        # an update: pretend the app was installed from an older recipe
        docker("exec", "homelab-map", "python", "-c", f"""
import json
path = "/data/store/apps/{NAME}/app.json"
record = json.load(open(path))
record.update(version="0.0.1", recipe=record["recipe"].replace("image:", "init: true\\n    image:", 1))
json.dump(record, open(path, "w"))""")
        before = docker("inspect", NAME, "--format", "{{json .Mounts}}")
        update = call(f"app?id={APP}")[1]["update"]
        expect("the update is offered", update and update["from"], "0.0.1")
        change("update", name=NAME, hash=app["hash"])
        until("it answers on the same port after the update", 90, answers)
        expect("its folders are the same", docker("inspect", NAME, "--format", "{{json .Mounts}}"), before)
        expect("and it is up to date", call(f"app?id={APP}")[1]["update"], None)

        change("stop", name=NAME)
        expect("it is stopped", state(), "stopped")
        change("start", name=NAME)
        until("it answers again", 90, answers)
        change("remove", name=NAME)
        expect("it is gone from the store", state(), None)
        expect("and so are its containers", docker("ps", "-aq", "--filter", f"label=com.docker.compose.project=rackglow-{NAME}"), "")
        expect("its data is still there", docker("run", "--rm", "-v", f"{app['folders'][0]['path']}:/d:ro", "busybox", "sh", "-c",
                                                "ls -A /d | grep -q . && echo yes"), "yes")
        own_container()
        existing_containers()
        expect("other containers were left alone", docker("inspect", "bystander", "--format", "{{.Id}} {{.State.StartedAt}}"), bystander)
    finally:
        docker("rm", "-f", "bystander", "ci-old", "ci-fleeting", ok=False)


if __name__ == "__main__":
    main()
