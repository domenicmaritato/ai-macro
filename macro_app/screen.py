"""Screen capture helpers. pyautogui is imported lazily so tests can run headless."""
from __future__ import annotations


def grab():
    """Full-screen screenshot as a PIL image (physical pixels)."""
    import pyautogui
    return pyautogui.screenshot()


def scale_for(img) -> float:
    """Screenshot pixels per click-coordinate unit (2.0 on Retina Macs, 1.0 usually)."""
    import pyautogui
    width, _ = pyautogui.size()
    return img.width / width
