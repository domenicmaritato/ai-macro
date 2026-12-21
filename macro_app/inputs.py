"""Keyboard and mouse output with optional extra input spacing."""
from __future__ import annotations

import time

from .errors import AppError


class Inputs:
    def __init__(self, use_directinput: bool = False, before_input=None, wait=time.sleep):
        import pyautogui
        pyautogui.FAILSAFE = True
        self.pg = pyautogui
        self.di = None
        self._before_input = before_input
        self._wait = wait
        if use_directinput:
            try:
                import pydirectinput
            except ImportError:
                raise AppError("DirectInput mode needs the pydirectinput package and "
                               "Windows:  pip install pydirectinput")
            pydirectinput.FAILSAFE = True
            self.di = pydirectinput

    @property
    def _kb(self):
        return self.di or self.pg

    def _ready(self):
        return self._before_input is None or self._before_input()

    def key_down(self, key):
        if not self._ready():
            return False
        self._kb.keyDown(key)
        return True

    def key_up(self, key):
        # Release immediately, even when STOP is pressed.
        self._kb.keyUp(key)

    def press(self, key, presses=1, interval=0.05):
        for _ in range(presses):
            if not self._ready():
                return
            self._kb.press(key)
            if presses > 1:
                self._wait(interval)

    def hotkey(self, *keys):
        if not self._ready():
            return
        # A shortcut is one logical input; never insert delays inside it.
        held = []
        try:
            for k in keys:
                self._kb.keyDown(k)
                held.append(k)
        finally:
            for k in reversed(held):
                self._kb.keyUp(k)

    def write(self, text, interval=0.02):
        if self.di is None and self._before_input is None:
            self.pg.write(text, interval=interval)
            return
        for ch in text:
            if not self._ready():
                return
            if self.di is None:
                self.pg.write(ch, _pause=False)
            elif ch == " ":
                self.di.press("space")
            elif ch.isascii() and ch.isalnum() and ch.lower() == ch:
                self.di.press(ch)
            else:
                self.pg.write(ch)
            self._wait(interval)
        if self.di is None and text:
            self._wait(self.pg.PAUSE)

    def click(self, x, y, button="left", clicks=1):
        if self._before_input is None:
            if self.di is None:
                self.pg.click(x, y, clicks=clicks, interval=0.1, button=button)
            else:
                self.di.moveTo(int(x), int(y))
                self.di.click(clicks=clicks, interval=0.1, button=button)
            return True

        for i in range(clicks):
            if not self._ready():
                return False
            if self.di is None:
                self.pg.click(x, y, button=button, _pause=False)
            else:
                if i == 0:
                    self.di.moveTo(int(x), int(y))
                self.di.click(button=button, _pause=False)
            self._wait(0.1)
        if clicks:
            self._wait(self._kb.PAUSE)
        return True

    def scroll(self, amount):
        if self._ready():
            self.pg.scroll(amount)
