# -*- coding: utf-8 -*-
import re
import zipfile
from pathlib import Path
import paths

STEAM_COMMON = [
    Path(r"C:\Program Files (x86)\Steam"),
    Path(r"C:\Program Files\Steam"),
]


def detect_profiles():
    out = {}
    docs = Path.home() / "Documents" / "Elder Scrolls Online"
    for name, sub in (("live", "live"), ("live_eu", "live_eu"), ("pts", "pts")):
        p = docs / sub / "AddOns"
        if p.exists():
            out[name] = p

    libs = []
    for sr in STEAM_COMMON:
        if sr.exists():
            libs.append(sr)
            vdf = sr / "steamapps" / "libraryfolders.vdf"
            if vdf.exists():
                try:
                    text = vdf.read_text(encoding="utf-8", errors="ignore")
                    for m in re.finditer(r'"path"\s+"([^"]+)"', text):
                        libs.append(Path(m.group(1).replace("\\\\", "\\")))
                except Exception:
                    pass
    for lib in libs:
        p = lib / "steamapps" / "common" / "Zenimax Online" / "The Elder Scrolls Online" / "game" / "client" / "AddOns"
        if p.exists():
            out[f"Steam ({lib.name})"] = p
    return out


def log_path_for(addons_root: Path) -> Path:
    addons_root = Path(addons_root)
    candidates = [
        addons_root.parent / "Logs" / "Log.txt",
        addons_root.parent.parent / "Logs" / "Log.txt",
    ]
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]


def _read_tail(path: Path, max_bytes=512 * 1024) -> str:
    if not path.exists():
        return ""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            data = f.read()
        return data.decode("utf-8", errors="ignore")
    except OSError:
        return ""


def parse_api_from_log(log_path: Path) -> int | None:
    text = _read_tail(log_path)
    if not text:
        return None
    pats = [
        r"API\s*version[^\d]{0,25}(\d{6})",
        r"ApiVersion[^\d]{0,25}(\d{6})",
        r"APIVersion[^\d]{0,25}(\d{6})",
    ]
    for pat in pats:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return int(m.group(1))
    return None


def parse_log_errors(log_path: Path, limit=60):
    text = _read_tail(log_path, 300 * 1024)
    if not text:
        return []
    keywords = ("error", "failed", "missing", "depend", "outdated", "deprecated", "not loaded", "addon")
    out = []
    seen = set()
    for line in text.splitlines():
        low = line.lower()
        if any(k in low for k in keywords):
            s = line.strip()
            if s and s not in seen:
                seen.add(s)
                out.append(s)
    return out[-limit:]


def backup_savedvars(addons_root: Path):
    sv_dir = Path(addons_root).parent / "SavedVariables"
    if not sv_dir.exists():
        return False, f"Папка SavedVariables не найдена: {sv_dir}"
    bdir = paths.APP_DIR / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    ts = __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M%S")
    zip_path = bdir / f"savedvars_{ts}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sv_dir.rglob("*"):
            if p.is_file():
                z.write(p, p.relative_to(sv_dir))
    return True, str(zip_path)
