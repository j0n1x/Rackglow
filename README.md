# rackglow

**A live map of your homelab that builds itself.** It finds your machines and containers, shows what is
running and how busy it is, and highlights what has stopped.

![Animated map of an example homelab: dots travel from the internet to Proxmox, its virtual machines and a Docker host, then the view zooms in on the containers](docs/live.gif)

<sub>Example data from the built-in demo, not a real network.</sub>

[Install](#install) · [Keep it private](#keep-it-private) · [Licence](#licence)

## What it does

- **Finds everything itself.** Devices, VMs, LXCs and containers through Proxmox, Docker, UniFi and Caddy, all read-only
- **Takes in the rest.** Add a rented server or an old laptop in `config.yaml`; with a `check` address the live
  map turns it red when it stops answering
- **Shows live load.** CPU, memory and traffic of Proxmox machines every 10 seconds, plus NVIDIA temperatures if you want them
- **Makes problems visible.** Stopped machines turn red with a dashed line, high load turns yellow, then red
- **Arranges itself for your screen.** A tree on a computer, an indented list on a phone. Drag machines where you want them; your browser remembers
- **Traces the way.** Point at a machine to light up its connection back to the internet; click a running one to use it right there in a pop-up (or see its details)
- Dark and light, English and German, and it respects "reduce motion"
- **App store** (off by default): install apps on this machine from the ZimaOS/CasaOS catalogue, with one click, update them later, start your own containers from a form or a compose file, and manage the ones you already have
- **Demo mode** (button at the top): addresses, subnets and ports become placeholders, for screenshots and videos

| Light | Phone |
| --- | --- |
| <img src="docs/light.png" alt="The same map in the light theme" width="620"> | <img src="docs/phone.png" alt="The map on a phone, as an indented list" width="180"> |

Dots towards a Proxmox VM or LXC move faster the more traffic it has. Everywhere else they only show that
both ends are running.

## Install

You need Docker with Compose.

```bash
git clone https://github.com/j0n1x/rackglow.git && cd rackglow
cp config.example.yaml config.yaml
cp .env.example .env
```

1. In `config.yaml`, remove the sources you don't have (UniFi is switched on in the example) and fill in the rest.
   If you leave `containers:` without entries, write `containers: {}`.
2. Put passwords and tokens in `.env`, never in `config.yaml`.
3. Check what it finds, then start it:

```bash
docker compose run --rm homelab-map check
docker compose up -d --build
```

Open `http://<this machine>:8080`. All settings are explained in `config.example.yaml`.

**Update later:** `git pull && docker compose up -d --build`

**On ARM** (a Raspberry Pi, for example): first run `cp extras/docker-compose.arm.yml docker-compose.override.yml`.
draw.io's renderer only exists for amd64, so `/map.png` and `/map.pdf` are not made there; the live map and the app store work.

**As a file:** the map is also drawn as a still picture at `/map.png`, `/map.pdf` and `/map.drawio`.

**Proxmox token:** Datacenter > Permissions > API Tokens, then give the token itself the `PVEAuditor` role on `/`.

**Another Docker host:** run `tecnativa/docker-socket-proxy` there with `CONTAINERS=1`, reachable only
from your own network, and add it under `docker.hosts`.

**GPU temperature:** copy `extras/gpu_stats.py` to the machine with the NVIDIA card, start it with
`python3 gpu_stats.py <its address> 9101` and add the address under `sources.gpu`. It has no login either,
so bind it to a private address.

**Training progress:** training a model with [nanoGPT](https://github.com/karpathy/nanoGPT)? Send what
`train.py` prints to a file, copy `extras/train_stats.py` next to it, start it with
`python3 train_stats.py train.log <its address> 9102` and add the address under `sources.training`. The
machine then shows how far the run is, the loss and when it will be done. It only reads the log, and it
has no login either.

## App store

Browse about 180 self-hosted apps, change ports, folders and settings, and install them on the machine the
map runs on. You can update, start, stop and remove what you installed; removing keeps the app's data. Containers you
already have are never touched, unless you switch that on (see below).

1. In `.env`, add `COMPOSE_PROFILES=store` and `STORE_PASSWORD=<a long password>`.
2. In `config.yaml`, add:
   ```yaml
   store:
     password: ${STORE_PASSWORD}
     folder: /DATA      # where apps keep their data
   ```
3. `docker compose up -d --build`

**Know what you switch on.** Installing needs write access to Docker, which is as good as root on that
machine. It goes through a second socket proxy that only the map can reach, and every change needs the
password. The page itself is plain http, so anyone who can listen in on your network could read the password:
put the map behind HTTPS if you don't trust everyone in it. Apps are made by others; ones that ask for
far-reaching rights show a warning first. Many come with a default password: change it after installing.

**Updates:** a number on the App store button says how many of your apps have a newer version in the catalogue;
open the app and press *Update*. The new version is downloaded while the old one runs. Your ports, folders,
settings and data stay; what the new version has no place for, or which extra rights it wants, is listed
before you confirm. If it doesn't start, or keeps crashing in the first moments, the old version is started
again. What that can't undo is a new version converting its data, so back up what matters first. Apps the catalogue
pins to `latest` only show an update when their recipe changes. Old images stay on the disk until you run
`docker image prune -a`, which removes every image no container uses.

### Your own containers

With `own_containers: true` under `store:`, the store also has a button for containers that aren't in the
catalogue. Give it a name, then either

- fill in the form: image, ports, folders and environment variables. A folder without a place on the machine
  gets its own under `/DATA/AppData/<name>`; the container starts again by itself after a reboot; or
- paste a compose file. Relative folders like `./data` go to `/DATA/AppData/<name>`. There is no `.env` file,
  so put values in directly (`${PORT:-8080}` works, it uses the default). `build`, `env_file`, `secrets` and
  other keys that read files next to the compose file are refused.

You find them under "Installed", where you can start, stop and remove them; removing keeps their folders and
volumes. Before something gets far-reaching rights, you see what it is and have to confirm. Joining the network of
another container, or using its volumes, is refused. Not possible yet: changing a container after creating it (remove it and
create it again, the data is still there).

### Containers you already have

With `manage_containers: true` under `store:`, you can also start, stop and remove the other containers on this
machine: under "Other containers" in the store, or with "Manage" in the details of a container on the map. Every
change needs the store password.

- **Removing can't be undone.** Its folders and volumes stay, but the container's settings and everything else in
  it are gone. You need your compose file or the original command to create it again.
- Left out are the map's own containers, those with a `homelab-map.hide` label and those under `containers.hide`.
- The list has no login, like the map: whoever can open the page sees the names, images and states of all other
  containers, also of databases and helpers that the map doesn't draw.
- A container started with `--rm` can only be removed, since stopping would delete it.
- Only this machine: containers on other Docker hosts stay read-only.

The catalogue comes from [CasaOS-AppStore](https://github.com/IceWhaleTech/CasaOS-AppStore) by IceWhale.
rackglow isn't connected to them. Not possible yet: other catalogues, other Docker hosts.

## Keep it private

The page has no login and shows names and IP addresses. Keep it on your home network or behind a VPN.
Never publish `config.yaml`, `.env`, `data/` or screenshots of your own map.

## Tests

```bash
pip install -r requirements.txt
python -m unittest discover tests
```

CI also builds the images on amd64 and arm64 and installs a real app through them (`tests/store_e2e.py`).

## Licence

MIT, see [LICENSE](LICENSE). rackglow is based on [homelab-map](https://github.com/LionCityGaming/homelab-map),
which does the hard part: finding your machines and containers. Original work by the homelab-map contributors.
