# rackglow

A live map of your homelab that builds itself. Running machines pulse, dots travel along the
connections, and you can drag every machine to where you want it.

![A dark map of an example homelab: Proxmox, its virtual machines and a Docker host with grouped containers](docs/live.png)

<sub>Example data from the built-in demo, not a real network.</sub>

rackglow is based on [homelab-map](https://github.com/LionCityGaming/homelab-map), which does the hard
part: finding your machines and containers. rackglow adds the animated map. The original picture view
is still there under **Classic**.

## What it does

- Finds devices, VMs, LXCs and containers through Proxmox, Docker, UniFi and Caddy, all read-only
- CPU, memory and traffic of Proxmox machines every 10 seconds, plus NVIDIA temperatures if you want them
- Updates by itself about once a minute; stopped machines turn red and their line goes still
- Drag machines, pan, zoom and pinch; works on a phone. Positions are remembered in your browser
- Dark and light, English and German, and it respects "reduce motion"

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

**Proxmox token:** Datacenter > Permissions > API Tokens, then give the token itself the `PVEAuditor` role on `/`.

**Another Docker host:** run `tecnativa/docker-socket-proxy` there with `CONTAINERS=1`, reachable only
from your own network, and add it under `docker.hosts`.

**GPU temperature:** copy `extras/gpu_stats.py` to the machine with the NVIDIA card, start it with
`python3 gpu_stats.py <its address> 9101` and add the address under `sources.gpu`. It has no login either,
so bind it to a private address.

## Keep it private

The page has no login and shows names and IP addresses. Keep it on your home network or behind a VPN.
Never publish `config.yaml`, `.env`, `data/` or screenshots of your own map.

## Tests

```bash
pip install -r requirements.txt
python -m unittest discover tests
```

## Licence

MIT, see [LICENSE](LICENSE). Original work by the homelab-map contributors.
