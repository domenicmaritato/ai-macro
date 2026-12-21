"""Runs a validated list of steps."""
from __future__ import annotations

import random
import threading
import time

from . import planner
from .config import DEFAULTS, validate_randomness
from .errors import AppError, MacroError
from .inputs import Inputs


class Runner:
    def __init__(self, cfg: dict, finder, log=print):
        self.cfg = cfg
        self.finder = finder
        self.log = log
        self.stop = threading.Event()
        self.inputs = None
        self._held: set = set()
        self._seen_input = False
        self._randomness = False
        self._delay_range = (0.1, 0.2)

    # ------------------------------------------------------------ public
    def run(self, steps: list) -> None:
        """Blocking. Always releases any keys it was holding, however it ends."""
        self._held = set()
        self._seen_input = False
        try:
            self._randomness = self.cfg.get("randomness_enabled", True)
            if self._randomness:
                self._delay_range = validate_randomness(
                    self.cfg.get("randomness_min", DEFAULTS["randomness_min"]),
                    self.cfg.get("randomness_max", DEFAULTS["randomness_max"]),
                )
            self.inputs = Inputs(
                self.cfg.get("use_directinput", False),
                before_input=self._before_input if self._randomness else None,
                wait=self._sleep,
            )
            if self._randomness:
                low, high = self._delay_range
                self.log(f"Input randomness: {low:.2f}-{high:.2f}s")
            self._run_steps(steps)
            self.log("Stopped." if self.stop.is_set() else "Finished.")
        except AppError as e:
            self.log(f"Stopped: {e}")
        except Exception as e:
            name = type(e).__name__
            if name == "FailSafeException":
                self.log("Stopped: the mouse hit a screen corner (safety stop).")
            else:
                self.log(f"Error: {name}: {e}")
        finally:
            self._release_all()

    # ------------------------------------------------------------ internals
    def _release_all(self):
        for k in list(self._held):
            try:
                self.inputs.key_up(k)
            except Exception:
                pass
        self._held.clear()

    def _sleep(self, seconds: float):
        self.stop.wait(max(0.0, seconds))

    def _before_input(self) -> bool:
        """Add extra delay before every logical input after the first."""
        if self.stop.is_set():
            return False
        if self._seen_input:
            self._sleep(random.uniform(*self._delay_range))
        if self.stop.is_set():
            return False
        self._seen_input = True
        return True

    def _poll(self, target: str, timeout: float, until_present: bool = True):
        """Wait until the target is present (or gone). Returns the Match / True, or None on timeout/stop."""
        end = time.monotonic() + timeout
        while not self.stop.is_set():
            match = self.finder.find(target)
            if until_present and match:
                return match
            if not until_present and not match:
                return True
            if time.monotonic() >= end:
                return None
            self._sleep(float(self.cfg["poll_interval"]))
        return None

    def _run_steps(self, steps: list):
        for step in steps:
            if self.stop.is_set():
                return
            self._do(step)

    def _do(self, s: dict):
        a = s["action"]
        cfg = self.cfg
        default_timeout = float(cfg["default_timeout"])

        if a == "repeat":
            n, i = s["times"], 0
            while not self.stop.is_set() and (n == "forever" or i < n):
                i += 1
                self.log(f"Round {i}" + ("" if n == "forever" else f" of {n}"))
                self._run_steps(s["steps"])
            return

        self.log(planner.describe(s))

        if a == "type":
            self.inputs.write(s["text"], s.get("interval", 0.02))
        elif a == "press":
            self.inputs.press(s["key"], s.get("presses", 1))
        elif a == "hotkey":
            self.inputs.hotkey(*s["keys"])
        elif a == "wait":
            self._sleep(s["seconds"])
        elif a == "scroll":
            self.inputs.scroll(s["amount"])
        elif a == "click":
            timeout = s.get("timeout") or float(cfg["click_timeout"])
            match = self._poll(s["target"], timeout)
            if self.stop.is_set():
                return
            if not match:
                raise MacroError(f"couldn't find '{s['target']}' on screen")
            if self.inputs.click(match.x, match.y, s.get("button", "left"), s.get("clicks", 1)):
                self.log(f"   clicked at ({match.x}, {match.y}) [{match.source}]")
        elif a == "wait_for":
            timeout = s.get("timeout") or default_timeout
            if not self._poll(s["target"], timeout) and not self.stop.is_set():
                raise MacroError(f"'{s['target']}' never showed up within {timeout:.0f}s")
        elif a == "wait_until_gone":
            timeout = s.get("timeout") or default_timeout
            if not self._poll(s["target"], timeout, until_present=False) and not self.stop.is_set():
                raise MacroError(f"'{s['target']}' didn't go away within {timeout:.0f}s")
        elif a == "hold":
            self._hold(s["key"], lambda: self._sleep(s["seconds"]))
        elif a == "hold_until":
            timeout = s.get("timeout") or default_timeout
            found = []

            def wait_for_target():
                found.append(self._poll(s["target"], timeout))
            self._hold(s["key"], wait_for_target)
            if not (found and found[0]) and not self.stop.is_set():
                raise MacroError(f"'{s['target']}' never showed up within {timeout:.0f}s")
        else:
            raise MacroError(f"don't know how to do '{a}'")

    def _hold(self, key: str, while_held):
        if not self.inputs.key_down(key):
            return
        self._held.add(key)
        try:
            while_held()
        finally:
            self.inputs.key_up(key)
            self._held.discard(key)
