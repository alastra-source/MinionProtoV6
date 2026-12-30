# -*- coding: utf-8 -*-
import shutil
import zipfile
from datetime import datetime
from pathlib import Path
from models import Manifest
import manifest_parser

MAX_BACKUPS = 5


def staging_root(addons_root: Path) -> Path:
    return Path(addons_root).resolve().parent / ".MinionStaging"


def backup_root(addons_root: Path) -> Path:
    return Path(addons_root).resolve().parent / ".MinionBackups"


def _safe_name(name: str) -> str:
    s = "".join(ch for ch in (name or "") if ch not in r'\/:*?"<>|').strip()
    if not s:
        s = "UnknownAddon"
    return s[:80]


def _safe_extract(z: zipfile.ZipFile, dest_dir: Path) -> None:
    """FIXED: proper path-traversal protection via Path.relative_to."""
    dest_resolved = dest_dir.resolve()
    for member in z.infolist():
        if member.is_dir():
            continue
        try:
            target = (dest_resolved / member.filename).resolve()
            target.relative_to(dest_resolved)
        except (ValueError, OSError):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with z.open(member) as src, open(target, "wb") as dst:
            shutil.copyfileobj(src, dst)


class ExtractedAddon:
    def __init__(self, src_folder=None, manifest=None, folder_name="", job_dir=None, error=""):
        self.src_folder = src_folder
        self.manifest = manifest
        self.folder_name = folder_name
        self.job_dir = job_dir
        self.error = error


def extract_zip_to_staging(zip_path: Path, addons_root: Path, job_id: str) -> ExtractedAddon:
    root = staging_root(addons_root)
    root.mkdir(parents=True, exist_ok=True)
    job_dir = root / f"job_{job_id}"
    if job_dir.exists():
        shutil.rmtree(job_dir, ignore_errors=True)
    job_dir.mkdir(parents=True, exist_ok=True)

    try:
        with zipfile.ZipFile(zip_path) as z:
            _safe_extract(z, job_dir)
    except zipfile.BadZipFile:
        return ExtractedAddon(job_dir=job_dir, error="bad zip")
    except Exception as e:
        return ExtractedAddon(job_dir=job_dir, error=f"ошибка распаковки: {e}")

    candidates = []
    for p in job_dir.rglob("*"):
        if not p.is_file():
            continue
        if "__MACOSX" in p.parts:
            continue
        if p.suffix.lower() in (".txt", ".addon"):
            candidates.append(p)

    if not candidates:
        return ExtractedAddon(job_dir=job_dir, error="в архиве нет .txt/.addon")

    manifest = None
    for p in candidates:
        m = manifest_parser.parse_manifest(p)
        if m and (m.title or m.path.parent.name):
            manifest = m
            break

    if manifest is None:
        return ExtractedAddon(job_dir=job_dir, error="manifest not found")

    manifest_dir = manifest.path.parent
    if manifest_dir == job_dir:
        src_folder = job_dir
        folder_name = _safe_name(manifest.title or zip_path.stem)
        if folder_name.lower() in ("manifest", "addon", "index"):
            folder_name = _safe_name(zip_path.stem)
    else:
        src_folder = manifest_dir
        folder_name = _safe_name(manifest_dir.name)

    return ExtractedAddon(src_folder=src_folder, manifest=manifest, folder_name=folder_name, job_dir=job_dir)


def _prune_backups(folder_name: str, broot: Path, keep: int = MAX_BACKUPS):
    dirs = [p for p in broot.iterdir() if p.is_dir() and p.name.startswith(folder_name + "__")]
    dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for p in dirs[keep:]:
        shutil.rmtree(p, ignore_errors=True)


def backup_existing(folder: Path, addons_root: Path, max_backups: int = MAX_BACKUPS) -> Path | None:
    folder = Path(folder)
    if not folder.exists():
        return None
    broot = backup_root(addons_root)
    broot.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    bpath = broot / f"{folder.name}__{ts}"
    if bpath.exists():
        bpath = broot / f"{folder.name}__{ts}_1"
    shutil.move(str(folder), str(bpath))
    _prune_backups(folder.name, broot, max_backups)
    return bpath


def finalize_install(extracted: ExtractedAddon, addons_root: Path, backup=True, max_backups=MAX_BACKUPS):
    addons_root = Path(addons_root)
    addons_root.mkdir(parents=True, exist_ok=True)
    dest = addons_root / extracted.folder_name
    backup_path = None
    if dest.exists():
        if backup:
            backup_path = backup_existing(dest, addons_root, max_backups)
        else:
            shutil.rmtree(dest, ignore_errors=True)
    shutil.move(str(extracted.src_folder), str(dest))
    if extracted.job_dir and extracted.job_dir.exists():
        shutil.rmtree(extracted.job_dir, ignore_errors=True)
    return dest, backup_path


def list_backups(addons_root: Path):
    broot = backup_root(addons_root)
    out = {}
    if not broot.exists():
        return out
    for p in broot.iterdir():
        if not p.is_dir() or "__" not in p.name:
            continue
        name = p.name.split("__", 1)[0]
        out.setdefault(name, []).append(p)
    for k in out:
        out[k].sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return out


def restore_latest_backup(folder_name: str, addons_root: Path):
    backups = list_backups(addons_root).get(folder_name, [])
    if not backups:
        return False, "Бэкапов для этого аддона нет."
    dest = Path(addons_root) / folder_name
    if dest.exists():
        backup_existing(dest, addons_root)
    shutil.move(str(backups[0]), str(dest))
    return True, f"Восстановлено из {backups[0].name}"


def cleanup_staging(addons_root: Path):
    root = staging_root(addons_root)
    if root.exists():
        shutil.rmtree(root, ignore_errors=True)


def purge_backups(addons_root: Path):
    broot = backup_root(addons_root)
    if broot.exists():
        shutil.rmtree(broot, ignore_errors=True)
