from __future__ import annotations

import json
import re
from pathlib import Path

from .config import DATA_DIR, MACROS_DIR, TARGETS_DIR, ensure_dirs


def normalize(name: str) -> str:
    """'The  Green Button' -> 'green button' so names match no matter how they're typed."""
    n = " ".join(name.lower().split())
    for article in ("the ", "a ", "an "):
        if n.startswith(article):
            n = n[len(article):]
    return n


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:60] or "item"


class TargetStore:
    """Named screenshots ("targets") the user taught, or that vision found and we remembered."""

    def __init__(self, targets_dir=None, index_file=None):
        ensure_dirs()
        self.dir = Path(targets_dir) if targets_dir else TARGETS_DIR
        self.dir.mkdir(parents=True, exist_ok=True)
        self.index_file = Path(index_file) if index_file else DATA_DIR / "targets.json"
        self.items: dict = {}
        self._cache: dict = {}
        if self.index_file.exists():
            try:
                self.items = json.loads(self.index_file.read_text("utf-8"))
            except json.JSONDecodeError:
                self.items = {}

    def _save(self):
        self.index_file.write_text(json.dumps(self.items, indent=2), "utf-8")

    def get(self, name: str):
        return self.items.get(normalize(name))

    def names(self) -> list:
        return sorted(self.items)

    def add_image(self, name: str, image, learned: bool = False) -> None:
        key = normalize(name)
        filename = f"{slug(key)}.png"
        image.save(self.dir / filename)
        self.items[key] = {"type": "image", "file": filename, "learned": learned}
        self._cache.pop(key, None)
        self._save()

    def remove(self, name: str) -> None:
        key = normalize(name)
        item = self.items.pop(key, None)
        self._cache.pop(key, None)
        if item:
            try:
                (self.dir / item["file"]).unlink()
            except OSError:
                pass
        self._save()

    def load_image(self, name: str):
        """The template as a BGR numpy array (cached)."""
        key = normalize(name)
        if key not in self._cache:
            import cv2
            arr = cv2.imread(str(self.dir / self.items[key]["file"]), cv2.IMREAD_COLOR)
            if arr is None:
                raise FileNotFoundError(f"Image for target '{name}' is missing.")
            self._cache[key] = arr
        return self._cache[key]


class MacroStore:
    """Saved macros: the plain-English prompt plus the steps it turned into."""

    def __init__(self, macros_dir=None):
        ensure_dirs()
        self.dir = Path(macros_dir) if macros_dir else MACROS_DIR
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, name: str) -> Path:
        return self.dir / f"{slug(name)}.json"

    def names(self) -> list:
        out = []
        for p in sorted(self.dir.glob("*.json")):
            try:
                out.append(json.loads(p.read_text("utf-8"))["name"])
            except (json.JSONDecodeError, KeyError, OSError):
                continue
        return out

    def save(self, name: str, prompt: str, steps: list) -> None:
        data = {"name": name.strip(), "prompt": prompt, "steps": steps}
        self._path(name).write_text(json.dumps(data, indent=2), "utf-8")

    def load(self, name: str) -> dict:
        return json.loads(self._path(name).read_text("utf-8"))

    def delete(self, name: str) -> None:
        try:
            self._path(name).unlink()
        except OSError:
            pass
