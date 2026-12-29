import copy
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from homelab_map import stats
from homelab_map.config import DEFAULTS
from homelab_map.model import Graph, Node

spec = importlib.util.spec_from_file_location("train_stats", Path(__file__).parent.parent / "extras" / "train_stats.py")
train_stats = importlib.util.module_from_spec(spec)
spec.loader.exec_module(train_stats)

START = "Overriding: dataset = german\nOverriding: max_iters = 30000\nnumber of parameters: 14.50M\n"
STEPS = ("step 0: train loss 9.0301, val loss 9.0288\niter 0: loss 9.0222, time 20925.68ms, mfu -100.00%\n"
         "iter 50: loss 7.4867, time 665.31ms, mfu 0.45%\niter 100: loss 6.3855, time 698.08ms, mfu 0.44%\n"
         "iter 150: loss 5.5026, time 700.00ms, mfu 0.44%\n")


class TrainingLog(unittest.TestCase):
    def log(self, text, age=10):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        path = os.path.join(d.name, "train.log")
        Path(path).write_text(text, "utf8")
        return path, os.path.getmtime(path) + age

    def test_a_running_training_says_where_it_is_and_how_long_it_still_takes(self):
        path, now = self.log(START + STEPS)
        t = train_stats.read(path, now=now)
        self.assertEqual((t["state"], t["iter"], t["max_iters"], t["loss"], t["val_loss"]), ("running", 150, 30000, 5.5026, 9.0288))
        self.assertEqual(t["eta"], round(29850 * 0.69808))  # the middle of the four steps, not thrown off by the slow first one

    def test_finished_stopped_and_unknown_length(self):
        path, now = self.log(START.replace("30000", "150") + STEPS, age=9999)
        self.assertEqual(train_stats.read(path, now=now)["state"], "done")
        path, now = self.log(START + STEPS, age=9999)
        self.assertEqual(train_stats.read(path, now=now)["state"], "idle")
        path, now = self.log(STEPS)
        t = train_stats.read(path, now=now)
        self.assertEqual((t["state"], "max_iters" in t, "eta" in t), ("running", False, False))
        self.assertEqual(train_stats.read(path, 300, now=now)["max_iters"], 300)

    def test_a_log_without_steps_is_an_error_not_a_crash_later(self):
        path, now = self.log(START)
        with self.assertRaises(ValueError):
            train_stats.read(path, now=now)
        with self.assertRaises(OSError):
            train_stats.read(path + ".missing")


class TrainingOnTheMap(unittest.TestCase):
    def once(self, answer):
        cfg = copy.deepcopy(DEFAULTS)
        cfg["sources"]["training"] = [{"ip": "10.0.0.7", "url": "http://train"}]
        g = Graph()
        g.add(Node("c", "learn", "lxc", ip="10.0.0.7", parent="internet"))
        written, logs = [], []
        s = stats.Stats(cfg, written.append, logs.append)
        s.update_targets(g)
        with mock.patch.object(stats, "request_json", lambda op, url, **kw: (answer, {})):
            s.once()
        return json.loads(written[0]), logs

    def test_progress_lands_on_the_machine(self):
        out, _ = self.once({"state": "running", "iter": 150, "max_iters": 30000, "loss": 5.5, "eta": 20866, "x": "<b>"})
        self.assertEqual(out, {"c": {"train": {"state": "running", "iter": 150, "max_iters": 30000, "loss": 5.5, "eta": 20866}}})

    def test_no_line_when_nothing_is_training_or_the_answer_is_odd(self):
        self.assertEqual(self.once({"state": "idle", "iter": 150, "loss": 5.5})[0], {})
        out, logs = self.once({"state": "running", "iter": "many"})
        self.assertEqual((out, len(logs)), ({}, 1))


if __name__ == "__main__":
    unittest.main()
