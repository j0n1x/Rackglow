# Managing existing containers: design

**Why:** the map shows every container, but could only change the ones created through it. The owner decided on
2026-12-30 that it should also start, stop and remove the others.

**Goals**
- A list of the other containers on this machine in the store window, and a way there from a box on the map.
- Start, stop and remove, with the store's password, progress and job handling. One container at a time.

**Safety**
- Off by default with its own switch (`store.manage_containers`).
- Never listed, and so never changeable: the compose project the map runs in, anything named `homelab-map*`, and
  what is hidden by label or config. A request has to name the id and the name of a listed container.
- Removing never deletes volumes or folders. The dialog says what is lost, and starts on "Cancel".
- `--rm` containers can't be stopped, because that would delete them.
- The Docker API is used directly, through the store's write proxy: there is no compose file of ours to run.

**Not in this version:** changing settings, restarting, logs, whole compose projects at once, other Docker hosts.

**Approaches**
1. *Per container through the Docker API (picked):* works for everything, however it was started.
2. Per compose project: the map can't read the user's compose files, so it could stop a stack but not bring it back.
3. Adopting containers into the store: would need to rebuild their compose files, and gets it wrong for some.
