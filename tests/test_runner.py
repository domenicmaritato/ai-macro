import threading
import time
import unittest
from unittest.mock import patch

from macro_app.config import DEFAULTS
from macro_app.finder import Match
from macro_app.runner import Runner


class FakeInputs:
    def __init__(self, *a, **k):
        self.events = []
    def key_down(self, k): self.events.append(("down", k))
    def key_up(self, k): self.events.append(("up", k))
    def press(self, k, presses=1): self.events.append(("press", k, presses))
    def hotkey(self, *k): self.events.append(("hotkey", k))
    def write(self, t, i=0): self.events.append(("write", t))
    def click(self, x, y, button="left", clicks=1): self.events.append(("click", x, y, button, clicks))
    def scroll(self, a): self.events.append(("scroll", a))


class FakeFinder:
    """Target 'btn' appears after `after` seconds."""
    def __init__(self, after=0.0):
        self.t0, self.after = time.time(), after
    def find(self, name, img=None):
        return Match(10, 20, "fake", (0, 0, 1, 1)) if time.time() - self.t0 >= self.after else None


def make(finder, **cfg):
    logs = []
    r = Runner(dict(DEFAULTS, poll_interval=0.01, **cfg), finder, logs.append)
    return r, logs


class RunnerTests(unittest.TestCase):
    def run_steps(self, runner, steps):
        fake = FakeInputs()
        with patch("macro_app.runner.Inputs", lambda *a, **k: fake):
            runner.run(steps)
        return fake.events

    def test_hold_until_then_click_then_hold(self):
        r, logs = make(FakeFinder(after=0.1))
        steps = [{"action": "repeat", "times": 2, "steps": [
            {"action": "hold_until", "key": "w", "target": "btn"},
            {"action": "click", "target": "btn"},
            {"action": "hold", "key": "w", "seconds": 0.05}]}]
        ev = self.run_steps(r, steps)
        self.assertEqual(ev[:3], [("down", "w"), ("up", "w"), ("click", 10, 20, "left", 1)])
        self.assertEqual(ev.count(("click", 10, 20, "left", 1)), 2)
        self.assertEqual(ev.count(("down", "w")), ev.count(("up", "w")))
        self.assertEqual(logs[-1], "Finished.")

    def test_timeout_releases_key_and_reports(self):
        r, logs = make(FakeFinder(after=999))
        ev = self.run_steps(r, [{"action": "hold_until", "key": "w", "target": "btn", "timeout": 0.1}])
        self.assertEqual(ev, [("down", "w"), ("up", "w")])
        self.assertTrue(any("never showed up" in m for m in logs))

    def test_click_not_found(self):
        r, logs = make(FakeFinder(after=999))
        ev = self.run_steps(r, [{"action": "click", "target": "btn", "timeout": 0.05}])
        self.assertEqual(ev, [])
        self.assertTrue(any("couldn't find 'btn'" in m for m in logs))

    def test_stop_during_forever_loop_releases_key(self):
        r, logs = make(FakeFinder(after=999))
        threading.Timer(0.2, r.stop.set).start()
        t0 = time.time()
        ev = self.run_steps(r, [{"action": "repeat", "times": "forever", "steps": [
            {"action": "hold_until", "key": "w", "target": "btn"}]}])
        self.assertLess(time.time() - t0, 2)
        self.assertEqual(ev.count(("down", "w")), ev.count(("up", "w")))
        self.assertEqual(logs[-1], "Stopped.")

    def test_simple_actions(self):
        r, _ = make(FakeFinder())
        ev = self.run_steps(r, [
            {"action": "type", "text": "hi", "interval": 0.0},
            {"action": "press", "key": "enter", "presses": 2},
            {"action": "hotkey", "keys": ["ctrl", "s"]},
            {"action": "scroll", "amount": -300},
            {"action": "click", "target": "btn", "button": "right", "clicks": 2}])
        self.assertEqual(ev, [("write", "hi"), ("press", "enter", 2), ("hotkey", ("ctrl", "s")),
                              ("scroll", -300), ("click", 10, 20, "right", 2)])


if __name__ == "__main__":
    unittest.main()
