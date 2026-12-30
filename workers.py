# -*- coding: utf-8 -*-
import shutil
import tempfile
import threading
import traceback
import uuid
from pathlib import Path
from PySide6.QtCore import QThread, Signal
import repository
import installer
import addon_scanner
import dependency_resolver
import eso_integration
from models import CatalogItem


class CatalogWorker(QThread):
    done = Signal(list, dict)
    fail = Signal(str)

    def __init__(self, repo: repository.EsoRepository, force=False):
        super().__init__()
        self.repo = repo
        self.force = force

    def run(self):
        try:
            cats = self.repo.get_categories(force=self.force)
            items = self.repo.get_catalog(force=self.force, categories=cats)
            self.done.emit(items, cats)
        except Exception as e:
            self.fail.emit(str(e))


class DetailsWorker(QThread):
    done = Signal(int, dict)

    def __init__(self, repo: repository.EsoRepository, addon_id: int):
        super().__init__()
        self.repo = repo
        self.addon_id = int(addon_id)

    def run(self):
        try:
            data = self.repo.get_details(self.addon_id, force=False)
        except Exception:
            data = {}
        self.done.emit(self.addon_id, data or {})


class TaskWorker(QThread):
    log_message = Signal(str)
    progress_changed = Signal(int, str)
    job_finished = Signal(str, bool, str)
    batch_finished = Signal()
    addons_changed = Signal()
    installed_meta = Signal(str, int, str)
    details_ready = Signal(int, dict)

    def __init__(self, repo, addons_root, jobs, catalog_items, auto_install_deps=True, backup_before_update=True, max_backups=5):
        super().__init__()
        self.repo = repo
        self.addons_root = Path(addons_root)
        self.jobs = list(jobs)
        self.catalog_items = list(catalog_items or [])
        self.auto_install_deps = bool(auto_install_deps)
        self.backup_before_update = bool(backup_before_update)
        self.max_backups = int(max_backups or 5)
        self.cancel_event = threading.Event()

    def _progress_for_job(self, idx, total, local_pct, text):
        total = max(1, total)
        local_pct = max(0.0, min(100.0, float(local_pct)))
        overall = int(((idx + local_pct / 100.0) / total) * 100)
        self.progress_changed.emit(overall, text)

    def run(self):
        total = max(1, len(self.jobs))
        for idx, job in enumerate(self.jobs):
            if self.cancel_event.is_set():
                self.job_finished.emit("Отмена", False, "Отменено пользователем")
                break
            title = job.get("title") or job.get("type") or "Задача"
            self._progress_for_job(idx, total, 0, f"Задача: {title}")
            try:
                ok, msg = self._execute_job(job, idx, total)
            except Exception as e:
                ok = False
                msg = f"Ошибка: {e}"
                self.log_message.emit(traceback.format_exc())
            self.job_finished.emit(title, ok, msg)
        self.batch_finished.emit()

    def _execute_job(self, job, idx, total):
        jtype = job.get("type")
        if jtype == "install":
            return self._install_addon(job.get("addon_id"), job.get("title", ""), idx, total, set(), 0.0, 100.0)
        if jtype == "install_file":
            return self._install_zip(Path(job.get("zip_path")), idx, total, set(), 0.0, 100.0)
        if jtype == "delete":
            return self._delete_job(Path(job.get("manifest_path")), bool(job.get("delete_libs")), idx, total)
        if jtype == "delete_libs":
            return self._delete_libs_job(Path(job.get("manifest_path")), idx, total)
        if jtype == "delete_orphans":
            return self._delete_orphans_job(idx, total)
        if jtype == "fetch_details":
            aid = int(job.get("addon_id"))
            data = self.repo.get_details(aid, force=False)
            self.details_ready.emit(aid, data)
            return True, "Детали загружены"
        if jtype == "backup_savedvars":
            ok, msg = eso_integration.backup_savedvars(self.addons_root)
            return ok, msg
        return False, f"Неизвестная задача: {jtype}"

    def _pick_uri(self, details):
        return repository.pick_download_uri(details)

    def _install_addon(self, addon_id, title, idx, total, visited, base_pct=0.0, span_pct=100.0):
        addon_id = int(addon_id)
        if addon_id in visited:
            return True, "уже обработан"
        visited.add(addon_id)

        def pct(x):
            return base_pct + span_pct * x / 100.0

        self.log_message.emit(f"Получение данных: {title or addon_id}")
        details = self.repo.get_details(addon_id, force=False)
        self.details_ready.emit(addon_id, details)
        uri = self._pick_uri(details)
        if not uri:
            return False, "Не удалось получить ссылку на скачивание (downloadUri пуст)."

        tmpdir = Path(tempfile.mkdtemp(prefix="minion_dl_"))
        zip_path = tmpdir / "addon.zip"
        try:
            def dl_cb(p, text):
                self._progress_for_job(idx, total, pct(5 + p * 0.35), f"Скачивание: {title or addon_id} ({text})")

            ok, err = self.repo.download_file(uri, zip_path, dl_cb, self.cancel_event)
            if not ok:
                return False, f"Скачивание не удалось: {err}"
            self._progress_for_job(idx, total, pct(45), f"Распаковка: {title or addon_id}")
            extracted = installer.extract_zip_to_staging(zip_path, self.addons_root, job_id=f"{addon_id}_{uuid.uuid4().hex[:6]}")
            if extracted.error:
                return False, extracted.error
            manifest = extracted.manifest

            ok_deps, dep_msg = self._resolve_and_install_deps(manifest, visited, idx, total, pct(45), span_pct * 0.35)
            if not ok_deps:
                shutil.rmtree(extracted.job_dir, ignore_errors=True)
                return False, dep_msg

            self._progress_for_job(idx, total, pct(85), f"Установка: {manifest.title or extracted.folder_name}")
            dest, backup = installer.finalize_install(
                extracted, self.addons_root,
                backup=self.backup_before_update,
                max_backups=self.max_backups,
            )
            self.installed_meta.emit(str(dest), addon_id, manifest.version)
            self.addons_changed.emit()
            msg = f"Установлен: {manifest.title or extracted.folder_name} v{manifest.version}"
            if backup:
                msg += f" (бэкап: {backup.name})"
            return True, msg
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    def _resolve_and_install_deps(self, manifest, visited, idx, total, base_pct, span_pct):
        deps = list(manifest.depends_on)
        if not deps:
            return True, ""
        n = len(deps)
        for i, dep in enumerate(deps):
            if self.cancel_event.is_set():
                return False, "Отменено"
            scanned = addon_scanner.scan_addons(self.addons_root)
            idx_map = addon_scanner.build_scanned_index(scanned)
            dm = addon_scanner.find_scanned_by_name(dep.name, scanned, idx_map)
            satisfied, needs_update, note = dependency_resolver.check_dep_satisfied(dep, dm)
            if satisfied:
                continue
            if not self.auto_install_deps:
                self.log_message.emit(f"Предупреждение: отсутствует/устарела зависимость {dep.name} ({note})")
                continue
            cat_item = dependency_resolver.find_catalog_by_name(dep.name, self.catalog_items)
            if not cat_item:
                self.log_message.emit(f"Зависимость не найдена в каталоге: {dep.name}")
                continue
            if cat_item.id in visited:
                continue
            self.log_message.emit(f"Установка зависимости: {cat_item.title} (для {manifest.title})")
            sub_base = base_pct + (span_pct * i / n)
            sub_span = span_pct / n
            ok, msg = self._install_addon(cat_item.id, cat_item.title, idx, total, visited, sub_base, sub_span)
            if not ok:
                return False, f"Ошибка зависимости {dep.name}: {msg}"
        return True, ""

    def _install_zip(self, zip_path: Path, idx, total, visited, base_pct=0.0, span_pct=100.0):
        def pct(x):
            return base_pct + span_pct * x / 100.0

        self._progress_for_job(idx, total, pct(10), f"Распаковка: {zip_path.name}")
        extracted = installer.extract_zip_to_staging(zip_path, self.addons_root, job_id=f"file_{uuid.uuid4().hex[:6]}")
        if extracted.error:
            return False, extracted.error
        manifest = extracted.manifest
        ok_deps, dep_msg = self._resolve_and_install_deps(manifest, visited, idx, total, pct(45), span_pct * 0.35)
        if not ok_deps:
            shutil.rmtree(extracted.job_dir, ignore_errors=True)
            return False, dep_msg
        self._progress_for_job(idx, total, pct(85), f"Установка: {manifest.title or extracted.folder_name}")
        dest, backup = installer.finalize_install(extracted, self.addons_root, backup=self.backup_before_update, max_backups=self.max_backups)
        self.installed_meta.emit(str(dest), 0, manifest.version)
        self.addons_changed.emit()
        return True, f"Установлен из файла: {manifest.title or extracted.folder_name} v{manifest.version}"

    def _find_target(self, manifest_path: Path):
        scanned = addon_scanner.scan_addons(self.addons_root)
        target = None
        for s in scanned:
            if s.manifest.path.resolve() == manifest_path.resolve():
                target = s
                break
        return scanned, target

    def _delete_job(self, manifest_path: Path, delete_libs: bool, idx, total):
        scanned, target = self._find_target(manifest_path)
        if not target:
            return False, "Аддон не найден"
        if not target.standalone:
            return False, "Встроенная библиотека удаляется вместе с родительским аддоном."
        removed = []
        if delete_libs:
            libs = dependency_resolver.libs_to_delete_with_target(target, scanned)
            for lib in libs:
                try:
                    installer.backup_existing(lib.manifest.path.parent, self.addons_root, self.max_backups)
                    removed.append(lib.manifest.addon_name or lib.manifest.title)
                except Exception as e:
                    self.log_message.emit(f"Ошибка удаления Lib {lib.manifest.addon_name}: {e}")
        try:
            installer.backup_existing(target.manifest.path.parent, self.addons_root, self.max_backups)
            removed.insert(0, target.manifest.addon_name or target.manifest.title)
        except Exception as e:
            return False, f"Ошибка удаления: {e}"
        self.addons_changed.emit()
        return True, "Удалено: " + ", ".join(removed)

    def _delete_libs_job(self, manifest_path: Path, idx, total):
        scanned, target = self._find_target(manifest_path)
        if not target:
            return False, "Аддон не найден"
        libs = dependency_resolver.libs_to_delete_with_target(target, scanned)
        if not libs:
            return True, "Нет неиспользуемых Libs для удаления"
        removed = []
        for lib in libs:
            try:
                installer.backup_existing(lib.manifest.path.parent, self.addons_root, self.max_backups)
                removed.append(lib.manifest.addon_name or lib.manifest.title)
            except Exception as e:
                self.log_message.emit(f"Ошибка удаления Lib: {e}")
        self.addons_changed.emit()
        return True, "Удалены Libs: " + ", ".join(removed)

    def _delete_orphans_job(self, idx, total):
        scanned = addon_scanner.scan_addons(self.addons_root)
        orphans = dependency_resolver.orphan_libraries(scanned)
        if not orphans:
            return True, "Неиспользуемых библиотек нет"
        removed = []
        for s in orphans:
            try:
                installer.backup_existing(s.manifest.path.parent, self.addons_root, self.max_backups)
                removed.append(s.manifest.addon_name or s.manifest.title)
            except Exception as e:
                self.log_message.emit(f"Ошибка: {e}")
        self.addons_changed.emit()
        return True, "Удалено неиспользуемых Libs: " + ", ".join(removed)
