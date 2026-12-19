"""Keyboard and mouse output. pyautogui by default, pydirectinput for games on Windows."""
from __future__ import annotations

import time

from .errors import AppError


class Inputs:
    def __init__(self, use_directinput: bool = False):
        import pyautogui
        pyautogui.FAILSAFE = True          # slam the mouse into a screen corner to abort
        self.pg = pyautogui
        self.di = None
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

    def key_down(self, key):
        self._kb.keyDown(key)

    def key_up(self, key):
        self._kb.keyUp(key)

    def press(self, key, presses=1, interval=0.05):
        for _ in range(presses):
            self._kb.press(key)
            if presses > 1:
                time.sleep(interval)

    def hotkey(self, *keys):
        for k in keys:
            self._kb.keyDown(k)
        for k in reversed(keys):
            self._kb.keyUp(k)

    def write(self, text, interval=0.02):
        if self.di is None:
            self.pg.write(text, interval=interval)
            return
        for ch in text:                    # pydirectinput has no reliable write()
            if ch == " ":
                self.di.press("space")
            elif ch.isascii() and ch.isalnum() and ch.lower() == ch:
                self.di.press(ch)
            else:
                self.pg.write(ch)
            time.sleep(interval)

    def click(self, x, y, button="left", clicks=1):
        if self.di is None:
            self.pg.click(x, y, clicks=clicks, interval=0.1, button=button)
        else:
            self.di.moveTo(int(x), int(y))
            self.di.click(clicks=clicks, interval=0.1, button=button)

    def scroll(self, amount):
        self.pg.scroll(amount)
