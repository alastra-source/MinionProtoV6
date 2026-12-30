# -*- coding: utf-8 -*-
import json
import os
import re
import time
from pathlib import Path
from typing import List, Dict
import requests
from models import CatalogItem

FILELIST = "https://api.mmoui.com/v4/game/ESO/filelist.json"
CATLIST = "https://api.mmoui.com/v4/game/ESO/categorylist.json"
DETAILS = "https://api.mmoui.com/v4/game/ESO/filedetails/{id}.json"
HEADERS = {"User-Agent": "MinionProtoV6/0.6"}


def _parse_api_version(row: dict) -> List[int]:
    val = row.get("apiVersion") or row.get("APIVersion") or row.get("api_version") or ""
    if isinstance(val, list):
        out = []
        for x in val:
            try:
                out.append(int(x))
            except (ValueError, TypeError):
                pass
        return out
    return [int(x) for x in str(val).split() if str(x).isdigit()]


def extract_deps_hint(details: dict) -> List[str]:
    out = []
    for key in ("dependencies", "dependsOn", "requiredAddons", "requires"):
        val = details.get(key)
        if not val:
            continue
        if isinstance(val, str):
            out.extend([x.strip() for x in re.split(r"[,\s]+", val) if x.strip()])
        elif isinstance(val, list):
            for x in val:
                if isinstance(x, str):
                    out.append(x.strip())
                elif isinstance(x, dict):
                    for k in ("name", "title", "addon", "id"):
                        if x.get(k):
                            out.append(str(x[k]))
                            break
    seen = set()
    res = []
    for x in out:
        if x.lower() not in seen:
            seen.add(x.lower())
            res.append(x)
    return res


def pick_download_uri(details: dict) -> str:
    for k in ("downloadUri", "download_uri", "downloadURL", "url"):
        v = details.get(k)
        if v:
            return str(v)
    return ""


class EsoRepository:
    def __init__(self, cache_dir: Path):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, name):
        return self.cache_dir / name

    def _is_fresh(self, path: Path, ttl_hours: float) -> bool:
        if not path.exists():
            return False
        age = time.time() - path.stat().st_mtime
        return age < ttl_hours * 3600

    def _read_json(self, path: Path):
        return json.loads(path.read_text(encoding="utf-8"))

    def _write_json(self, path: Path, data):
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)

    def _fetch_json(self, url: str):
        r = requests.get(url, headers=HEADERS, timeout=60)
        r.raise_for_status()
        return r.json()

    def _parse_categories(self, data) -> Dict[int, str]:
        out = {}
        items = data if isinstance(data, list) else (data.get("categories", []) if isinstance(data, dict) else [])
        for c in items:
            if not isinstance(c, dict):
                continue
            cid = c.get("id") or c.get("categoryId") or c.get("category_id")
            name = c.get("name") or c.get("category") or c.get("title")
            if cid is not None and name:
                try:
                    out[int(cid)] = str(name)
                except (ValueError, TypeError):
                    pass
        return out

    def get_categories(self, force=False) -> Dict[int, str]:
        path = self._cache_path("categories.json")
        if not force and self._is_fresh(path, 24):
            try:
                return self._parse_categories(self._read_json(path))
            except Exception:
                pass
        try:
            data = self._fetch_json(CATLIST)
            self._write_json(path, data)
            return self._parse_categories(data)
        except Exception:
            if path.exists():
                try:
                    return self._parse_categories(self._read_json(path))
                except Exception:
                    pass
            raise

    def _parse_catalog(self, data, categories: Dict[int, str]) -> List[CatalogItem]:
        items = []
        if not isinstance(data, list):
            return items
        for row in data:
            if not isinstance(row, dict):
                continue
            raw_cid = row.get("categoryId") or row.get("category") or 0
            try:
                cid = int(raw_cid)
            except (ValueError, TypeError):
                cid = 0
            cat = categories.get(cid, str(raw_cid) if raw_cid else "")
            last_update = row.get("lastUpdate") or row.get("last_update") or row.get("date") or 0
            items.append(CatalogItem(
                id=int(row.get("id", 0) or 0),
                title=str(row.get("title", "") or ""),
                version=str(row.get("version", "") or ""),
                author=str(row.get("author", "") or ""),
                category=cat,
                category_id=cid,
                description=str(row.get("description", "") or ""),
                download_uri=str(row.get("downloadUri", row.get("download_uri", "")) or ""),
                is_library=bool(row.get("isLibrary", False)),
                last_update=last_update,
                api_version=_parse_api_version(row),
                thumbnail=str(row.get("thumbnail", "") or ""),
            ))
        return items

    def get_catalog(self, force=False, categories: Dict[int, str] | None = None) -> List[CatalogItem]:
        path = self._cache_path("filelist.json")
        cats = categories if categories is not None else self.get_categories(force=False)
        if not force and self._is_fresh(path, 6):
            try:
                return self._parse_catalog(self._read_json(path), cats)
            except Exception:
                pass
        try:
            data = self._fetch_json(FILELIST)
            self._write_json(path, data)
            return self._parse_catalog(data, cats)
        except Exception:
            if path.exists():
                try:
                    return self._parse_catalog(self._read_json(path), cats)
                except Exception:
                    pass
            raise

    def get_details(self, addon_id: int, force=False) -> dict:
        path = self._cache_path(f"details_{int(addon_id)}.json")
        if not force and self._is_fresh(path, 24):
            try:
                return self._read_json(path)
            except Exception:
                pass
        try:
            data = self._fetch_json(DETAILS.format(id=int(addon_id)))
            if isinstance(data, list) and data:
                data = data[0]
            if isinstance(data, dict):
                self._write_json(path, data)
                return data
        except Exception:
            if path.exists():
                try:
                    return self._read_json(path)
                except Exception:
                    pass
        return {}

    def download_file(self, url: str, dest: Path, progress_cb=None, cancel_event=None):
        try:
            with requests.get(url, headers=HEADERS, stream=True, timeout=120) as r:
                r.raise_for_status()
                total = int(r.headers.get("content-length") or 0)
                done = 0
                with open(dest, "wb") as f:
                    for chunk in r.iter_content(65536):
                        if cancel_event and cancel_event.is_set():
                            return False, "Отменено"
                        if not chunk:
                            continue
                        f.write(chunk)
                        done += len(chunk)
                        if progress_cb:
                            pct = int(done * 100 / total) if total else 0
                            progress_cb(pct, f"{done // 1024} КБ")
            return True, ""
        except Exception as e:
            return False, str(e)
