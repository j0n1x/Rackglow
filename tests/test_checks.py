import copy
import os
import tempfile
import threading
import time
import socket
import unittest
from unittest import mock

from homelab_map import checks, drawio
from homelab_map.collect import collect
from homelab_map.config import DEFAULTS


def listener():
    s = socket.create_server(("127.0.0.1", 0))
    return s, s.getsockname()[1]


def closed_port():
    s, port = listener()
    s.close()
    return port


class Checks(unittest.TestCase):
    def build(self, devices):
        cfg = copy.deepcopy(DEFAULTS)
        cfg["devices"] = devices
        graph = collect(cfg)
        drawio.build(graph, cfg)  # must still be drawable
        return graph

    def test_a_service_must_accept_but_a_device_only_has_to_answer(self):
        s, port = listener()
        self.addCleanup(s.close)
        shut = closed_port()
        g = self.build([{"name": "Laptop", "check": f"127.0.0.1:{shut}", "services": [
            {"name": "Vault", "check": f"127.0.0.1:{port}", "url": "https://vault.example.com"},
            {"name": "Wiki", "check": f"127.0.0.1:{shut}"}]}])
        self.assertEqual(g.find("Laptop").state, "running")
        self.assertEqual((g.find("Vault").state, g.find("Vault").port), ("running", f":{port}"))
        self.assertEqual((g.find("Wiki").state, g.find("Wiki").sub()), ("offline", "offline"))
        self.assertEqual(g.find("Vault").parent, g.find("Laptop").id)
        self.assertEqual(len(g.warnings), 1)

    def test_silent_device_is_offline_after_a_second_try(self):
        with mock.patch("socket.create_connection", side_effect=TimeoutError) as connect:
            g = self.build([{"name": "VPS", "ip": "100.64.0.10", "parent": "internet", "check": "100.64.0.10:22"}])
        self.assertEqual(connect.call_count, 2)
        self.assertEqual((g.find("VPS").state, g.find("VPS").parent), ("offline", "internet"))

    def test_no_check_means_no_connection(self):
        with mock.patch("socket.create_connection") as connect:
            g = self.build([{"name": "NAS", "services": [{"name": "Files"}]}])
        connect.assert_not_called()
        self.assertEqual((g.find("NAS").state, g.find("Files").port), ("running", "no web UI"))

    def test_a_stuck_name_lookup_does_not_hold_up_the_map(self):
        stuck = threading.Event()
        self.addCleanup(stuck.set)
        with mock.patch("socket.create_connection", side_effect=lambda *a, **k: stuck.wait()), \
                mock.patch.object(checks, "LIMIT", .2):
            started = time.time()
            g = self.build([{"name": "NAS", "check": "nas.example:22"}])
        self.assertLess(time.time() - started, 5)
        self.assertEqual(g.find("NAS").state, "offline")

    def test_same_names_do_not_swallow_each_other(self):
        g = self.build([{"name": "A", "services": [{"name": "Wiki"}, {"name": "Wiki"}]}, {"name": "Wiki"}])
        self.assertEqual(sorted(n.kind for n in g.nodes.values() if n.name == "Wiki"),
                         ["container", "container", "physical"])

    def test_docker_wins_over_a_listed_service_and_caddy_finds_the_others(self):
        found = [{"name": "vaultwarden", "image": "", "state": "exited", "ports": [80], "private_ports": [80],
                  "labels": {"homelab-map.group": "X"}, "project": "", "host_network": False}]
        with tempfile.TemporaryDirectory() as d:
            caddyfile = os.path.join(d, "Caddyfile")
            with open(caddyfile, "w") as f:
                f.write("docs.example.com {\n  import public\n  reverse_proxy 10.0.0.5:3000\n}\n")
            cfg = copy.deepcopy(DEFAULTS)
            cfg["data_dir"] = d
            os.makedirs(os.path.join(d, "cache"))
            cfg["devices"] = [{"name": "Laptop", "ip": "10.0.0.5", "services": [
                {"name": "Vaultwarden", "url": "https://vault.example.com"}, {"name": "Wiki", "port": 3000}]}]
            cfg["sources"]["docker"]["hosts"] = [{"ip": "10.0.0.5", "endpoint": "tcp://x:1"}]
            cfg["sources"]["caddy"].update(enabled=True, caddyfile=caddyfile)
            with mock.patch("homelab_map.sources.docker.fetch", return_value=found):
                g = collect(cfg)
        vault = [n for n in g.nodes.values() if n.name == "Vaultwarden"]
        self.assertEqual([(n.state, n.url) for n in vault], [("stopped", "https://vault.example.com")])
        self.assertTrue(g.find("Wiki").public)

    def test_mistakes_become_warnings(self):
        g = self.build([{"name": "NAS", "check": "192.168.1.20", "services": [{"check": "1.2.3.4:5"}]}])
        self.assertEqual(g.find("NAS").state, "running")
        self.assertEqual(len(g.warnings), 2)

    def test_addresses(self):
        self.assertEqual(checks.parse("[fd00::1]:22"), ("fd00::1", 22))
        for bad in ("host", "fd00::1:22", ":22", "host:0", "host:ssh"):
            with self.assertRaises(ValueError, msg=bad):
                checks.parse(bad)


if __name__ == "__main__":
    unittest.main()
