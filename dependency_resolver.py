# -*- coding: utf-8 -*-
from models import Dependency, normalize_name, manifest_keys
import addon_scanner


def find_catalog_by_name(name: str, catalog):
    key = normalize_name(name)
    if not key:
        return None
    for item in catalog:
        if normalize_name(item.title) == key:
            return item
    best = None
    for item in catalog:
        k = normalize_name(item.title)
        if not k:
            continue
        if k.startswith(key) or key.startswith(k):
            if best is None or len(k) < len(normalize_name(best.title)):
                best = item
    return best


def check_dep_satisfied(dep: Dependency, dm):
    if dm is None:
        return False, False, ""
    man = dm.manifest
    if dep.min_version is not None:
        if man.addon_version is not None:
            if man.addon_version >= dep.min_version:
                return True, False, ""
            return False, True, f"установлено AddOnVersion={man.addon_version}, требуется >={dep.min_version}"
        if man.version:
            return True, False, f"нет AddOnVersion (версия {man.version}), требуется >={dep.min_version}"
        return False, True, f"требуется >={dep.min_version}"
    return True, False, ""


def _make_entry(dep: Dependency, required: bool, scanned, catalog, index, source_note=""):
    dm = addon_scanner.find_scanned_by_name(dep.name, scanned, index)
    satisfied, needs_update, note = check_dep_satisfied(dep, dm)
    cat_item = find_catalog_by_name(dep.name, catalog)
    return {
        "name": dep.name,
        "min_version": dep.min_version,
        "required": required,
        "installed": dm is not None,
        "embedded": bool(dm and not dm.standalone),
        "satisfied": satisfied,
        "needs_update": needs_update,
        "note": note or source_note,
        "catalog_item": cat_item,
        "scanned": dm,
    }


def build_dep_entries(manifest, scanned, catalog, index=None):
    if index is None:
        index = addon_scanner.build_scanned_index(scanned)
    entries = []
    for dep in manifest.depends_on:
        entries.append(_make_entry(dep, True, scanned, catalog, index))
    for dep in manifest.optional_depends_on:
        entries.append(_make_entry(dep, False, scanned, catalog, index))
    return entries


def build_entries_from_hint(names, scanned, catalog, index=None):
    if index is None:
        index = addon_scanner.build_scanned_index(scanned)
    entries = []
    for name in names:
        dep = Dependency(name=name)
        entries.append(_make_entry(dep, True, scanned, catalog, index, source_note="по данным ESOUI"))
    return entries


def dependents_of(target_scanned, scanned):
    tkeys = manifest_keys(target_scanned.manifest)
    res = []
    for other in scanned:
        if not other.standalone:
            continue
        if other.manifest.path == target_scanned.manifest.path:
            continue
        for dep in other.manifest.depends_on:
            if normalize_name(dep.name) in tkeys:
                res.append((other, True))
                break
        else:
            for dep in other.manifest.optional_depends_on:
                if normalize_name(dep.name) in tkeys:
                    res.append((other, False))
                    break
    return res


def orphan_libraries(scanned):
    out = []
    for s in scanned:
        if not s.standalone:
            continue
        is_lib = s.manifest.is_library or s.manifest.addon_name.lower().startswith("lib")
        if not is_lib:
            continue
        if not dependents_of(s, scanned):
            out.append(s)
    return out


def libs_to_delete_with_target(target, scanned):
    result = []
    remaining = [s for s in scanned if s.manifest.path != target.manifest.path]
    seen = {target.manifest.path}
    for dep in target.manifest.depends_on:
        dm = addon_scanner.find_scanned_by_name(dep.name, scanned)
        if not dm or not dm.standalone:
            continue
        if dm.manifest.path in seen:
            continue
        is_lib = dm.manifest.is_library or dm.manifest.addon_name.lower().startswith("lib")
        if not is_lib:
            continue
        if not dependents_of(dm, remaining):
            result.append(dm)
            seen.add(dm.manifest.path)
    return result
