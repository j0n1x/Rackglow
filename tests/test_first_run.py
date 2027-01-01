"""What people run into first: empty sections, typos in config.yaml, and files cut off by a power cut."""
import json
import os
import tempfile
import unittest
from unittest import mock

from homelab_map import config, runner
from homelab_map.collect import collect


class FirstRun(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        os.makedirs(os.path.join(self.dir, "cache"))

    def load(self, text):
        path = os.path.join(self.dir, "config.yaml")
        with open(path, "w", encoding="utf8") as f:
            f.write(text)
        return dict(config.load(path), data_dir=self.dir)

    def write(self, name, text):
        with open(os.path.join(self.dir, name), "w", encoding="utf8") as f:
            f.write(text)

    def test_sections_without_entries_keep_their_defaults(self):
        cfg = self.load("sources:\ndevices:\ncontainers:\n  groups:\n  hide:\noverrides:\n  hide:\noutputs:\nstore:\n")
        for key in ("sources", "devices", "containers", "overrides", "outputs", "store"):
            self.assertEqual(cfg[key], config.DEFAULTS[key], key)
        self.assertEqual(collect(cfg).warnings, [])

    def test_a_typo_in_the_yaml_is_explained(self):
        with self.assertRaisesRegex(config.ConfigError, "line 2"):
            self.load("title: x\nsources: [a: b: c\n")

    def test_a_folder_docker_made_in_place_of_the_config_is_explained(self):
        with self.assertRaisesRegex(config.ConfigError, "is a folder"):
            config.load(self.dir)

    def test_the_example_config_needs_no_secrets(self):
        example = os.path.join(os.path.dirname(__file__), "..", "config.example.yaml")
        with mock.patch.dict(os.environ, {}, clear=True):
            cfg = config.load(example)
        self.assertFalse(cfg["sources"]["unifi"]["enabled"])
        self.assertTrue(cfg["sources"]["docker"]["hosts"])

    def test_a_cut_off_state_file_starts_fresh(self):
        self.write("state.json", '{"digest": ')
        self.assertEqual(runner.load_state(self.dir), {})
        runner.save_state(self.dir, {"digest": "x"})
        self.assertEqual(runner.load_state(self.dir), {"digest": "x"})

    def test_cut_off_caches_do_not_stop_the_map(self):
        cfg = self.load("sources:\n  docker:\n    hosts:\n      - {ip: 192.0.2.1, endpoint: 'tcp://proxy:2375'}\n")
        for name in ("descriptions", "docker-192-0-2-1", "docker-192-0-2-1-ports"):
            self.write(f"cache/{name}.json", '{"a": ')
        raw = [{"Names": ["/jellyfin"], "State": "running", "Labels": {"homelab-map.group": "Media"},
                "Ports": [{"PublicPort": 8096, "PrivatePort": 8096, "Type": "tcp"}]}]
        with mock.patch("homelab_map.sources.docker.DockerClient.containers", return_value=raw):
            self.assertIn("Jellyfin", [n.name for n in collect(cfg).nodes.values()])
        with open(os.path.join(self.dir, "cache", "docker-192-0-2-1-ports.json"), encoding="utf8") as f:
            self.assertEqual(json.load(f), {"jellyfin": [8096]})

    def test_a_cut_off_cache_of_an_unreachable_source_is_a_warning(self):
        cfg = self.load("sources:\n  docker:\n    hosts:\n      - {ip: 192.0.2.1, endpoint: 'tcp://proxy:2375'}\n")
        self.write("cache/docker-192-0-2-1.json", '[{"na')
        with mock.patch("homelab_map.sources.docker.DockerClient.containers", side_effect=OSError("down")):
            self.assertIn("nothing cached yet", collect(cfg).warnings[0])


if __name__ == "__main__":
    unittest.main()
