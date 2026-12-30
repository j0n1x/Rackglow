# Own containers: design

**Why:** the store only covers its catalogue. Create and manage any container from the map, without a terminal.

**Goals**
- A form (name, image, ports, folders, environment variables) or a pasted compose file.
- Start, stop and remove for what was created this way. Removing keeps the data.
- Same window, languages and phone layout as the store; what's typed survives an error.

**How it works**
- Both ways end in the same document a catalogue recipe is, and use the store's password check, compose-key
  allowlist, job, project prefix (`rackglow-`) and write proxy. `app.json` marks them with `own` and the id `own:<name>`.
- Variables are filled in *before* the checks, so no port, folder or right can hide behind `${X:-...}`. One without
  a value is an error: compose would silently use an empty text.
- `./data` would mean a folder inside the map's container, so it is placed under `<folder>/AppData/<name>`.
- Far-reaching rights are sent back to the page first. The request only goes through with exactly that list accepted, so nothing can start that wasn't shown.
- Only images that are missing are pulled, so ones built on the machine work.

**Safety:** off by default with its own switch (`store.own_containers`), since the store alone limits what can be
started to the catalogue. Existing containers are never touched; name, port and project clashes are refused,
and like store apps, own ones can't join other stacks' networks, volumes or containers.

**Not in this version:** changing a container after creating it, containers that weren't created here, other Docker hosts.

**Approaches**
1. *One path through the store's code (picked):* form and compose file share all checks, little new code.
2. Creating form containers through the Docker API: no compose file, but second start/stop/remove and check logic.
3. Compose file only: least code, but no help for people who don't write compose.
