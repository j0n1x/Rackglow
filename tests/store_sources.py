"""Asks each source of the app catalogue on its own, so the second can't cover for the first. Needs the
internet, so it isn't one of the unit tests; CI runs it inside the image."""
import json
import sys

from homelab_map.store import catalogue, recipe

failed, sources = False, catalogue.SOURCES
for source in sources:
    catalogue.SOURCES = (source,)
    try:
        apps = json.loads(catalogue.download("/index.json"))["apps"]
        app = next(a for a in apps if a["id"] == "org.icewhale.memos")
        doc = recipe.parse(catalogue.download(f"/apps/{app['id']}/docker-compose.yml").decode())
        icon = catalogue.download(f"/apps/{app['id']}/assets/{app['icon'].rsplit('/', 1)[-1]}")
        print(f"ok      {source}: {len(apps)} apps, recipe {doc['name']}, version {app.get('version')}, icon {len(icon)} bytes")
    except Exception as e:
        failed = True
        print(f"FAILED  {source}: {e!r}")
sys.exit(failed)
