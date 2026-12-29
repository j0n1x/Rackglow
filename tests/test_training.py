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

    def read(self, text, alive=None, age=10, max_iters=None):
        path, now = self.log(text, age)
        return train_stats.read(path, max_iters, now=now, alive=lambda p: alive)

    def test_a_running_training_says_where_it_is_and_how_long_it_still_takes(self):
        t = self.read(START + STEPS, alive=True)
        self.assertEqual((t["state"], t["iter"], t["max_iters"], t["loss"], t["val_loss"]), ("running", 150, 30000, 5.5026, 9.0288))
        self.assertEqual(t["eta"], round(29850 * 0.69808))  # the middle of the four steps, not thrown off by the slow first one

    def test_a_long_silence_does_not_hide_a_run_whose_process_is_still_there(self):
        self.assertEqual(self.read(START + STEPS, alive=True, age=9999)["state"], "running")
        self.assertEqual(self.read(START + STEPS, alive=False)["state"], "idle")
        self.assertEqual(self.read(START + STEPS, alive=None, age=9999)["state"], "idle")
        self.assertEqual(self.read(START + STEPS, alive=None)["state"], "running")

    def test_done_also_when_the_last_step_is_not_one_that_gets_printed(self):
        for total in ("150", "170", "199"):  # printed every 50 steps: 170 and 199 never show up in the log
            t = self.read(START.replace("30000", total) + STEPS, alive=False)
            self.assertEqual((t["state"], "eta" in t), ("done", False), total)
        self.assertEqual(self.read(START.replace("30000", "200") + STEPS, alive=False)["state"], "idle")
        self.assertEqual(self.read(START.replace("30000", "150") + STEPS, alive=True)["state"], "running")  # still saving

    def test_unknown_length(self):
        t = self.read(STEPS, alive=True)
        self.assertEqual((t["state"], "max_iters" in t, "eta" in t), ("running", False, False))
        self.assertEqual(self.read(STEPS, alive=True, max_iters=300)["max_iters"], 300)

    def test_only_the_last_run_in_a_log_counts(self):
        second = START.replace("30000", "500") + "step 0: train loss 8.1, val loss 8.2\niter 0: loss 8.0, time 900.00ms, mfu -100.00%\n"
        t = self.read(START + STEPS + second, alive=True)
        self.assertEqual((t["iter"], t["max_iters"], t["loss"], t["val_loss"]), (0, 500, 8.0, 8.2))
        t = self.read(START + STEPS + "iter 0: loss 8.0, time 900.00ms, mfu -100.00%\n", alive=True)  # restarted, settings not printed
        self.assertEqual((t["iter"], "max_iters" in t, "val_loss" in t), (0, False, False))
        padding = "x" * 70 + "\n"
        big = START + STEPS + padding * 70000 + second   # the second run's settings are far beyond the start of the file
        self.assertEqual(self.read(big, alive=True)["max_iters"], 500)

    def test_a_log_without_steps_is_an_error_not_a_crash_later(self):
        with self.assertRaises(ValueError):
            self.read(START)
        with self.assertRaises(OSError):
            train_stats.read("/nonexistent/train.log")

    def test_sees_who_is_writing_the_log(self):
        path, _ = self.log(START + STEPS)
        if train_stats.writing(path) is None:
            self.skipTest("no /proc here")
        self.assertFalse(train_stats.writing(path))
        with open(path) as watching:
            self.assertFalse(train_stats.writing(path))
        with open(path, "a"):
            self.assertTrue(train_stats.writing(path))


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

    def test_a_password_in_the_address_stays_out_of_the_log(self):
        cfg = copy.deepcopy(DEFAULTS)
        cfg["sources"]["training"] = [{"ip": "10.0.0.7", "url": "http://me:hunter2@train.lan:9102/?key=abc"}]
        g = Graph()
        g.add(Node("c", "learn", "lxc", ip="10.0.0.7", parent="internet"))
        logs = []
        s = stats.Stats(cfg, lambda d: None, logs.append)
        s.update_targets(g)
        with mock.patch.object(stats, "request_json", side_effect=OSError("down")):
            s.once()
        self.assertEqual((len(logs), "hunter2" in logs[0], "abc" in logs[0], "train.lan" in logs[0]), (1, False, False, True))


if __name__ == "__main__":
    unittest.main()
