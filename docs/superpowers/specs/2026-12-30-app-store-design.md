# App store: design

**Why:** start new self-hosted apps from the map, without a terminal or writing compose files, like the store in ZimaOS.

**Goals**
- A store window in the style of the map (English and German, phone too): icons, categories, search, installed apps marked.
- App page with description, ports, folders and (folded away) environment variables, since some apps need keys. All can be changed before installing; ports already in use are pointed out.
- Install with visible progress. The app then appears on the map by itself.
- Start, stop and remove, only for apps from the store. Removing keeps the app's data.

**Safety**
- Off by default. Switched on in the config, with a password that every change needs.
- Existing containers are never touched: store apps get their own compose project prefix (`rackglow-`).
- Write access goes through a second socket proxy on its own network; the existing one stays read-only.
- Recipes come from the internet: only known compose keys are let through, none that read files of the map's container.
  Compose runs with a clean environment, so a recipe can't pick up secrets from `.env`.
- Recipes can't join other stacks: no external networks or volumes, no `container:` modes, and an app's own network
  name must be free. Otherwise an app could reach the proxy that can write to Docker.
- Compose variables are only allowed in plain settings; anywhere else they could hide a right from the warning.
- Apps that ask for far-reaching rights show a warning first.

**Not in this version:** other store sources, other Docker hosts.

**Approaches**
1. *Compose CLI inside the map's container (picked):* runs the recipes exactly as intended; the image grows.
2. Creating containers through the Docker API ourselves: no extra binary, but a second, incomplete compose.
3. Only offering the compose file for copying: no write access needed, but no one-click install.

**Catalogue:** the built ZimaOS/CasaOS catalogue (`gh-pages` branch of IceWhaleTech/CasaOS-AppStore): one small index,
then one recipe per app when it is opened. Icons go through the map's server, so browsers load nothing from outside.

**Updates**
- An update is a recipe that differs from the one the app was installed from (kept in `app.json`), compared without the store's own
  texts. The catalogue's `content_hash` is no use for this: it changes for nearly every app whenever the catalogue is built.
- Everything keeps its present value, not only what the user typed: a changed default password or folder would lock an app out
  of its data. Ports and folders are matched by their place in the container, else by their old default; renamed services by
  container name or image. What finds no place is shown before confirming.
- Download first, then switch, then watch for crashes (10 seconds without one, 90 at most). On failure the image tags are pointed
  back (`latest` has moved by then) and the old compose file is started. Only crashes count: a slow or unhealthy start may be a
  data migration, and interrupting that does more harm.
