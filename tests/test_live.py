import json
import tempfile
import unittest
from pathlib import Path

import copy
from homelab_map import runner
from homelab_map.config import DEFAULTS
from homelab_map.model import Graph, Node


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


if __name__ == "__main__":
    unittest.main()
