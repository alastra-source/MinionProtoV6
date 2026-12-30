# -*- coding: utf-8 -*-
import os
import logging
from pathlib import Path

APP_NAME = "MinionProto"
APP_DIR = Path(os.environ.get("APPDATA") or (Path.home() / ".config")) / APP_NAME
CACHE_DIR = APP_DIR / "cache"
LOG_DIR = APP_DIR / "logs"
LOG_FILE = LOG_DIR / "minion.log"
SETTINGS_FILE = APP_DIR / "settings.json"
FAVORITES_FILE = APP_DIR / "favorites.json"
META_FILE = APP_DIR / "installed_meta.json"


def ensure_dirs():
    for d in (APP_DIR, CACHE_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)


def setup_logging():
    ensure_dirs()
    logger = logging.getLogger("minion")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(fh)
    return logger
