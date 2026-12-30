# -*- coding: utf-8 -*-
import re
from pathlib import Path
from typing import List
from models import Manifest, Dependency


def _dep(t: str) -> Dependency:
    if ">=" in t:
        n, v = t.split(">=", 1)
        try:
            return Dependency(n.strip(), int(v.strip()))
        except ValueError:
            return Dependency(t.strip())
    return Dependency(t.strip())


def parse_manifest(p: Path) -> Manifest | None:
    if p.suffix.lower() not in (".txt", ".addon"):
        return None
    try:
        raw_bytes = p.read_bytes()
    except OSError:
        return None

    has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
    text = None
    encoding = ""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            encoding = enc
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        return None

    m = Manifest(path=p, encoding=encoding, has_bom=has_bom)
    for idx, line in enumerate(text.splitlines(), 1):
        if len(line.encode("utf-8", errors="ignore")) > 301:
            m.long_lines.append(idx)
        s = line.strip()
        if not s:
            continue
        if s.startswith("#") and not s.startswith("##"):
            continue
        match = re.match(r"^#+\s*([A-Za-z]+)\s*:\s*(.*)$", s)
        if not match:
            continue
        key = match.group(1).lower()
        val = match.group(2).strip()
        if key == "title":
            m.title = val
        elif key == "version":
            m.version = val
        elif key == "addonversion":
            try:
                m.addon_version = int(val)
            except ValueError:
                pass
        elif key == "apiversion":
            m.api_version = [int(x) for x in val.split() if x.isdigit()]
        elif key == "dependson":
            m.depends_on = [_dep(t) for t in val.split()] if val else []
        elif key == "optionaldependson":
            m.optional_depends_on = [_dep(t) for t in val.split()] if val else []
        elif key == "islibrary":
            m.is_library = val.lower() in ("true", "1", "yes")

    if not m.title:
        m.issues.append("Нет директивы Title")
    if not m.api_version:
        m.issues.append("Нет директивы APIVersion")
    if has_bom:
        m.issues.append("UTF-8 BOM (игра может игнорировать манифест)")
    if m.long_lines:
        m.issues.append(f"Строки длиннее 301 байта: {m.long_lines}")
    return m


def find_manifests(root: Path, max_depth: int = 3) -> List[Manifest]:
    root = Path(root)
    if not root.exists():
        return []
    found = []
    seen = set()
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        if p.suffix.lower() not in (".txt", ".addon"):
            continue
        try:
            rel_parts = p.relative_to(root).parts
        except ValueError:
            continue
        if any(part.lower().startswith(".minion") for part in rel_parts):
            continue
        if "__MACOSX" in rel_parts:
            continue
        if len(rel_parts) - 1 > max_depth:
            continue
        if p in seen:
            continue
        seen.add(p)
        m = parse_manifest(p)
        if m and (m.title or m.version or m.path.parent.name):
            found.append(m)
    return found


def fix_manifest_file(path: Path):
    try:
        raw = path.read_bytes()
    except OSError as e:
        return False, str(e)

    changed = []
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
        changed.append("удалён BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        try:
            text = raw.decode("cp1252")
        except Exception:
            return False, "не удалось декодировать"

    lines = text.splitlines()
    new_lines = []
    truncated = 0
    for line in lines:
        b = line.encode("utf-8")
        if len(b) > 301:
            cut = b[:300]
            while cut:
                try:
                    line = cut.decode("utf-8")
                    break
                except UnicodeDecodeError:
                    cut = cut[:-1]
            else:
                line = ""
            truncated += 1
        new_lines.append(line)
    if truncated:
        changed.append(f"обрезано строк: {truncated}")
    if changed:
        path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return bool(changed), ", ".join(changed) if changed else "изменений нет"
