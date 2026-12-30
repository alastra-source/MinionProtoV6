# -*- coding: utf-8 -*-
import hashlib
from pathlib import Path
from typing import List, Dict
from models import Manifest, ScannedAddon, StatusInfo, normalize_name, manifest_keys
import manifest_parser
import version_utils


def folder_fingerprint(folder: Path) -> str:
    h = hashlib.sha1()
    folder = Path(folder)
    if not folder.exists():
        return ""
    files = [p for p in folder.rglob("*") if p.is_file()]
    files.sort(key=lambda p: str(p.relative_to(folder)).lower())
    for p in files:
        try:
            st = p.stat()
            rel = str(p.relative_to(folder))
            h.update(rel.encode("utf-8", errors="ignore"))
            h.update(str(st.st_size).encode())
            h.update(str(st.st_mtime_ns).encode())
        except OSError:
            pass
    return h.hexdigest()


def scan_addons(addons_root: Path) -> List[ScannedAddon]:
    root = Path(addons_root)
    manifests = manifest_parser.find_manifests(root, max_depth=3)
    if not manifests:
        return []
    by_folder = {m.path.parent: m for m in manifests}
    scanned = []
    manifests.sort(key=lambda m: len(m.path.relative_to(root).parts))
    for m in manifests:
        rel_parts = m.path.relative_to(root).parts
        depth = len(rel_parts) - 1
        parent_manifest = None
        cur = m.path.parent.parent
        while cur != root and root in cur.parents:
            if cur in by_folder:
                parent_manifest = by_folder[cur]
                break
            cur = cur.parent
        if parent_manifest is not None:
            embedded_in = parent_manifest.title or parent_manifest.path.parent.name
            standalone = False
        else:
            embedded_in = ""
            standalone = True
        fp = folder_fingerprint(m.path.parent) if standalone else ""
        scanned.append(ScannedAddon(m, standalone=standalone, embedded_in=embedded_in, depth=depth, fingerprint=fp))
    return scanned


def build_scanned_index(scanned: List[ScannedAddon]) -> Dict[str, ScannedAddon]:
    idx = {}
    for s in scanned:
        for k in manifest_keys(s.manifest):
            if k not in idx or s.standalone:
                idx[k] = s
    return idx


def find_scanned_by_name(name: str, scanned: List[ScannedAddon], index: Dict[str, ScannedAddon] | None = None) -> ScannedAddon | None:
    key = normalize_name(name)
    if not key:
        return None
    if index is not None:
        return index.get(key)
    for s in scanned:
        if key in manifest_keys(s.manifest):
            return s
    return None


def match_catalog(catalog, scanned: List[ScannedAddon], current_api: int, meta: dict) -> Dict[int, StatusInfo]:
    standalone_index = {}
    embedded_index = {}
    for s in scanned:
        for k in manifest_keys(s.manifest):
            if s.standalone:
                standalone_index.setdefault(k, s)
            else:
                embedded_index.setdefault(k, s)

    folders_meta = (meta or {}).get("folders", {})
    result = {}
    for item in catalog:
        key = normalize_name(item.title)
        s = standalone_index.get(key)
        embedded = False
        if s is None:
            s = embedded_index.get(key)
            embedded = s is not None

        status = "not_installed"
        local_mod = False
        if s is not None:
            if embedded:
                status = "installed_embedded"
            else:
                if item.version and s.manifest.version:
                    if version_utils.cmp_versions(s.manifest.version, item.version) < 0:
                        status = "update_available"
                if status != "update_available":
                    if current_api and s.manifest.api_version and current_api not in s.manifest.api_version:
                        status = "outdated"
                    else:
                        status = "installed"
                mf = folders_meta.get(s.manifest.addon_name)
                if mf and mf.get("fingerprint") and s.fingerprint and mf["fingerprint"] != s.fingerprint:
                    local_mod = True
        result[item.id] = StatusInfo(item, s, status, local_mod)
    return result
