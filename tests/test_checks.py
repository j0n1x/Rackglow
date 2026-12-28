import copy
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
