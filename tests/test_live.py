import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import copy
from homelab_map import runner, stats
from homelab_map.collect import apply_overrides
from homelab_map.config import DEFAULTS
from homelab_map.model import Graph, Node
from homelab_map.outputs import web


class LiveMap(unittest.TestCase):
    def test_graph_json_has_only_public_fields(self):
        g = Graph()
        g.add(Node("a", "NAS", "physical", ip="192.168.1.2", mac="aa:bb:cc:dd:ee:ff", parent="internet",
                   extra={"labels": {"secret": "hunter2"}}))
        text = runner.graph_json({"title": "T"}, g).decode()
        self.assertNotIn("aa:bb", text)
        self.assertNotIn("hunter2", text)
        self.assertEqual([n["name"] for n in json.loads(text)["nodes"]], ["Internet", "NAS"])

    def test_written_even_when_no_picture_is_made(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = copy.deepcopy(DEFAULTS)
            cfg.update(data_dir=d, devices=[{"name": "NAS", "ip": "192.168.1.2"}])
            cfg["outputs"]["files"]["enabled"] = cfg["outputs"]["web"]["enabled"] = False
            runner.run_once(cfg, {})
            self.assertIn("NAS", (Path(d) / "output" / "graph.json").read_text("utf8"))


    def test_start_page_is_the_live_map_and_the_old_viewer_is_removed(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "classic.html").write_text("old", "utf8")
            server = web.start(d, 0)
            server.shutdown()
            server.server_close()
            self.assertFalse((Path(d) / "classic.html").exists())
            page = (Path(d) / "index.html").read_text("utf8")
            self.assertIn("graph.json", page)
            self.assertNotIn("classic", page)


class ServiceAddress(unittest.TestCase):
    def test_url_override_works_with_the_old_and_the_new_name(self):
        g = Graph()
        for i in "ab":
            g.add(Node(i, f"old-{i}", "lxc", parent="internet"))
        apply_overrides(g, {"rename": {"old-a": "A", "old-b": "B"}, "url": {"old-a": "http://a", "B": "http://b"}})
        self.assertEqual((g.nodes["a"].url, g.nodes["b"].url, g.warnings), ("http://a", "http://b", []))


class LiveNumbers(unittest.TestCase):
    def test_numbers_land_on_the_right_node_and_traffic_is_a_rate(self):
        cfg = copy.deepcopy(DEFAULTS)
        cfg["sources"]["proxmox"].update(enabled=True, url="https://pve", token_id="a", token_secret="b")
        cfg["sources"]["gpu"] = [{"ip": "10.0.0.5", "url": "http://gpu"}]
        g = Graph()
        g.add(Node("h", "pve", "physical", parent="internet", extra={"pve": "node/pve"}))
        g.add(Node("c", "ai", "lxc", ip="10.0.0.5", parent="h", extra={"pve": "guest/101"}))
        written, net = [], [1000]

        def fake(op, url, **kw):
            if url == "http://gpu":
                return {"temp": 61, "util": 5, "mem": 1, "maxmem": 4}, {}
            return {"data": [{"type": "node", "node": "pve", "status": "online", "cpu": .25, "mem": 1, "maxmem": 2},
                             {"type": "lxc", "vmid": 101, "node": "pve", "status": "running", "cpu": .5, "mem": 1,
                              "maxmem": 4, "netin": net[0], "netout": 0},
                             {"type": "storage", "node": "pve", "status": "available"}]}, {}
        s = stats.Stats(cfg, written.append, lambda m: None)
        s.update_targets(g)
        with mock.patch.object(stats, "request_json", fake), mock.patch.object(stats.time, "time", side_effect=[100, 110, 120]):
            s.once()
            net[0] = 21000
            s.once()
            s.once()  # counters not refreshed yet: keep the last rate
        a, b, c = map(json.loads, written)
        self.assertEqual((a["h"]["cpu"], a["c"]["cpu"], a["c"]["net"], a["c"]["gpu"]["temp"]), (25, 50, 0, 61))
        self.assertEqual((b["c"]["net"], c["c"]["net"]), (2000, 2000))

    def test_a_source_that_is_down_is_reported_once(self):
        cfg = copy.deepcopy(DEFAULTS)
        cfg["sources"]["proxmox"].update(enabled=True, url="https://pve")
        logs = []
        s = stats.Stats(cfg, lambda d: None, logs.append)
        with mock.patch.object(stats, "request_json", side_effect=OSError("down")):
            s.once()
            s.once()
        self.assertEqual(len(logs), 1)


if __name__ == "__main__":
    unittest.main()
