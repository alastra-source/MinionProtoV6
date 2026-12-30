# -*- coding: utf-8 -*-
import json
from pathlib import Path


class Settings:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.data = {
            "addons_path": "",
            "theme": "dark",
            "current_api": 101050,
            "auto_install_deps": True,
            "backup_before_update": True,
            "max_backups": 5,
            "backup_savedvars_before_mass": False,
            "auto_refresh_catalog": True,
            "auto_detect_api": True,
            "window_geometry": "",
            "active_page": 0,
        }
        self.load()

    def load(self):
        if self.path.exists():
            try:
                self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
            except Exception:
                pass

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value
        self.save()


class Favorites:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.ids = set()
        self.load()

    def load(self):
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self.ids = set(int(x) for x in data.get("ids", []))
            except Exception:
                self.ids = set()

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"ids": sorted(self.ids)}, ensure_ascii=False, indent=2), encoding="utf-8")

    def toggle(self, addon_id: int) -> bool:
        if addon_id in self.ids:
            self.ids.remove(addon_id)
            self.save()
            return False
        self.ids.add(addon_id)
        self.save()
        return True

    def contains(self, addon_id: int) -> bool:
        return addon_id in self.ids


def load_meta(path: Path) -> dict:
    path = Path(path)
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"folders": {}}


def save_meta(path: Path, meta: dict):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
