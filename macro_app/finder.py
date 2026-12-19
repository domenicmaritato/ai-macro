"""Finds things on screen. Order of attempts for a target name:

1. a taught/remembered image   (fast, exact)
2. "text:Accept"               (OCR, optional)
3. a colour word, "green ..."  (colour blob, fast)
4. anything else               (local vision model; the result is remembered as an image)
"""
from __future__ import annotations

import base64
import difflib
import io
import re
import time
from dataclasses import dataclass

import cv2
import numpy as np

from . import ollama, screen
from .errors import FinderError
from .storage import normalize

# OpenCV hue runs 0-179. These are deliberately generous; tweak if a colour misfires.
COLOR_RANGES = {
    "red": [((0, 120, 80), (10, 255, 255)), ((170, 120, 80), (179, 255, 255))],
    "orange": [((11, 120, 100), (20, 255, 255))],
    "yellow": [((21, 100, 100), (34, 255, 255))],
    "green": [((40, 80, 80), (85, 255, 255))],
    "blue": [((95, 100, 80), (130, 255, 255))],
    "purple": [((131, 60, 60), (155, 255, 255))],
    "pink": [((156, 60, 120), (169, 255, 255))],
}
COLOR_RE = re.compile(r"\b(" + "|".join(COLOR_RANGES) + r")\b")

_NUM = r"(-?\d+(?:\.\d+)?)"
BBOX_RE = re.compile(r"\[\s*" + r"\s*,\s*".join([_NUM] * 4) + r"\s*\]")


@dataclass
class Match:
    x: int            # where to click (in pyautogui coordinates)
    y: int
    source: str       # "image", "color:green", "text", "vision"
    box: tuple        # (x0, y0, x1, y1) in screenshot pixels, for debugging


# ---------------------------------------------------------------- pure helpers

def color_in(text: str):
    m = COLOR_RE.search(text.lower())
    return m.group(1) if m else None


def find_color(img, color: str, min_area: float):
    """Bounding box (x0, y0, x1, y1) of the biggest blob of that colour, or None."""
    hsv = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2HSV)
    mask = None
    for lo, hi in COLOR_RANGES[color]:
        part = cv2.inRange(hsv, np.array(lo, dtype=np.uint8), np.array(hi, dtype=np.uint8))
        mask = part if mask is None else cv2.bitwise_or(mask, part)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    big = max(contours, key=cv2.contourArea)
    if cv2.contourArea(big) < min_area:
        return None
    x, y, w, h = cv2.boundingRect(big)
    return (x, y, x + w, y + h)


def find_template(img, template, confidence: float):
    """Bounding box of the best template match (BGR numpy array), or None."""
    hay = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)
    th, tw = template.shape[:2]
    if th > hay.shape[0] or tw > hay.shape[1]:
        return None
    result = cv2.matchTemplate(hay, template, cv2.TM_CCOEFF_NORMED)
    _, best, _, loc = cv2.minMaxLoc(result)
    if best >= confidence:
        return (loc[0], loc[1], loc[0] + tw, loc[1] + th)
    return None


def parse_bbox(text: str):
    """Pull the first [x1, y1, x2, y2] out of a model reply, or None."""
    m = BBOX_RE.search(text)
    return tuple(float(g) for g in m.groups()) if m else None


def best_text_match(results, wanted: str, min_score: float = 0.8):
    """results: easyocr output [(points, text, conf)]. Returns a box or None."""
    wanted = wanted.lower().strip()
    best, best_score = None, 0.0
    for points, text, conf in results:
        if conf < 0.3:
            continue
        t = text.lower().strip()
        if t == wanted:
            score = 1.0
        elif len(wanted) >= 2 and wanted in t:
            score = 0.95
        else:
            score = difflib.SequenceMatcher(None, wanted, t).ratio()
        if score > best_score:
            best, best_score = points, score
    if best is None or best_score < min_score:
        return None
    xs = [p[0] for p in best]
    ys = [p[1] for p in best]
    return (int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys)))


# ---------------------------------------------------------------- the finder

class Finder:
    def __init__(self, cfg: dict, targets, log=print):
        self.cfg = cfg
        self.targets = targets
        self.log = log
        self._ocr = None
        self._last_vision: dict = {}
        self._warned: set = set()

    def find(self, name: str, img=None):
        """Return a Match for the target, or None if it isn't on screen right now."""
        name = name.strip()
        img = img if img is not None else screen.grab()
        box, source = self._locate(name, img)
        if box is None:
            return None
        scale = screen.scale_for(img)
        x0, y0, x1, y1 = box
        return Match(int((x0 + x1) / 2 / scale), int((y0 + y1) / 2 / scale), source, box)

    # -- dispatch
    def _locate(self, name: str, img):
        key = normalize(name)
        if self.targets.get(key):
            conf = float(self.cfg["image_confidence"])
            return find_template(img, self.targets.load_image(key), conf), "image"
        if name.lower().startswith("text:"):
            return self._by_text(name[5:].strip(), img), "text"
        color = color_in(key)
        if color:
            scale = screen.scale_for(img)
            area = float(self.cfg["color_min_area"]) * scale * scale
            return find_color(img, color, area), f"color:{color}"
        if self.cfg.get("vision_enabled"):
            return self._by_vision(name, key, img), "vision"
        if key not in self._warned:
            self._warned.add(key)
            self.log(f"I don't know what '{name}' looks like. Teach it with the Teach "
                     "button, or turn on the vision fallback in Settings.")
        return None, "unknown"

    # -- OCR
    def _reader(self):
        if self._ocr is None:
            try:
                import easyocr
            except ImportError:
                raise FinderError("Finding text on screen needs OCR. Install it with:  "
                                  "pip install -r requirements-optional.txt")
            self.log("Loading OCR (slow the first time)...")
            self._ocr = easyocr.Reader(["en"], gpu=bool(self.cfg.get("ocr_gpu")))
        return self._ocr

    def _by_text(self, wanted: str, img):
        results = self._reader().readtext(np.array(img.convert("RGB")))
        return best_text_match(results, wanted)

    # -- vision
    def _by_vision(self, name: str, key: str, img):
        if time.time() - self._last_vision.get(key, 0.0) < float(self.cfg["vision_min_interval"]):
            return None
        try:
            box = self._ask_vision(name, img)
        finally:
            self._last_vision[key] = time.time()
        if box is None:
            return None
        if self.cfg.get("vision_auto_save"):
            self.targets.add_image(key, img.convert("RGB").crop(box), learned=True)
            self.log(f"Vision found '{name}'. Remembered it, so next time it's instant.")
        return box

    def _ask_vision(self, name: str, img):
        w, h = img.size
        ratio = min(1.0, float(self.cfg["vision_max_side"]) / max(w, h))
        small = img.convert("RGB")
        if ratio < 1.0:
            small = small.resize((max(1, int(w * ratio)), max(1, int(h * ratio))))
        buf = io.BytesIO()
        small.save(buf, format="PNG")
        prompt = (f"Locate the {name} in the image. Reply with JSON only, in this form: "
                  '[{"bbox_2d": [x1, y1, x2, y2], "label": "..."}]. '
                  "If it is not visible, reply with [].")
        reply = ollama.chat(
            self.cfg, self.cfg["vision_model"],
            [{"role": "user", "content": prompt,
              "images": [base64.b64encode(buf.getvalue()).decode()]}],
            timeout=300)
        bbox = parse_bbox(reply)
        if bbox is None:
            return None
        if self.cfg.get("vision_coord_space") == "relative_1000":
            fx, fy = w / 1000.0, h / 1000.0
        else:
            fx = fy = 1.0 / ratio
        x0, y0, x1, y1 = bbox[0] * fx, bbox[1] * fy, bbox[2] * fx, bbox[3] * fy
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(w, x1), min(h, y1)
        # Reject boxes that are tiny or cover most of the screen; they're usually wrong.
        if (x1 - x0) < 6 or (y1 - y0) < 6 or (x1 - x0) * (y1 - y0) > 0.5 * w * h:
            return None
        return (int(x0), int(y0), int(x1), int(y1))
