# Security

homelab-map runs with read access to your network gear and publishes a map of your network, so
security problems matter here.

## Reporting a vulnerability

Please **don't open a public issue** for a security problem. Instead, use GitHub's private
reporting: the **Security** tab of this repository → **Report a vulnerability**.

Include what you found, how to reproduce it, and what an attacker could do with it. You'll get a
reply as soon as possible, and credit in the fix if you'd like it.

## Scope

In scope: anything in this repository that could leak credentials or network details, let someone
change something through the app, or run code (for example through device or container names,
config values, recipes from the app catalogue, or data returned by UniFi, Proxmox, Docker, Caddy or
BookStack). The app store is off by default; when it is on, anything that changes something without its
password, or lets a recipe reach the map's own files or secrets, is a vulnerability.

Creating own containers (`store.own_containers`) has a switch of its own, also off by default. Whoever has the
store password can then start any image with any rights, which is as good as root on that machine; that is what
the feature is for. In scope are: doing so without the password, a pasted compose file that reads files or
variables of the map's container, one that gets at containers, networks or volumes it didn't create,
and far-reaching rights that start without being shown first.

Managing containers that already exist (`store.manage_containers`) is a third switch, off by default. In scope
are: changing one without the password or while the switch is off, changing one that isn't in the list (hidden
ones, or the map's own stack), and deleting a volume or folder along with a container.

The deliberate trade-offs listed under **Security** in the README (the viewer has no login,
`verify_tls` is off by default, the socket proxy can read container settings) are documented
choices, but ideas for safer defaults are welcome as normal issues.
