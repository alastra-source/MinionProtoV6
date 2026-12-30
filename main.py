# -*- coding: utf-8 -*-
import sys
from pathlib import Path
from datetime import datetime
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QFormLayout, QFrame, QLabel, QPushButton, QLineEdit, QComboBox, QCheckBox,
    QSpinBox, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QListWidget, QTextBrowser, QPlainTextEdit, QProgressBar,
    QGroupBox, QStackedWidget, QButtonGroup, QFileDialog, QMessageBox, QMenu,
    QScrollArea, QSizePolicy,
)
from PySide6.QtCore import Qt, QUrl, QTimer, QByteArray
from PySide6.QtGui import QColor, QDesktopServices

import paths
import version_utils
import manifest_parser
import repository
import addon_scanner
import dependency_resolver
import installer
import eso_integration
import settings_store
from models import CatalogItem
from workers import CatalogWorker, DetailsWorker, TaskWorker
from theme import DARK_QSS, LIGHT_QSS

APP_TITLE = "MinionProto v6 — ESO Addon Manager"


def fmt_update_date(val) -> str:
    if not val:
        return ""
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return ""
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y"):
            try:
                return datetime.strptime(s[:len(fmt) + 2], fmt).strftime("%d.%m.%Y")
            except Exception:
                pass
        return s[:16]
    try:
        ts = float(val)
        if ts > 1e11:
            ts /= 1000.0
        return datetime.fromtimestamp(ts).strftime("%d.%m.%Y")
    except Exception:
        return str(val)


def update_sort_key(val):
    if not val:
        return 0
    if isinstance(val, (int, float)):
        ts = float(val)
        if ts > 1e11:
            ts /= 1000.0
        return ts
    s = str(val)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(s[:len(fmt) + 2], fmt).timestamp()
        except Exception:
            pass
    return 0


def fmt_meta(item: CatalogItem, status_info, scanned):
    lines = []
    if item and item.author:
        lines.append(f"Автор: {item.author}")
    ver = item.version if item else (scanned.manifest.version if scanned else "")
    cat = item.category if item else ""
    line2 = []
    if ver:
        line2.append(f"Версия: {ver}")
    if cat:
        line2.append(f"Категория: {cat}")
    if line2:
        lines.append(" | ".join(line2))
    if item:
        dt = fmt_update_date(item.last_update)
        st = status_info.status if status_info else ""
        st_ru = {
            "installed": "Установлен",
            "update_available": "Доступно обновление",
            "outdated": "Устарел (API)",
            "installed_embedded": "Встроен",
            "not_installed": "Не установлен",
        }.get(st, st)
        line3 = []
        if dt:
            line3.append(f"Обновлён: {dt}")
        if st_ru:
            line3.append(f"Статус: {st_ru}")
        if status_info and status_info.local_modified:
            line3.append("Локальные изменения: да")
        if line3:
            lines.append(" | ".join(line3))
    elif scanned:
        lines.append(f"Папка: {scanned.manifest.path.parent.name}")
        api = " ".join(str(x) for x in scanned.manifest.api_version) or "—"
        lines.append(f"APIVersion: {api}")
    return "\n".join(lines)


class ElidedLabel(QLabel):
    def __init__(self, text=""):
        super().__init__()
        self._full_text = text
        self.setToolTip(text)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(30)
        self._update_elide()

    def setFullText(self, text):
        self._full_text = text or ""
        self.setToolTip(self._full_text)
        self._update_elide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elide()

    def _update_elide(self):
        fm = self.fontMetrics()
        el = fm.elidedText(self._full_text, Qt.ElideMiddle, max(20, self.width()))
        super().setText(el)


class RightPanel(QFrame):
    primary_clicked = __import__("PySide6.QtCore", fromlist=["Signal"]).Signal()
    delete_clicked = __import__("PySide6.QtCore", fromlist=["Signal"]).Signal()
    install_missing_clicked = __import__("PySide6.QtCore", fromlist=["Signal"]).Signal()
    delete_libs_clicked = __import__("PySide6.QtCore", fromlist=["Signal"]).Signal()
    rollback_clicked = __import__("PySide6.QtCore", fromlist=["Signal"]).Signal()
    open_folder_clicked = __import__("PySide6.QtCore", fromlist=["Signal"]).Signal()
    esoui_clicked = __import__("PySide6.QtCore", fromlist=["Signal"]).Signal()
    favorite_clicked = __import__("PySide6.QtCore", fromlist=["Signal"]).Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("rightPanel")
        self.setFixedWidth(360)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        self.title_label = QLabel("Выберите аддон")
        self.title_label.setObjectName("panelTitle")
        self.title_label.setWordWrap(True)
        self.title_label.setFixedHeight(42)
        lay.addWidget(self.title_label)

        self.meta_label = QLabel("")
        self.meta_label.setWordWrap(True)
        self.meta_label.setFixedHeight(66)
        lay.addWidget(self.meta_label)

        self.desc = QTextBrowser()
        self.desc.setOpenExternalLinks(True)
        self.desc.setMinimumHeight(100)
        lay.addWidget(self.desc, 1)

        self.dep_group = QGroupBox("Зависимости (Libs)")
        self.dep_group.setFixedHeight(190)
        dg = QVBoxLayout(self.dep_group)
        dg.setContentsMargins(6, 6, 6, 6)
        dg.setSpacing(4)
        self.dep_list = QListWidget()
        dg.addWidget(self.dep_list, 1)
        dep_btns = QHBoxLayout()
        dep_btns.setSpacing(4)
        self.btn_install_missing = QPushButton("Установить отсутств.")
        self.btn_install_missing.setFixedSize(150, 26)
        self.btn_delete_libs = QPushButton("Удалить Libs")
        self.btn_delete_libs.setFixedSize(110, 26)
        dep_btns.addWidget(self.btn_install_missing)
        dep_btns.addWidget(self.btn_delete_libs)
        dg.addLayout(dep_btns)
        lay.addWidget(self.dep_group)

        grid = QGridLayout()
        grid.setSpacing(6)
        self.btn_primary = QPushButton("Установить")
        self.btn_primary.setFixedSize(160, 30)
        self.btn_delete = QPushButton("Удалить")
        self.btn_delete.setFixedSize(160, 30)
        self.btn_rollback = QPushButton("Откатить")
        self.btn_rollback.setFixedSize(160, 30)
        self.btn_fav = QPushButton("☆ Избранное")
        self.btn_fav.setFixedSize(160, 30)
        self.btn_open_folder = QPushButton("Открыть папку")
        self.btn_open_folder.setFixedSize(160, 30)
        self.btn_esoui = QPushButton("Открыть ESOUI")
        self.btn_esoui.setFixedSize(160, 30)
        grid.addWidget(self.btn_primary, 0, 0)
        grid.addWidget(self.btn_delete, 0, 1)
        grid.addWidget(self.btn_rollback, 1, 0)
        grid.addWidget(self.btn_fav, 1, 1)
        grid.addWidget(self.btn_open_folder, 2, 0)
        grid.addWidget(self.btn_esoui, 2, 1)
        lay.addLayout(grid)

        self.btn_primary.clicked.connect(lambda: self.primary_clicked.emit())
        self.btn_delete.clicked.connect(lambda: self.delete_clicked.emit())
        self.btn_install_missing.clicked.connect(lambda: self.install_missing_clicked.emit())
        self.btn_delete_libs.clicked.connect(lambda: self.delete_libs_clicked.emit())
        self.btn_rollback.clicked.connect(lambda: self.rollback_clicked.emit())
        self.btn_open_folder.clicked.connect(lambda: self.open_folder_clicked.emit())
        self.btn_esoui.clicked.connect(lambda: self.esoui_clicked.emit())
        self.btn_fav.clicked.connect(lambda: self.favorite_clicked.emit())
        self.clear_selection()

    def _set_buttons_enabled(self, primary=False, delete=False, install_missing=False, delete_libs=False,
                             rollback=False, open_folder=False, esoui=False, fav=False):
        self.btn_primary.setEnabled(primary)
        self.btn_delete.setEnabled(delete)
        self.btn_install_missing.setEnabled(install_missing)
        self.btn_delete_libs.setEnabled(delete_libs)
        self.btn_rollback.setEnabled(rollback)
        self.btn_open_folder.setEnabled(open_folder)
        self.btn_esoui.setEnabled(esoui)
        self.btn_fav.setEnabled(fav)

    def clear_selection(self):
        self.title_label.setText("Выберите аддон")
        self.meta_label.setText("")
        self.desc.clear()
        self.dep_list.clear()
        self.btn_primary.setText("Установить")
        self.btn_fav.setText("☆ Избранное")
        self._set_buttons_enabled()

    def show_data(self, title, meta_text, desc_html, dep_entries, status_text,
                  primary_text, primary_enabled, delete_enabled, install_missing_enabled,
                  delete_libs_enabled, rollback_enabled, open_folder_enabled, esoui_enabled,
                  fav_enabled, fav_text):
        self.title_label.setText(title or "—")
        self.meta_label.setText(meta_text or "")
        self.desc.setHtml(desc_html or "")
        self.dep_list.clear()
        if not dep_entries:
            self.dep_list.addItem("Зависимости не указаны")
        else:
            for e in dep_entries:
                if e.get("required"):
                    if e.get("satisfied") and not e.get("needs_update"):
                        pref = "✔"
                    elif e.get("needs_update"):
                        pref = "↻"
                    elif e.get("installed"):
                        pref = "✔"
                    else:
                        pref = "✘"
                else:
                    pref = "○"
                suffix = ""
                if e.get("min_version"):
                    suffix += f" (треб. >={e['min_version']})"
                if e.get("embedded"):
                    suffix += " [встроена]"
                if e.get("note"):
                    suffix += f" — {e['note']}"
                self.dep_list.addItem(f"{pref} {e['name']}{suffix}")
        self.btn_primary.setText(primary_text)
        self.btn_fav.setText(fav_text)
        self._set_buttons_enabled(
            primary=primary_enabled, delete=delete_enabled, install_missing=install_missing_enabled,
            delete_libs=delete_libs_enabled, rollback=rollback_enabled, open_folder=open_folder_enabled,
            esoui=esoui_enabled, fav=fav_enabled,
        )


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1400, 820)
        self.setMinimumSize(1120, 700)

        self.logger = paths.setup_logging()
        self.repo = repository.EsoRepository(paths.CACHE_DIR)
        self.settings = settings_store.Settings(paths.SETTINGS_FILE)
        self.favorites = settings_store.Favorites(paths.FAVORITES_FILE)
        self.meta = settings_store.load_meta(paths.META_FILE)

        self.addons_root: Path | None = None
        self.current_api = int(self.settings.get("current_api", 101050))
        self.catalog_items = []
        self.categories = {}
        self.scanned = []
        self.scanned_index = {}
        self.status_by_id = {}
        self.scanned_to_item = {}
        self.filtered_catalog = []
        self.page = 0
        self.page_size = 150
        self.sort_col = 0
        self.sort_desc = False
        self.details_by_id = {}
        self.details_threads = {}
        self.catalog_worker = None
        self.task_worker = None
        self.batch_results = []
        self.active_catalog_item = None
        self.active_scanned = None
        self.updates_count = 0
        self.right_panels = []
        self.nav_buttons = {}

        self._build_ui()
        self._apply_theme()
        self._populate_profiles()
        self._restore_state()

        if self.settings.get("auto_refresh_catalog", True):
            QTimer.singleShot(200, lambda: self._start_catalog_load(force=False))
        else:
            QTimer.singleShot(200, self._try_load_catalog_from_cache)

        if self.addons_root and self.addons_root.exists():
            installer.cleanup_staging(self.addons_root)
            QTimer.singleShot(300, self._rescan_addons)
        else:
            self._set_status("Выберите папку AddOns (кнопка «Папка...» сверху).")
        QTimer.singleShot(500, lambda: self._run_diagnostics(show_result=False))

    # ------------------------------------------------------------------
    # UI build
    # ------------------------------------------------------------------
    def _build_ui(self):
        central = QWidget()
        main_lay = QVBoxLayout(central)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(0)
        self.setCentralWidget(central)

        main_lay.addWidget(self._build_top_bar())

        body = QWidget()
        body_lay = QHBoxLayout(body)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(0)
        body_lay.addWidget(self._build_sidebar())

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_installed_page())
        self.stack.addWidget(self._build_catalog_page())
        self.stack.addWidget(self._build_updates_page())
        self.stack.addWidget(self._build_favorites_page())
        self.stack.addWidget(self._build_diagnostics_page())
        self.stack.addWidget(self._build_settings_page())
        body_lay.addWidget(self.stack, 1)
        main_lay.addWidget(body, 1)

        main_lay.addWidget(self._build_bottom_bar())

        self._switch_page(int(self.settings.get("active_page", 0) or 0))

    def _build_top_bar(self):
        bar = QFrame()
        bar.setObjectName("topBar")
        bar.setFixedHeight(48)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(8)

        lbl = QLabel("Профиль:")
        lbl.setFixedWidth(60)
        self.profile_combo = QComboBox()
        self.profile_combo.setFixedSize(170, 30)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)

        self.path_label = ElidedLabel("AddOns: не выбран")

        self.btn_choose_path = QPushButton("Папка...")
        self.btn_choose_path.setFixedSize(100, 30)
        self.btn_choose_path.clicked.connect(self._choose_addons_folder)

        self.api_label = QLabel(f"API: {self.current_api}")
        self.api_label.setFixedSize(110, 30)
        self.api_label.setAlignment(Qt.AlignCenter)

        self.updates_badge = QLabel("Обновления: 0")
        self.updates_badge.setObjectName("badge")
        self.updates_badge.setFixedSize(160, 30)
        self.updates_badge.setAlignment(Qt.AlignCenter)

        self.btn_refresh_catalog = QPushButton("Обновить каталог")
        self.btn_refresh_catalog.setFixedSize(150, 30)
        self.btn_refresh_catalog.clicked.connect(lambda: self._start_catalog_load(force=True))

        lay.addWidget(lbl)
        lay.addWidget(self.profile_combo)
        lay.addWidget(self.path_label, 1)
        lay.addWidget(self.btn_choose_path)
        lay.addWidget(self.btn_refresh_catalog)
        lay.addWidget(self.api_label)
        lay.addWidget(self.updates_badge)
        return bar

    def _build_sidebar(self):
        frame = QFrame()
        frame.setObjectName("sidebar")
        frame.setFixedWidth(200)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(8, 10, 8, 10)
        lay.setSpacing(6)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        items = [
            ("Установленные", 0),
            ("Каталог", 1),
            ("Обновления", 2),
            ("Избранное", 3),
            ("Диагностика и лог", 4),
            ("Настройки", 5),
        ]
        for text, idx in items:
            b = QPushButton(text)
            b.setCheckable(True)
            b.setObjectName("navButton")
            b.setFixedSize(184, 38)
            b.clicked.connect(lambda checked=False, i=idx: self._switch_page(i))
            self.nav_group.addButton(b, idx)
            lay.addWidget(b)
            self.nav_buttons[idx] = b

        lay.addStretch(1)
        ver = QLabel("MinionProto v6")
        ver.setObjectName("muted")
        ver.setAlignment(Qt.AlignCenter)
        lay.addWidget(ver)
        return frame

    def _create_right_panel(self):
        rp = RightPanel()
        rp.primary_clicked.connect(self._right_primary)
        rp.delete_clicked.connect(self._right_delete)
        rp.install_missing_clicked.connect(self._right_install_missing)
        rp.delete_libs_clicked.connect(self._right_delete_libs)
        rp.rollback_clicked.connect(self._right_rollback)
        rp.open_folder_clicked.connect(self._right_open_folder)
        rp.esoui_clicked.connect(self._right_esoui)
        rp.favorite_clicked.connect(self._right_favorite)
        self.right_panels.append(rp)
        return rp

    def _make_action_widget(self, buttons, width):
        w = QWidget()
        w.setFixedSize(width, 30)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(4)
        lay.setAlignment(Qt.AlignCenter)
        for b in buttons:
            lay.addWidget(b)
        return w

    def _build_installed_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        tb = QFrame()
        tb.setFixedHeight(42)
        tlay = QHBoxLayout(tb)
        tlay.setContentsMargins(0, 4, 0, 4)
        tlay.setSpacing(6)

        self.btn_install_zip = QPushButton("Установить .zip")
        self.btn_install_zip.setFixedSize(150, 30)
        self.btn_install_zip.clicked.connect(self._choose_zip_install)

        self.btn_update_all = QPushButton("Обновить всё (0)")
        self.btn_update_all.setFixedSize(140, 30)
        self.btn_update_all.clicked.connect(self._update_all_action)

        self.btn_check_deps = QPushButton("Проверить зависимости")
        self.btn_check_deps.setFixedSize(170, 30)
        self.btn_check_deps.clicked.connect(self._check_all_deps_action)

        self.btn_orphans = QPushButton("Удалить неисп. Libs")
        self.btn_orphans.setFixedSize(170, 30)
        self.btn_orphans.clicked.connect(self._delete_orphans_action)

        self.chk_show_embedded = QCheckBox("Показывать встроенные")
        self.chk_show_embedded.setFixedHeight(28)
        self.chk_show_embedded.setFixedWidth(170)
        self.chk_show_embedded.toggled.connect(lambda: self._refresh_installed_table())

        self.btn_rescan = QPushButton("Пересканировать")
        self.btn_rescan.setFixedSize(130, 30)
        self.btn_rescan.clicked.connect(self._rescan_addons)

        tlay.addWidget(self.btn_install_zip)
        tlay.addWidget(self.btn_update_all)
        tlay.addWidget(self.btn_check_deps)
        tlay.addWidget(self.btn_orphans)
        tlay.addStretch(1)
        tlay.addWidget(self.chk_show_embedded)
        tlay.addWidget(self.btn_rescan)
        lay.addWidget(tb)

        content = QHBoxLayout()
        content.setSpacing(8)

        self.inst_table = QTableWidget(0, 6)
        self.inst_table.setHorizontalHeaderLabels(["Название", "Папка", "Версия", "API", "Зависимости", "Действия"])
        hdr = self.inst_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.Fixed)
        hdr.setSectionResizeMode(2, QHeaderView.Fixed)
        hdr.setSectionResizeMode(3, QHeaderView.Fixed)
        hdr.setSectionResizeMode(4, QHeaderView.Fixed)
        hdr.setSectionResizeMode(5, QHeaderView.Fixed)
        self.inst_table.setColumnWidth(1, 140)
        self.inst_table.setColumnWidth(2, 85)
        self.inst_table.setColumnWidth(3, 95)
        self.inst_table.setColumnWidth(4, 140)
        self.inst_table.setColumnWidth(5, 150)
        self.inst_table.verticalHeader().setDefaultSectionSize(34)
        self.inst_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.inst_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.inst_table.itemSelectionChanged.connect(self._on_inst_table_selected)
        self.inst_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.inst_table.customContextMenuRequested.connect(lambda pos: self._show_context_menu(self.inst_table, "installed", pos))
        content.addWidget(self.inst_table, 1)

        rp = self._create_right_panel()
        content.addWidget(rp)
        lay.addLayout(content, 1)
        return w

    def _build_catalog_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        tb = QFrame()
        tb.setFixedHeight(42)
        tlay = QHBoxLayout(tb)
        tlay.setContentsMargins(0, 4, 0, 4)
        tlay.setSpacing(6)

        self.cat_search = QLineEdit()
        self.cat_search.setPlaceholderText("Поиск по названию / автору... (Enter или кнопка «Найти»)")
        self.cat_search.setFixedHeight(30)
        self.cat_search.setMinimumWidth(180)
        self.cat_search.returnPressed.connect(self._apply_catalog_filters)

        self.cat_filter = QComboBox()
        self.cat_filter.setFixedSize(170, 30)
        self.cat_filter.addItem("Все категории", 0)

        self.status_filter = QComboBox()
        self.status_filter.setFixedSize(190, 30)
        self.status_filter.addItem("Все статусы", "all")
        self.status_filter.addItem("Обновления / устаревшие", "updates")
        self.status_filter.addItem("Установленные", "installed")
        self.status_filter.addItem("Не установленные", "not_installed")
        self.status_filter.addItem("Библиотеки", "libraries")

        self.btn_search = QPushButton("Найти")
        self.btn_search.setFixedSize(80, 30)
        self.btn_search.clicked.connect(self._apply_catalog_filters)

        self.btn_reset = QPushButton("Сброс")
        self.btn_reset.setFixedSize(80, 30)
        self.btn_reset.clicked.connect(self._reset_catalog_filters)

        tlay.addWidget(self.cat_search, 1)
        tlay.addWidget(self.cat_filter)
        tlay.addWidget(self.status_filter)
        tlay.addWidget(self.btn_search)
        tlay.addWidget(self.btn_reset)
        lay.addWidget(tb)

        pg = QFrame()
        pg.setFixedHeight(36)
        pgl = QHBoxLayout(pg)
        pgl.setContentsMargins(0, 2, 0, 2)
        pgl.setSpacing(6)
        self.btn_prev_page = QPushButton("◀ Назад")
        self.btn_prev_page.setFixedSize(90, 28)
        self.btn_prev_page.clicked.connect(self._prev_page)
        self.btn_next_page = QPushButton("Вперёд ▶")
        self.btn_next_page.setFixedSize(90, 28)
        self.btn_next_page.clicked.connect(self._next_page)
        self.page_label = QLabel("Стр. 0 / 0")
        self.catalog_count_label = QLabel("Найдено: 0")
        self.catalog_count_label.setObjectName("muted")
        pgl.addWidget(self.btn_prev_page)
        pgl.addWidget(self.btn_next_page)
        pgl.addWidget(self.page_label)
        pgl.addStretch(1)
        pgl.addWidget(self.catalog_count_label)
        lay.addWidget(pg)

        content = QHBoxLayout()
        content.setSpacing(8)

        self.cat_table = QTableWidget(0, 7)
        self.cat_table.setHorizontalHeaderLabels(
            ["Название", "Версия", "Категория", "Обновлён", "Статус", "Libs", "Действие"]
        )
        hdr = self.cat_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.Fixed)
        hdr.setSectionResizeMode(2, QHeaderView.Fixed)
        hdr.setSectionResizeMode(3, QHeaderView.Fixed)
        hdr.setSectionResizeMode(4, QHeaderView.Fixed)
        hdr.setSectionResizeMode(5, QHeaderView.Fixed)
        hdr.setSectionResizeMode(6, QHeaderView.Fixed)
        self.cat_table.setColumnWidth(1, 85)
        self.cat_table.setColumnWidth(2, 130)
        self.cat_table.setColumnWidth(3, 90)
        self.cat_table.setColumnWidth(4, 135)
        self.cat_table.setColumnWidth(5, 70)
        self.cat_table.setColumnWidth(6, 132)
        self.cat_table.verticalHeader().setDefaultSectionSize(34)
        self.cat_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.cat_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.cat_table.itemSelectionChanged.connect(self._on_cat_table_selected)
        self.cat_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.cat_table.customContextMenuRequested.connect(lambda pos: self._show_context_menu(self.cat_table, "catalog", pos))
        hdr.setSortIndicatorShown(True)
        hdr.sectionClicked.connect(self._on_catalog_header_clicked)
        content.addWidget(self.cat_table, 1)

        rp = self._create_right_panel()
        content.addWidget(rp)
        lay.addLayout(content, 1)
        return w

    def _build_updates_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        tb = QFrame()
        tb.setFixedHeight(42)
        tlay = QHBoxLayout(tb)
        tlay.setContentsMargins(0, 4, 0, 4)
        tlay.setSpacing(6)
        self.btn_updates_refresh = QPushButton("Проверить обновления")
        self.btn_updates_refresh.setFixedSize(170, 30)
        self.btn_updates_refresh.clicked.connect(self._rescan_addons)
        self.btn_updates_selected = QPushButton("Обновить выбранные")
        self.btn_updates_selected.setFixedSize(180, 30)
        self.btn_updates_selected.clicked.connect(self._update_selected_action)
        self.btn_updates_all = QPushButton("Обновить всё")
        self.btn_updates_all.setFixedSize(130, 30)
        self.btn_updates_all.clicked.connect(self._update_all_action)
        self.updates_label = QLabel("Доступно обновлений: 0")
        self.updates_label.setObjectName("muted")
        tlay.addWidget(self.btn_updates_refresh)
        tlay.addWidget(self.btn_updates_selected)
        tlay.addWidget(self.btn_updates_all)
        tlay.addStretch(1)
        tlay.addWidget(self.updates_label)
        lay.addWidget(tb)

        content = QHBoxLayout()
        content.setSpacing(8)
        self.updates_table = QTableWidget(0, 5)
        self.updates_table.setHorizontalHeaderLabels(["Название", "Локальная", "Каталог", "Статус", "Действие"])
        hdr = self.updates_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.Fixed)
        hdr.setSectionResizeMode(2, QHeaderView.Fixed)
        hdr.setSectionResizeMode(3, QHeaderView.Fixed)
        hdr.setSectionResizeMode(4, QHeaderView.Fixed)
        self.updates_table.setColumnWidth(1, 90)
        self.updates_table.setColumnWidth(2, 90)
        self.updates_table.setColumnWidth(3, 170)
        self.updates_table.setColumnWidth(4, 130)
        self.updates_table.verticalHeader().setDefaultSectionSize(34)
        self.updates_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.updates_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.updates_table.itemSelectionChanged.connect(self._on_updates_table_selected)
        self.updates_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.updates_table.customContextMenuRequested.connect(lambda pos: self._show_context_menu(self.updates_table, "updates", pos))
        content.addWidget(self.updates_table, 1)
        rp = self._create_right_panel()
        content.addWidget(rp)
        lay.addLayout(content, 1)
        return w

    def _build_favorites_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        tb = QFrame()
        tb.setFixedHeight(42)
        tlay = QHBoxLayout(tb)
        tlay.setContentsMargins(0, 4, 0, 4)
        tlay.setSpacing(6)
        lbl = QLabel("Избранные аддоны")
        self.btn_fav_go_catalog = QPushButton("Открыть каталог")
        self.btn_fav_go_catalog.setFixedSize(150, 30)
        self.btn_fav_go_catalog.clicked.connect(lambda: self._switch_page(1))
        tlay.addWidget(lbl)
        tlay.addStretch(1)
        tlay.addWidget(self.btn_fav_go_catalog)
        lay.addWidget(tb)

        content = QHBoxLayout()
        content.setSpacing(8)
        self.fav_table = QTableWidget(0, 7)
        self.fav_table.setHorizontalHeaderLabels(
            ["Название", "Версия", "Категория", "Обновлён", "Статус", "Libs", "Действие"]
        )
        hdr = self.fav_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.Fixed)
        hdr.setSectionResizeMode(2, QHeaderView.Fixed)
        hdr.setSectionResizeMode(3, QHeaderView.Fixed)
        hdr.setSectionResizeMode(4, QHeaderView.Fixed)
        hdr.setSectionResizeMode(5, QHeaderView.Fixed)
        hdr.setSectionResizeMode(6, QHeaderView.Fixed)
        self.fav_table.setColumnWidth(1, 85)
        self.fav_table.setColumnWidth(2, 130)
        self.fav_table.setColumnWidth(3, 90)
        self.fav_table.setColumnWidth(4, 135)
        self.fav_table.setColumnWidth(5, 70)
        self.fav_table.setColumnWidth(6, 132)
        self.fav_table.verticalHeader().setDefaultSectionSize(34)
        self.fav_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.fav_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.fav_table.itemSelectionChanged.connect(self._on_fav_table_selected)
        self.fav_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.fav_table.customContextMenuRequested.connect(lambda pos: self._show_context_menu(self.fav_table, "favorites", pos))
        content.addWidget(self.fav_table, 1)
        rp = self._create_right_panel()
        content.addWidget(rp)
        lay.addLayout(content, 1)
        return w

    def _build_diagnostics_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        tb = QFrame()
        tb.setFixedHeight(42)
        tlay = QHBoxLayout(tb)
        tlay.setContentsMargins(0, 4, 0, 4)
        tlay.setSpacing(6)
        self.btn_run_diag = QPushButton("Запустить диагностику")
        self.btn_run_diag.setFixedSize(160, 30)
        self.btn_run_diag.clicked.connect(lambda: self._run_diagnostics(show_result=True))
        self.btn_parse_log = QPushButton("API/ошибки из Log.txt")
        self.btn_parse_log.setFixedSize(190, 30)
        self.btn_parse_log.clicked.connect(self._parse_log_action)
        self.btn_fix_manifests = QPushButton("Исправить манифесты")
        self.btn_fix_manifests.setFixedSize(190, 30)
        self.btn_fix_manifests.clicked.connect(self._fix_manifests_action)
        self.btn_backup_sv = QPushButton("Бэкап SavedVariables")
        self.btn_backup_sv.setFixedSize(180, 30)
        self.btn_backup_sv.clicked.connect(self._backup_savedvars_action)
        self.btn_clear_cache = QPushButton("Очистить кэш")
        self.btn_clear_cache.setFixedSize(140, 30)
        self.btn_clear_cache.clicked.connect(self._clear_cache_action)
        tlay.addWidget(self.btn_run_diag)
        tlay.addWidget(self.btn_parse_log)
        tlay.addWidget(self.btn_fix_manifests)
        tlay.addWidget(self.btn_backup_sv)
        tlay.addWidget(self.btn_clear_cache)
        tlay.addStretch(1)
        lay.addWidget(tb)

        content = QHBoxLayout()
        content.setSpacing(8)
        self.diag_report = QTextBrowser()
        content.addWidget(self.diag_report, 1)

        right = QFrame()
        right.setFixedWidth(380)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(4)
        lbl_issues = QLabel("Проблемы / предупреждения")
        lbl_issues.setFixedHeight(22)
        self.diag_issues = QListWidget()
        self.diag_issues.setFixedHeight(190)
        lbl_log = QLabel("minion.log")
        lbl_log.setFixedHeight(22)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(1000)
        rl.addWidget(lbl_issues)
        rl.addWidget(self.diag_issues)
        rl.addWidget(lbl_log)
        rl.addWidget(self.log_view, 1)
        content.addWidget(right)
        lay.addLayout(content, 1)
        return w

    def _build_settings_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        form = QFormLayout(inner)
        form.setContentsMargins(10, 10, 10, 10)
        form.setSpacing(8)

        path_row = QWidget()
        pl = QHBoxLayout(path_row)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(6)
        self.set_path_label = QLabel(self.settings.get("addons_path") or "AddOns: не выбран")
        self.set_path_label.setFixedHeight(30)
        self.btn_set_path = QPushButton("Выбрать")
        self.btn_set_path.setFixedSize(120, 30)
        self.btn_set_path.clicked.connect(self._choose_addons_folder)
        pl.addWidget(self.set_path_label, 1)
        pl.addWidget(self.btn_set_path)
        form.addRow("Папка AddOns:", path_row)

        api_row = QWidget()
        al = QHBoxLayout(api_row)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(6)
        self.api_spin = QSpinBox()
        self.api_spin.setRange(100000, 999999)
        self.api_spin.setFixedSize(120, 30)
        self.api_spin.setValue(self.current_api)
        self.api_spin.valueChanged.connect(self._change_api)
        self.btn_detect_api = QPushButton("Взять из Log.txt")
        self.btn_detect_api.setFixedSize(170, 30)
        self.btn_detect_api.clicked.connect(self._parse_log_api_only)
        al.addWidget(self.api_spin)
        al.addWidget(self.btn_detect_api)
        al.addStretch(1)
        form.addRow("Текущая APIVersion игры:", api_row)

        self.theme_combo = QComboBox()
        self.theme_combo.setFixedSize(160, 30)
        self.theme_combo.addItems(["dark", "light"])
        self.theme_combo.setCurrentText(self.settings.get("theme", "dark"))
        self.theme_combo.currentTextChanged.connect(self._change_theme)
        form.addRow("Тема:", self.theme_combo)

        self.chk_auto_deps = QCheckBox("Автоматически устанавливать зависимости (DependsOn)")
        self.chk_auto_deps.setChecked(bool(self.settings.get("auto_install_deps", True)))
        self.chk_auto_deps.toggled.connect(lambda v: self.settings.set("auto_install_deps", v))
        form.addRow("", self.chk_auto_deps)

        self.chk_backup = QCheckBox("Делать бэкап перед обновлением / удалением")
        self.chk_backup.setChecked(bool(self.settings.get("backup_before_update", True)))
        self.chk_backup.toggled.connect(lambda v: self.settings.set("backup_before_update", v))
        form.addRow("", self.chk_backup)

        self.spin_backups = QSpinBox()
        self.spin_backups.setRange(1, 20)
        self.spin_backups.setFixedSize(100, 30)
        self.spin_backups.setValue(int(self.settings.get("max_backups", 5) or 5))
        self.spin_backups.valueChanged.connect(lambda v: self.settings.set("max_backups", v))
        form.addRow("Хранить бэкапов на аддон:", self.spin_backups)

        self.chk_backup_sv = QCheckBox("Бэкапить SavedVariables перед массовым обновлением")
        self.chk_backup_sv.setChecked(bool(self.settings.get("backup_savedvars_before_mass", False)))
        self.chk_backup_sv.toggled.connect(lambda v: self.settings.set("backup_savedvars_before_mass", v))
        form.addRow("", self.chk_backup_sv)

        self.chk_auto_catalog = QCheckBox("Обновлять каталог при запуске")
        self.chk_auto_catalog.setChecked(bool(self.settings.get("auto_refresh_catalog", True)))
        self.chk_auto_catalog.toggled.connect(lambda v: self.settings.set("auto_refresh_catalog", v))
        form.addRow("", self.chk_auto_catalog)

        self.chk_auto_detect_api = QCheckBox("Автоопределять APIVersion из Log.txt")
        self.chk_auto_detect_api.setChecked(bool(self.settings.get("auto_detect_api", True)))
        self.chk_auto_detect_api.toggled.connect(lambda v: self.settings.set("auto_detect_api", v))
        form.addRow("", self.chk_auto_detect_api)

        btns_row = QWidget()
        bl = QHBoxLayout(btns_row)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(6)
        self.btn_clear_backups = QPushButton("Очистить бэкапы")
        self.btn_clear_backups.setFixedSize(160, 30)
        self.btn_clear_backups.clicked.connect(self._clear_backups_action)
        self.btn_open_appdata = QPushButton("Открыть папку данных")
        self.btn_open_appdata.setFixedSize(180, 30)
        self.btn_open_appdata.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.APP_DIR))))
        bl.addWidget(self.btn_clear_backups)
        bl.addWidget(self.btn_open_appdata)
        bl.addStretch(1)
        form.addRow("", btns_row)

        info = QLabel(
            "Настройки и кэш хранятся в %APPDATA%\\MinionProto.\n"
            "Бэкапы аддонов лежат рядом с AddOns в .MinionBackups (игра их не загружает).\n"
            "Staging-распаковка — в .MinionStaging."
        )
        info.setObjectName("muted")
        info.setWordWrap(True)
        form.addRow("", info)

        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)
        return w

    def _build_bottom_bar(self):
        bar = QFrame()
        bar.setObjectName("bottomBar")
        bar.setFixedHeight(46)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(8)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFixedSize(220, 18)
        self.status_label = QLabel("Готово")
        self.status_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.status_label.setFixedHeight(24)
        self.btn_cancel_task = QPushButton("Отмена")
        self.btn_cancel_task.setFixedSize(90, 28)
        self.btn_cancel_task.setEnabled(False)
        self.btn_cancel_task.clicked.connect(self._cancel_tasks)
        self.btn_open_log = QPushButton("Лог")
        self.btn_open_log.setFixedSize(100, 28)
        self.btn_open_log.clicked.connect(lambda: self._switch_page(4))

        lay.addWidget(self.progress_bar)
        lay.addWidget(self.status_label, 1)
        lay.addWidget(self.btn_cancel_task)
        lay.addWidget(self.btn_open_log)
        return bar

    # ------------------------------------------------------------------
    # theme / profiles / state
    # ------------------------------------------------------------------
    def _apply_theme(self):
        theme = self.settings.get("theme", "dark")
        app = QApplication.instance()
        if app:
            app.setStyleSheet(DARK_QSS if theme == "dark" else LIGHT_QSS)

    def _restore_state(self):
        geo = self.settings.get("window_geometry", "")
        if geo:
            try:
                self.restoreGeometry(QByteArray.fromBase64(geo.encode()))
            except Exception:
                pass

    def _switch_page(self, idx):
        if idx < 0 or idx >= self.stack.count():
            return
        self.stack.setCurrentIndex(idx)
        if idx in self.nav_buttons:
            self.nav_buttons[idx].setChecked(True)
        self.settings.set("active_page", idx)
        if idx == 0:
            self._refresh_installed_table()
        elif idx == 1:
            self._render_catalog_page()
        elif idx == 2:
            self._refresh_updates_page()
        elif idx == 3:
            self._refresh_favorites_page()

    def _populate_profiles(self):
        self.profiles = eso_integration.detect_profiles()
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        saved = self.settings.get("addons_path", "")
        saved_found = False
        for name, path in self.profiles.items():
            self.profile_combo.addItem(name, str(path))
            if saved and Path(saved).resolve() == path.resolve():
                saved_found = True
        if saved and Path(saved).exists() and not saved_found:
            self.profile_combo.addItem("Сохранённый путь", saved)
            saved_found = True
        if not self.profile_combo.count():
            self.profile_combo.addItem("Не найден", "")
        if saved_found:
            idx = self.profile_combo.findData(saved)
            if idx >= 0:
                self.profile_combo.setCurrentIndex(idx)
        elif self.profiles:
            self.profile_combo.setCurrentIndex(0)
        self.profile_combo.blockSignals(False)

        if self.profile_combo.currentData():
            self._set_addons_root(Path(self.profile_combo.currentData()), save=False)

    def _on_profile_changed(self, idx):
        path_str = self.profile_combo.itemData(idx)
        if path_str:
            self._set_addons_root(Path(path_str))

    def _choose_addons_folder(self):
        start = str(self.addons_root or Path.home())
        d = QFileDialog.getExistingDirectory(self, "Выберите папку AddOns", start)
        if d:
            self._set_addons_root(Path(d))

    def _set_addons_root(self, path: Path, save=True):
        path = Path(path)
        self.addons_root = path
        if save:
            self.settings.set("addons_path", str(path))
        self.path_label.setFullText(f"AddOns: {path}")
        self.set_path_label.setText(str(path))
        installer.cleanup_staging(path)
        log_file = eso_integration.log_path_for(path)
        api = eso_integration.parse_api_from_log(log_file)
        if api and self.settings.get("auto_detect_api", True):
            self.current_api = api
            self.settings.set("current_api", api)
            self.api_label.setText(f"API: {api}")
            self.api_spin.setValue(api)
        self._rescan_addons()

    # ------------------------------------------------------------------
    # catalog loading
    # ------------------------------------------------------------------
    def _try_load_catalog_from_cache(self):
        try:
            cats = self.repo.get_categories(force=False)
            items = self.repo.get_catalog(force=False, categories=cats)
            if items:
                self._on_catalog_loaded(items, cats)
        except Exception:
            pass

    def _start_catalog_load(self, force=False):
        if self.catalog_worker and self.catalog_worker.isRunning():
            self._set_status("Каталог уже загружается...")
            return
        self._set_status("Загрузка каталога ESOUI...")
        self.catalog_worker = CatalogWorker(self.repo, force=force)
        self.catalog_worker.done.connect(self._on_catalog_loaded)
        self.catalog_worker.fail.connect(self._on_catalog_failed)
        self.catalog_worker.start()

    def _on_catalog_failed(self, err):
        self._set_status(f"Ошибка загрузки каталога: {err}")
        self._log(f"Catalog load failed: {err}")

    def _on_catalog_loaded(self, items, cats):
        self.catalog_items = items
        self.categories = cats
        prev_cat = self.cat_filter.currentData() if hasattr(self, "cat_filter") else 0
        self.cat_filter.blockSignals(True)
        self.cat_filter.clear()
        self.cat_filter.addItem("Все категории", 0)
        for cid, name in sorted(cats.items(), key=lambda x: x[1].lower()):
            self.cat_filter.addItem(name, cid)
        idx = self.cat_filter.findData(prev_cat)
        if idx >= 0:
            self.cat_filter.setCurrentIndex(idx)
        self.cat_filter.blockSignals(False)
        self._log(f"Каталог загружен: {len(items)} аддонов, категорий: {len(cats)}")
        self._recompute_statuses()
        self._refresh_installed_table()
        self._rebuild_filtered_catalog()
        self._sort_catalog_list()
        self._render_catalog_page()
        self._refresh_updates_page()
        self._refresh_favorites_page()
        self._update_right_panel()
        self._set_status(f"Каталог загружен: {len(items)} аддонов")

    # ------------------------------------------------------------------
    # scanning / statuses
    # ------------------------------------------------------------------
    def _rescan_addons(self):
        if not self.addons_root or not self.addons_root.exists():
            self.scanned = []
            self.scanned_index = {}
            self._recompute_statuses()
            self._refresh_installed_table()
            self._render_catalog_page()
            self._refresh_updates_page()
            self._refresh_favorites_page()
            self._update_right_panel()
            return
        self.scanned = addon_scanner.scan_addons(self.addons_root)
        self.scanned_index = addon_scanner.build_scanned_index(self.scanned)
        self._recompute_statuses()
        self._refresh_installed_table()
        self._rebuild_filtered_catalog()
        self._sort_catalog_list()
        self._render_catalog_page()
        self._refresh_updates_page()
        self._refresh_favorites_page()
        self._update_sidebar_badges()
        self._update_right_panel()
        self._update_update_all_button()
        if self.stack.currentIndex() == 4:
            self._run_diagnostics(show_result=False)

    def _recompute_statuses(self):
        if self.catalog_items:
            self.status_by_id = addon_scanner.match_catalog(self.catalog_items, self.scanned, self.current_api, self.meta)
            self.scanned_to_item = {}
            for info in self.status_by_id.values():
                if info.scanned:
                    self.scanned_to_item[info.scanned.manifest.path] = info.catalog_item
        else:
            self.status_by_id = {}
            self.scanned_to_item = {}
        self.updates_count = sum(1 for info in self.status_by_id.values() if info.status in ("update_available", "outdated"))
        self._update_sidebar_badges()

    def _update_sidebar_badges(self):
        if 2 in self.nav_buttons:
            self.nav_buttons[2].setText(f"Обновления ({self.updates_count})")
        if 3 in self.nav_buttons:
            self.nav_buttons[3].setText(f"Избранное ({len(self.favorites.ids)})")
        if hasattr(self, "updates_badge"):
            self.updates_badge.setText(f"Обновления: {self.updates_count}")
        self._update_update_all_button()

    def _update_update_all_button(self):
        if hasattr(self, "btn_update_all"):
            self.btn_update_all.setText(f"Обновить всё ({self.updates_count})")
        if hasattr(self, "updates_label"):
            self.updates_label.setText(f"Доступно обновлений: {self.updates_count}")

    # ------------------------------------------------------------------
    # installed table
    # ------------------------------------------------------------------
    def _refresh_installed_table(self):
        if not hasattr(self, "inst_table"):
            return
        self.inst_table.setRowCount(0)
        show_embedded = self.chk_show_embedded.isChecked()
        for s in self.scanned:
            if not s.standalone and not show_embedded:
                continue
            row = self.inst_table.rowCount()
            self.inst_table.insertRow(row)
            title = s.manifest.title or s.manifest.addon_name or s.manifest.path.parent.name
            if not s.standalone:
                title += f" [встроен в {s.embedded_in}]"
            title_item = QTableWidgetItem(title)
            title_item.setData(Qt.UserRole, str(s.manifest.path))
            self.inst_table.setItem(row, 0, title_item)

            try:
                rel_folder = str(s.manifest.path.parent.relative_to(self.addons_root))
            except Exception:
                rel_folder = s.manifest.path.parent.name
            self.inst_table.setItem(row, 1, QTableWidgetItem(rel_folder))
            self.inst_table.setItem(row, 2, QTableWidgetItem(s.manifest.version or "—"))

            api_txt = " ".join(str(x) for x in s.manifest.api_version) or "—"
            api_ok = (self.current_api in s.manifest.api_version) if s.manifest.api_version else True
            api_item = QTableWidgetItem(api_txt if api_ok else api_txt + " (устар.)")
            if not api_ok:
                api_item.setBackground(QColor(120, 40, 40))
                api_item.setForeground(QColor(255, 210, 210))
            self.inst_table.setItem(row, 3, api_item)

            entries = dependency_resolver.build_dep_entries(s.manifest, self.scanned, self.catalog_items, self.scanned_index)
            missing = [e["name"] for e in entries if e["required"] and (not e["satisfied"] or e["needs_update"])]
            deps_txt = "OK" if not missing else f"Не хватает: {', '.join(missing[:3])}" + ("..." if len(missing) > 3 else "")
            self.inst_table.setItem(row, 4, QTableWidgetItem(deps_txt))

            btn_libs = QPushButton(f"Libs ({len(s.manifest.depends_on)})")
            btn_libs.setFixedSize(66, 24)
            btn_libs.clicked.connect(lambda checked=False, man_path=str(s.manifest.path): self._select_installed_by_path(man_path, focus_deps=True))
            btn_del = QPushButton("Удалить")
            btn_del.setFixedSize(68, 24)
            btn_del.setEnabled(s.standalone)
            btn_del.clicked.connect(lambda checked=False, man_path=str(s.manifest.path): self._delete_by_manifest_path(man_path))
            self.inst_table.setCellWidget(row, 5, self._make_action_widget([btn_libs, btn_del], 150))

    def _find_scanned_by_path(self, path_str):
        target = Path(path_str)
        for s in self.scanned:
            if s.manifest.path == target or str(s.manifest.path) == str(path_str):
                return s
        return None

    def _select_installed_by_path(self, path_str, focus_deps=False):
        s = self._find_scanned_by_path(path_str)
        if not s:
            return
        self.active_scanned = s
        item = self.scanned_to_item.get(s.manifest.path)
        self.active_catalog_item = item
        for r in range(self.inst_table.rowCount()):
            it = self.inst_table.item(r, 0)
            if it and it.data(Qt.UserRole) == path_str:
                self.inst_table.selectRow(r)
                break
        self._update_right_panel()

    def _on_inst_table_selected(self):
        row = self.inst_table.currentRow()
        if row < 0:
            self.active_scanned = None
            self.active_catalog_item = None
            self._update_right_panel()
            return
        it = self.inst_table.item(row, 0)
        if not it:
            return
        s = self._find_scanned_by_path(it.data(Qt.UserRole))
        self.active_scanned = s
        self.active_catalog_item = self.scanned_to_item.get(s.manifest.path) if s else None
        self._update_right_panel()

    # ------------------------------------------------------------------
    # catalog table / filters / pages / sorting
    # ------------------------------------------------------------------
    def _on_catalog_header_clicked(self, col):
        if self.sort_col == col:
            self.sort_desc = not self.sort_desc
        else:
            self.sort_col = col
            self.sort_desc = False
        self._sort_catalog_list()
        self._render_catalog_page()

    def _apply_catalog_filters(self):
        self.page = 0
        self._rebuild_filtered_catalog()
        self._sort_catalog_list()
        self._render_catalog_page()

    def _reset_catalog_filters(self):
        self.cat_search.clear()
        self.cat_filter.setCurrentIndex(0)
        self.status_filter.setCurrentIndex(0)
        self._apply_catalog_filters()

    def _rebuild_filtered_catalog(self):
        if not hasattr(self, "cat_search"):
            return
        q = self.cat_search.text().strip().lower()
        cat_id = self.cat_filter.currentData() or 0
        st = self.status_filter.currentData() or "all"
        out = []
        for item in self.catalog_items:
            if q and q not in item.title.lower() and q not in item.author.lower():
                continue
            if cat_id and item.category_id != cat_id:
                continue
            info = self.status_by_id.get(item.id)
            status = info.status if info else "not_installed"
            if st == "updates":
                if status not in ("update_available", "outdated"):
                    continue
            elif st == "installed":
                if status not in ("installed", "update_available", "outdated", "installed_embedded"):
                    continue
            elif st == "not_installed":
                if status != "not_installed":
                    continue
            elif st == "libraries":
                if not (item.is_library or item.title.lower().startswith("lib")):
                    continue
            out.append(item)
        self.filtered_catalog = out
        self.page = 0

    def _sort_catalog_list(self):
        if not self.filtered_catalog:
            return
        col = self.sort_col
        if col == 0:
            key = lambda it: it.title.lower()
        elif col == 1:
            key = lambda it: version_utils.version_key(it.version)
        elif col == 2:
            key = lambda it: it.category.lower()
        elif col == 3:
            key = lambda it: update_sort_key(it.last_update)
        elif col == 4:
            order = {"not_installed": 0, "installed": 1, "installed_embedded": 2, "outdated": 3, "update_available": 4}
            key = lambda it: order.get((self.status_by_id.get(it.id).status if self.status_by_id.get(it.id) else "not_installed"), 0)
        else:
            key = lambda it: it.title.lower()
        self.filtered_catalog.sort(key=key, reverse=self.sort_desc)
        if hasattr(self, "cat_table"):
            self.cat_table.horizontalHeader().setSortIndicator(
                self.sort_col, Qt.DescendingOrder if self.sort_desc else Qt.AscendingOrder
            )

    def _prev_page(self):
        if self.page > 0:
            self.page -= 1
            self._render_catalog_page()

    def _next_page(self):
        max_page = max(0, (len(self.filtered_catalog) - 1) // self.page_size) if self.filtered_catalog else 0
        if self.page < max_page:
            self.page += 1
            self._render_catalog_page()

    def _render_catalog_page(self):
        if not hasattr(self, "cat_table"):
            return
        if not self.catalog_items:
            self.cat_table.setRowCount(0)
            self.page_label.setText("Стр. 0 / 0")
            self.catalog_count_label.setText("Найдено: 0")
            return
        if not self.filtered_catalog:
            self._rebuild_filtered_catalog()
            self._sort_catalog_list()
        total = len(self.filtered_catalog)
        max_page = max(0, (total - 1) // self.page_size) if total else 0
        self.page = min(self.page, max_page)
        start = self.page * self.page_size
        end = min(start + self.page_size, total)
        page_items = self.filtered_catalog[start:end]
        self.page_label.setText(f"Стр. {self.page + 1 if total else 0} / {max_page + 1 if total else 0}")
        self.catalog_count_label.setText(f"Найдено: {total}")
        self.btn_prev_page.setEnabled(self.page > 0)
        self.btn_next_page.setEnabled(self.page < max_page)

        self.cat_table.setRowCount(0)
        for item in page_items:
            info = self.status_by_id.get(item.id)
            status = info.status if info else "not_installed"
            row = self.cat_table.rowCount()
            self.cat_table.insertRow(row)

            title_item = QTableWidgetItem(item.title)
            title_item.setData(Qt.UserRole, item.id)
            self.cat_table.setItem(row, 0, title_item)
            self.cat_table.setItem(row, 1, QTableWidgetItem(item.version))
            self.cat_table.setItem(row, 2, QTableWidgetItem(item.category))
            self.cat_table.setItem(row, 3, QTableWidgetItem(fmt_update_date(item.last_update)))

            status_text = {
                "installed": "Установлен" + (" (изменён)" if info and info.local_modified else ""),
                "update_available": "Доступно обновление",
                "outdated": "Устарел (API)",
                "installed_embedded": "Встроен в другой",
                "not_installed": "Не установлен",
            }.get(status, status)
            st_item = QTableWidgetItem(status_text)
            if status == "outdated":
                st_item.setBackground(QColor(120, 40, 40))
                st_item.setForeground(QColor(255, 210, 210))
            elif status == "update_available":
                st_item.setBackground(QColor(120, 100, 30))
                st_item.setForeground(QColor(255, 240, 180))
            elif status == "installed_embedded":
                st_item.setBackground(QColor(45, 70, 110))
                st_item.setForeground(QColor(210, 225, 255))
            self.cat_table.setItem(row, 4, st_item)

            deps_count = len(info.scanned.manifest.depends_on) if (info and info.scanned) else 0
            libs_btn = QPushButton(f"Libs ({deps_count})")
            libs_btn.setFixedSize(64, 24)
            libs_btn.setToolTip("Показать зависимости в панели справа")
            libs_btn.clicked.connect(lambda checked=False, it=item: self._select_catalog_item(it.id, focus_deps=True))
            self.cat_table.setCellWidget(row, 5, libs_btn)

            btn_text = {
                "update_available": "Обновить",
                "not_installed": "Установить",
                "outdated": "Переустановить",
                "installed": "Установлен",
                "installed_embedded": "Встроен",
            }.get(status, "Установить")
            primary_btn = QPushButton(btn_text)
            primary_btn.setFixedSize(88, 24)
            primary_btn.setEnabled(status in ("not_installed", "update_available", "outdated"))
            primary_btn.clicked.connect(lambda checked=False, it=item: self._install_catalog_item(it))
            fav_btn = QPushButton("★" if self.favorites.contains(item.id) else "☆")
            fav_btn.setFixedSize(28, 24)
            fav_btn.clicked.connect(lambda checked=False, iid=item.id: self._toggle_favorite(iid))
            self.cat_table.setCellWidget(row, 6, self._make_action_widget([primary_btn, fav_btn], 132))

    def _select_catalog_item(self, item_id, focus_deps=False):
        item = next((x for x in self.catalog_items if x.id == item_id), None)
        if not item:
            return
        self.active_catalog_item = item
        info = self.status_by_id.get(item_id)
        self.active_scanned = info.scanned if info else None
        for r in range(self.cat_table.rowCount()):
            it = self.cat_table.item(r, 0)
            if it and it.data(Qt.UserRole) == item_id:
                self.cat_table.selectRow(r)
                break
        self._maybe_fetch_details(item)
        self._update_right_panel()

    def _on_cat_table_selected(self):
        row = self.cat_table.currentRow()
        if row < 0:
            self.active_catalog_item = None
            self.active_scanned = None
            self._update_right_panel()
            return
        it = self.cat_table.item(row, 0)
        if not it:
            return
        item_id = it.data(Qt.UserRole)
        item = next((x for x in self.catalog_items if x.id == item_id), None)
        self.active_catalog_item = item
        info = self.status_by_id.get(item_id) if item else None
        self.active_scanned = info.scanned if info else None
        if item:
            self._maybe_fetch_details(item)
        self._update_right_panel()

    # ------------------------------------------------------------------
    # updates page
    # ------------------------------------------------------------------
    def _refresh_updates_page(self):
        if not hasattr(self, "updates_table"):
            return
        items = []
        for info in self.status_by_id.values():
            if info.status in ("update_available", "outdated"):
                items.append(info)
        items.sort(key=lambda x: x.catalog_item.title.lower())
        self.updates_table.setRowCount(0)
        for info in items:
            item = info.catalog_item
            s = info.scanned
            row = self.updates_table.rowCount()
            self.updates_table.insertRow(row)
            title_item = QTableWidgetItem(item.title)
            title_item.setData(Qt.UserRole, item.id)
            self.updates_table.setItem(row, 0, title_item)
            local_ver = s.manifest.version if s else "—"
            self.updates_table.setItem(row, 1, QTableWidgetItem(local_ver or "—"))
            self.updates_table.setItem(row, 2, QTableWidgetItem(item.version or "—"))
            st_text = "Доступно обновление" if info.status == "update_available" else "Устарел (API)"
            st_item = QTableWidgetItem(st_text)
            if info.status == "outdated":
                st_item.setBackground(QColor(120, 40, 40))
                st_item.setForeground(QColor(255, 210, 210))
            else:
                st_item.setBackground(QColor(120, 100, 30))
                st_item.setForeground(QColor(255, 240, 180))
            self.updates_table.setItem(row, 3, st_item)
            btn = QPushButton("Обновить" if info.status == "update_available" else "Переустановить")
            btn.setFixedSize(104, 24)
            btn.clicked.connect(lambda checked=False, it=item: self._install_catalog_item(it))
            self.updates_table.setCellWidget(row, 4, self._make_action_widget([btn], 112))
        self._update_update_all_button()

    def _on_updates_table_selected(self):
        row = self.updates_table.currentRow()
        if row < 0:
            return
        it = self.updates_table.item(row, 0)
        if not it:
            return
        item = next((x for x in self.catalog_items if x.id == it.data(Qt.UserRole)), None)
        if item:
            self.active_catalog_item = item
            info = self.status_by_id.get(item.id)
            self.active_scanned = info.scanned if info else None
            self._update_right_panel()

    def _update_selected_action(self):
        rows = sorted(set(idx.row() for idx in self.updates_table.selectedIndexes()))
        if not rows:
            QMessageBox.information(self, "Обновление", "Выберите строки в таблице обновлений.")
            return
        jobs = []
        for r in rows:
            it = self.updates_table.item(r, 0)
            if not it:
                continue
            iid = it.data(Qt.UserRole)
            item = next((x for x in self.catalog_items if x.id == iid), None)
            if item:
                jobs.append({"type": "install", "addon_id": item.id, "title": item.title})
        if jobs:
            self._enqueue_jobs(jobs)

    # ------------------------------------------------------------------
    # favorites page
    # ------------------------------------------------------------------
    def _refresh_favorites_page(self):
        if not hasattr(self, "fav_table"):
            return
        self.fav_table.setRowCount(0)
        if not self.favorites.ids:
            return
        for iid in sorted(self.favorites.ids):
            item = next((x for x in self.catalog_items if x.id == iid), None)
            if not item:
                row = self.fav_table.rowCount()
                self.fav_table.insertRow(row)
                self.fav_table.setItem(row, 0, QTableWidgetItem(f"ID {iid} (нет в каталоге)"))
                continue
            info = self.status_by_id.get(iid)
            status = info.status if info else "not_installed"
            row = self.fav_table.rowCount()
            self.fav_table.insertRow(row)
            title_item = QTableWidgetItem(item.title)
            title_item.setData(Qt.UserRole, item.id)
            self.fav_table.setItem(row, 0, title_item)
            self.fav_table.setItem(row, 1, QTableWidgetItem(item.version))
            self.fav_table.setItem(row, 2, QTableWidgetItem(item.category))
            self.fav_table.setItem(row, 3, QTableWidgetItem(fmt_update_date(item.last_update)))
            status_text = {
                "installed": "Установлен" + (" (изменён)" if info and info.local_modified else ""),
                "update_available": "Доступно обновление",
                "outdated": "Устарел (API)",
                "installed_embedded": "Встроен в другой",
                "not_installed": "Не установлен",
            }.get(status, status)
            st_item = QTableWidgetItem(status_text)
            if status == "outdated":
                st_item.setBackground(QColor(120, 40, 40))
                st_item.setForeground(QColor(255, 210, 210))
            elif status == "update_available":
                st_item.setBackground(QColor(120, 100, 30))
                st_item.setForeground(QColor(255, 240, 180))
            self.fav_table.setItem(row, 4, st_item)

            deps_count = len(info.scanned.manifest.depends_on) if (info and info.scanned) else 0
            libs_btn = QPushButton(f"Libs ({deps_count})")
            libs_btn.setFixedSize(64, 24)
            libs_btn.clicked.connect(lambda checked=False, it=item: self._select_favorite_item(it.id))
            self.fav_table.setCellWidget(row, 5, libs_btn)

            btn_text = {
                "update_available": "Обновить",
                "not_installed": "Установить",
                "outdated": "Переустановить",
                "installed": "Установлен",
                "installed_embedded": "Встроен",
            }.get(status, "Установить")
            primary_btn = QPushButton(btn_text)
            primary_btn.setFixedSize(88, 24)
            primary_btn.setEnabled(status in ("not_installed", "update_available", "outdated"))
            primary_btn.clicked.connect(lambda checked=False, it=item: self._install_catalog_item(it))
            unfav_btn = QPushButton("★")
            unfav_btn.setFixedSize(28, 24)
            unfav_btn.setToolTip("Убрать из избранного")
            unfav_btn.clicked.connect(lambda checked=False, iid2=item.id: self._toggle_favorite(iid2))
            self.fav_table.setCellWidget(row, 6, self._make_action_widget([primary_btn, unfav_btn], 132))

    def _select_favorite_item(self, item_id):
        item = next((x for x in self.catalog_items if x.id == item_id), None)
        if not item:
            return
        self.active_catalog_item = item
        info = self.status_by_id.get(item_id)
        self.active_scanned = info.scanned if info else None
        for r in range(self.fav_table.rowCount()):
            it = self.fav_table.item(r, 0)
            if it and it.data(Qt.UserRole) == item_id:
                self.fav_table.selectRow(r)
                break
        self._maybe_fetch_details(item)
        self._update_right_panel()

    def _on_fav_table_selected(self):
        row = self.fav_table.currentRow()
        if row < 0:
            return
        it = self.fav_table.item(row, 0)
        if not it:
            return
        item_id = it.data(Qt.UserRole)
        if item_id is None:
            return
        item = next((x for x in self.catalog_items if x.id == item_id), None)
        if item:
            self.active_catalog_item = item
            info = self.status_by_id.get(item.id)
            self.active_scanned = info.scanned if info else None
            self._maybe_fetch_details(item)
            self._update_right_panel()

    def _toggle_favorite(self, addon_id):
        self.favorites.toggle(addon_id)
        QTimer.singleShot(0, self._after_favorite_change)

    def _after_favorite_change(self):
        self._update_sidebar_badges()
        self._render_catalog_page()
        self._refresh_favorites_page()
        self._update_right_panel()

    # ------------------------------------------------------------------
    # right panel / selection context
    # ------------------------------------------------------------------
    def _maybe_fetch_details(self, item: CatalogItem):
        if item.id in self.details_by_id:
            return
        if item.id in self.details_threads and self.details_threads[item.id].isRunning():
            return
        info = self.status_by_id.get(item.id)
        if info and info.scanned:
            return
        t = DetailsWorker(self.repo, item.id)
        t.done.connect(self._on_details_done)
        self.details_threads[item.id] = t
        t.start()

    def _on_details_done(self, addon_id, data):
        self.details_threads.pop(addon_id, None)
        if data:
            self.details_by_id[addon_id] = data
        if self.active_catalog_item and self.active_catalog_item.id == addon_id:
            self._update_right_panel()

    def _get_dep_entries_for_current(self):
        item = self.active_catalog_item
        s = self.active_scanned
        if s:
            return dependency_resolver.build_dep_entries(s.manifest, self.scanned, self.catalog_items, self.scanned_index)
        if item:
            details = self.details_by_id.get(item.id)
            if details:
                hint = repository.extract_deps_hint(details)
                if hint:
                    return dependency_resolver.build_entries_from_hint(hint, self.scanned, self.catalog_items, self.scanned_index)
            if item.id in self.details_threads:
                return [{"name": "Загрузка сведений о зависимостях...", "required": False, "satisfied": True,
                         "needs_update": False, "installed": False, "embedded": False, "note": "", "min_version": None,
                         "catalog_item": None, "scanned": None}]
        return []

    def _update_right_panel(self):
        if not self.right_panels:
            return
        item = self.active_catalog_item
        s = self.active_scanned
        info = self.status_by_id.get(item.id) if item else None
        if s is None and info:
            s = info.scanned
        if item is None and s:
            item = self.scanned_to_item.get(s.manifest.path)
            info = self.status_by_id.get(item.id) if item else None

        if not item and not s:
            for rp in self.right_panels:
                rp.clear_selection()
            return

        status = info.status if info else ("installed" if s else "not_installed")
        deps = self._get_dep_entries_for_current()
        has_backup = False
        if s:
            folder_name = s.manifest.path.parent.name
            has_backup = bool(installer.list_backups(self.addons_root).get(folder_name)) if self.addons_root else False

        title = item.title if item else (s.manifest.title or s.manifest.addon_name)
        meta_text = fmt_meta(item, info, s)

        desc_parts = []
        if item and item.description:
            desc_parts.append(item.description.replace("\n", "<br>"))
        if item:
            desc_parts.append(f'<p><a href="https://www.esoui.com/downloads/info{item.id}.html">Страница на ESOUI</a></p>')
        if s and not item:
            desc_parts.append(f"<p>Манифест: {s.manifest.path}</p>")
        desc_html = "".join(desc_parts) or "<i>Нет описания</i>"

        primary_enabled = False
        primary_text = "Установить"
        if item:
            if status == "not_installed":
                primary_text = "Установить"
                primary_enabled = True
            elif status == "update_available":
                primary_text = "Обновить"
                primary_enabled = True
            elif status == "outdated":
                primary_text = "Переустановить"
                primary_enabled = True
            elif status == "installed":
                primary_text = "Переустановить"
                primary_enabled = True
            elif status == "installed_embedded":
                primary_text = "Встроен"
                primary_enabled = False
        elif s:
            primary_text = "Переустановить"
            primary_enabled = False

        delete_enabled = bool(s and s.standalone)
        install_missing_enabled = bool(
            deps and any(
                e.get("required") and (not e.get("satisfied") or e.get("needs_update"))
                and e.get("catalog_item")
                for e in deps
            )
        )
        delete_libs_enabled = False
        if s and s.standalone:
            try:
                delete_libs_enabled = bool(
                    dependency_resolver.libs_to_delete_with_target(s, self.scanned)
                )
            except Exception:
                delete_libs_enabled = False
        rollback_enabled = has_backup
        open_folder_enabled = bool(s and s.manifest.path.parent.exists())
        esoui_enabled = bool(item)
        fav_enabled = bool(item)
        fav_text = "★ В избранном" if (item and self.favorites.contains(item.id)) else "☆ Избранное"

        for rp in self.right_panels:
            rp.show_data(
                title=title,
                meta_text=meta_text,
                desc_html=desc_html,
                dep_entries=deps,
                status_text=status,
                primary_text=primary_text,
                primary_enabled=primary_enabled,
                delete_enabled=delete_enabled,
                install_missing_enabled=install_missing_enabled,
                delete_libs_enabled=delete_libs_enabled,
                rollback_enabled=rollback_enabled,
                open_folder_enabled=open_folder_enabled,
                esoui_enabled=esoui_enabled,
                fav_enabled=fav_enabled,
                fav_text=fav_text,
            )

    # ------------------------------------------------------------------
    # right panel actions
    # ------------------------------------------------------------------
    def _right_primary(self):
        item = self.active_catalog_item
        if item:
            self._install_catalog_item(item)

    def _right_delete(self):
        s = self.active_scanned
        if s:
            self._delete_by_manifest_path(str(s.manifest.path))

    def _right_install_missing(self):
        deps = self._get_dep_entries_for_current()
        jobs = []
        for e in deps:
            if e.get("required") and (not e.get("satisfied") or e.get("needs_update")):
                ci = e.get("catalog_item")
                if ci:
                    jobs.append({"type": "install", "addon_id": ci.id, "title": ci.title})
        if not jobs:
            QMessageBox.information(self, "Зависимости", "Все обязательные зависимости установлены.")
            return
        self._enqueue_jobs(jobs)

    def _right_delete_libs(self):
        s = self.active_scanned
        if not s:
            return
        self._enqueue_jobs([{"type": "delete_libs", "manifest_path": str(s.manifest.path)}])

    def _right_rollback(self):
        s = self.active_scanned
        if not s or not self.addons_root:
            return
        folder_name = s.manifest.path.parent.name
        ok, msg = installer.restore_latest_backup(folder_name, self.addons_root)
        QMessageBox.information(self, "Откат", msg)
        if ok:
            self._rescan_addons()
            self._update_right_panel()

    def _right_open_folder(self):
        s = self.active_scanned
        if s and s.manifest.path.parent.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(s.manifest.path.parent)))

    def _right_esoui(self):
        item = self.active_catalog_item
        if item:
            QDesktopServices.openUrl(QUrl(f"https://www.esoui.com/downloads/info{item.id}.html"))

    def _right_favorite(self):
        item = self.active_catalog_item
        if item:
            self._toggle_favorite(item.id)

    # ------------------------------------------------------------------
    # install / delete actions
    # ------------------------------------------------------------------
    def _install_catalog_item(self, item: CatalogItem):
        if not self.addons_root:
            QMessageBox.warning(self, "Установка", "Сначала выберите папку AddOns.")
            return
        if not self._ensure_writable():
            return
        self._enqueue_jobs([{"type": "install", "addon_id": item.id, "title": item.title}])

    def _delete_by_manifest_path(self, man_path: str):
        s = self._find_scanned_by_path(man_path)
        if not s:
            return
        if not s.standalone:
            QMessageBox.information(
                self, "Удаление",
                "Встроенная библиотека удаляется вместе с родительским аддоном.",
            )
            return
        title = s.manifest.title or s.manifest.addon_name
        res = QMessageBox.question(
            self, "Удаление",
            f"Удалить аддон «{title}»?\n\nПапка будет перемещена в .MinionBackups (можно откатить).",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if res != QMessageBox.Yes:
            return
        self._enqueue_jobs([{"type": "delete", "manifest_path": man_path, "delete_libs": False}])

    def _choose_zip_install(self):
        if not self.addons_root:
            QMessageBox.warning(self, "Установка", "Сначала выберите папку AddOns.")
            return
        files, _ = QFileDialog.getOpenFileNames(
            self, "Выберите ZIP-архивы", str(Path.home()), "ZIP (*.zip)"
        )
        if not files:
            return
        jobs = [{"type": "install_file", "zip_path": f, "title": Path(f).name} for f in files]
        self._enqueue_jobs(jobs)

    def _update_all_action(self):
        jobs = []
        for info in self.status_by_id.values():
            if info.status in ("update_available", "outdated"):
                ci = info.catalog_item
                jobs.append({"type": "install", "addon_id": ci.id, "title": ci.title})
        if not jobs:
            QMessageBox.information(self, "Обновление", "Нет доступных обновлений.")
            return
        if self.settings.get("backup_savedvars_before_mass", False):
            jobs = [{"type": "backup_savedvars"}] + jobs
        self._enqueue_jobs(jobs)

    def _check_all_deps_action(self):
        problems = []
        for s in self.scanned:
            if not s.standalone:
                continue
            entries = dependency_resolver.build_dep_entries(
                s.manifest, self.scanned, self.catalog_items, self.scanned_index
            )
            for e in entries:
                if e.get("required") and (not e.get("satisfied") or e.get("needs_update")):
                    problems.append(
                        f"{s.manifest.title or s.manifest.addon_name}: "
                        f"{e['name']} — {e.get('note') or 'отсутствует'}"
                    )
        if not problems:
            QMessageBox.information(self, "Зависимости", "Все обязательные зависимости установлены.")
            return
        QMessageBox.warning(self, "Проблемы с зависимостями", "\n".join(problems[:30]))

    def _delete_orphans_action(self):
        orphans = dependency_resolver.orphan_libraries(self.scanned)
        if not orphans:
            QMessageBox.information(self, "Библиотеки", "Неиспользуемых библиотек не найдено.")
            return
        names = ", ".join(s.manifest.addon_name for s in orphans)
        res = QMessageBox.question(
            self, "Удаление",
            f"Удалить неиспользуемые библиотеки?\n\n{names}\n\n(С бэкапом, можно откатить.)",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if res != QMessageBox.Yes:
            return
        self._enqueue_jobs([{"type": "delete_orphans"}])

    # ------------------------------------------------------------------
    # context menu
    # ------------------------------------------------------------------
    def _show_context_menu(self, table, source, pos):
        item_row = table.itemAt(pos)
        if item_row is None:
            return
        table.selectRow(item_row.row())
        menu = QMenu(self)

        if source in ("catalog", "favorites", "updates"):
            it = table.item(item_row.row(), 0)
            if not it:
                return
            iid = it.data(Qt.UserRole)
            item = next((x for x in self.catalog_items if x.id == iid), None)
            if not item:
                return
            menu.addAction("Установить / Обновить").triggered.connect(
                lambda: self._install_catalog_item(item)
            )
            fav_label = "★ Убрать из избранного" if self.favorites.contains(item.id) else "☆ В избранное"
            menu.addAction(fav_label).triggered.connect(lambda: self._toggle_favorite(item.id))
            menu.addAction("Открыть на ESOUI").triggered.connect(
                lambda: QDesktopServices.openUrl(
                    QUrl(f"https://www.esoui.com/downloads/info{item.id}.html")
                )
            )
        elif source == "installed":
            it = table.item(item_row.row(), 0)
            if not it:
                return
            s = self._find_scanned_by_path(it.data(Qt.UserRole))
            if not s:
                return
            menu.addAction("Открыть папку").triggered.connect(
                lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(s.manifest.path.parent)))
            )
            if s.standalone:
                menu.addAction("Удалить").triggered.connect(
                    lambda: self._delete_by_manifest_path(str(s.manifest.path))
                )
                menu.addAction("Удалить + неисп. Libs").triggered.connect(
                    lambda: self._enqueue_jobs([
                        {"type": "delete", "manifest_path": str(s.manifest.path), "delete_libs": True}
                    ])
                )
                folder_name = s.manifest.path.parent.name
                if self.addons_root and installer.list_backups(self.addons_root).get(folder_name):
                    menu.addAction("Откатить (последний бэкап)").triggered.connect(self._right_rollback)

        menu.exec(table.viewport().mapToGlobal(pos))

    # ------------------------------------------------------------------
    # settings handlers
    # ------------------------------------------------------------------
    def _change_api(self, value):
        self.current_api = int(value)
        self.settings.set("current_api", self.current_api)
        self.api_label.setText(f"API: {self.current_api}")
        self._recompute_statuses()
        self._refresh_installed_table()
        self._render_catalog_page()
        self._refresh_updates_page()

    def _change_theme(self, theme):
        self.settings.set("theme", theme)
        self._apply_theme()

    # ------------------------------------------------------------------
    # diagnostics / log
    # ------------------------------------------------------------------
    def _run_diagnostics(self, show_result=True):
        report = []
        issues = []
        report.append(f"MinionProto v6 — диагностика {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}")
        report.append("")
        report.append(f"AddOns: {self.addons_root}")
        report.append(f"APIVersion: {self.current_api}")
        report.append(f"Каталог: {len(self.catalog_items)} аддонов")
        report.append(f"Отсканировано: {len(self.scanned)} манифестов")
        report.append("")

        if not self.addons_root or not self.addons_root.exists():
            issues.append("Папка AddOns не найдена")
        else:
            log_path = eso_integration.log_path_for(self.addons_root)
            if log_path.exists():
                report.append(f"Log.txt: найден ({log_path})")
                api = eso_integration.parse_api_from_log(log_path)
                if api:
                    report.append(f"  APIVersion из лога: {api}")
                    if api != self.current_api:
                        issues.append(
                            f"APIVersion в настройках ({self.current_api}) не совпадает с логом ({api})"
                        )
            else:
                issues.append(f"Log.txt не найден: {log_path}")

        for s in self.scanned:
            for issue in s.manifest.issues:
                issues.append(f"{s.manifest.path.name}: {issue}")

        for s in self.scanned:
            if not s.standalone:
                continue
            entries = dependency_resolver.build_dep_entries(
                s.manifest, self.scanned, self.catalog_items, self.scanned_index
            )
            for e in entries:
                if e.get("required") and not e.get("satisfied"):
                    issues.append(
                        f"{s.manifest.title or s.manifest.addon_name}: не хватает {e['name']}"
                    )

        outdated = [i for i in self.status_by_id.values() if i.status == "outdated"]
        if outdated:
            issues.append(f"Устаревших по API: {len(outdated)}")

        report.append("")
        report.append(f"Проблем найдено: {len(issues)}")
        if issues:
            report.append("")
            for i in issues[:50]:
                report.append(f"  • {i}")
            if len(issues) > 50:
                report.append(f"  ... и ещё {len(issues) - 50}")

        self.diag_report.setPlainText("\n".join(report))
        self.diag_issues.clear()
        for i in issues[:100]:
            self.diag_issues.addItem(i)

        if show_result:
            self._set_status(f"Диагностика: {len(issues)} проблем")
        self._refresh_log_view()

    def _refresh_log_view(self):
        if not hasattr(self, "log_view"):
            return
        try:
            if paths.LOG_FILE.exists():
                text = paths.LOG_FILE.read_text(encoding="utf-8", errors="ignore")
                lines = text.splitlines()[-200:]
                self.log_view.setPlainText("\n".join(lines))
        except Exception:
            pass

    def _parse_log_action(self):
        if not self.addons_root:
            QMessageBox.warning(self, "Лог", "Сначала выберите папку AddOns.")
            return
        log_path = eso_integration.log_path_for(self.addons_root)
        if not log_path.exists():
            QMessageBox.information(self, "Лог", f"Log.txt не найден: {log_path}")
            return
        api = eso_integration.parse_api_from_log(log_path)
        if api and self.settings.get("auto_detect_api", True):
            self.current_api = api
            self.settings.set("current_api", api)
            self.api_label.setText(f"API: {api}")
            self.api_spin.setValue(api)
            self._recompute_statuses()
        errors = eso_integration.parse_log_errors(log_path, limit=60)
        self.diag_report.clear()
        self.diag_issues.clear()
        report = [f"Log.txt: {log_path}",
                  f"APIVersion из лога: {api or 'не найден'}",
                  "",
                  f"Найдено строк с ключевыми словами: {len(errors)}"]
        if errors:
            report.append("")
            report.extend(errors[-30:])
        self.diag_report.setPlainText("\n".join(report))
        for e in errors[:100]:
            self.diag_issues.addItem(e)
        if api:
            self._rescan_addons()
        self._set_status(f"Лог обработан: ошибок {len(errors)}, API {api or '—'}")

    def _parse_log_api_only(self):
        if not self.addons_root:
            return
        log_path = eso_integration.log_path_for(self.addons_root)
        api = eso_integration.parse_api_from_log(log_path)
        if api:
            self.current_api = api
            self.api_spin.setValue(api)
            self.settings.set("current_api", api)
            self.api_label.setText(f"API: {api}")
            self._recompute_statuses()
            QMessageBox.information(self, "API", f"APIVersion из Log.txt: {api}")
        else:
            QMessageBox.information(self, "API", "APIVersion в Log.txt не найдена.")

    def _fix_manifests_action(self):
        if not self.addons_root or not self.addons_root.exists():
            return
        fixed = 0
        errors = []
        for s in self.scanned:
            if not s.manifest.issues:
                continue
            p = s.manifest.path
            try:
                changed, msg = manifest_parser.fix_manifest_file(p)
                if changed:
                    fixed += 1
                    self._log(f"Исправлен манифест {p.name}: {msg}")
            except Exception as e:
                errors.append(f"{p.name}: {e}")
        QMessageBox.information(
            self, "Манифесты",
            f"Исправлено файлов: {fixed}" + (f"\nОшибок: {len(errors)}" if errors else "")
        )
        if fixed:
            self._rescan_addons()

    def _backup_savedvars_action(self):
        if not self.addons_root:
            QMessageBox.warning(self, "SavedVariables", "Сначала выберите папку AddOns.")
            return
        ok, msg = eso_integration.backup_savedvars(self.addons_root)
        if ok:
            QMessageBox.information(self, "SavedVariables", f"Бэкап создан:\n{msg}")
        else:
            QMessageBox.warning(self, "SavedVariables", msg)

    def _clear_cache_action(self):
        res = QMessageBox.question(
            self, "Кэш",
            "Очистить кэш каталога и деталей?\nКаталог будет загружен заново.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if res != QMessageBox.Yes:
            return
        try:
            for p in paths.CACHE_DIR.glob("*.json"):
                p.unlink()
        except Exception as e:
            self._log(f"Ошибка очистки кэша: {e}")
        self._set_status("Кэш очищен")
        self._start_catalog_load(force=True)

    def _clear_backups_action(self):
        if not self.addons_root:
            return
        res = QMessageBox.question(
            self, "Бэкапы",
            "Удалить все бэкапы аддонов?\n(.MinionBackups)",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if res != QMessageBox.Yes:
            return
        installer.purge_backups(self.addons_root)
        self._set_status("Бэкапы удалены")
        self._update_right_panel()

    # ------------------------------------------------------------------
    # task queue
    # ------------------------------------------------------------------
    def _enqueue_jobs(self, jobs):
        if not jobs:
            return
        if not self.addons_root:
            QMessageBox.warning(self, "Задача", "Сначала выберите папку AddOns.")
            return
        if self.task_worker and self.task_worker.isRunning():
            QMessageBox.information(self, "Задача", "Дождитесь завершения текущей задачи.")
            return
        self._start_task_worker(jobs)

    def _start_task_worker(self, jobs):
        self.batch_results = []
        self.task_worker = TaskWorker(
            self.repo,
            self.addons_root,
            jobs,
            self.catalog_items,
            auto_install_deps=bool(self.settings.get("auto_install_deps", True)),
            backup_before_update=bool(self.settings.get("backup_before_update", True)),
            max_backups=int(self.settings.get("max_backups", 5) or 5),
        )
        self.task_worker.log_message.connect(self._log)
        self.task_worker.progress_changed.connect(self._on_task_progress)
        self.task_worker.job_finished.connect(self._on_task_job_finished)
        self.task_worker.batch_finished.connect(self._on_task_batch_finished)
        self.task_worker.addons_changed.connect(self._on_addons_changed)
        self.task_worker.installed_meta.connect(self._on_installed_meta)
        self.task_worker.details_ready.connect(self._on_details_ready)
        self.btn_cancel_task.setEnabled(True)
        self.progress_bar.setValue(0)
        self._set_status(f"Выполняется задач: {len(jobs)}")
        self.task_worker.start()

    def _cancel_tasks(self):
        if self.task_worker and self.task_worker.isRunning():
            self.task_worker.cancel_event.set()
            self._set_status("Отмена...")

    def _on_task_progress(self, pct, text):
        self.progress_bar.setValue(int(pct))
        self._set_status(text or f"{pct}%")

    def _on_task_job_finished(self, title, ok, msg):
        prefix = "✔" if ok else "✘"
        self.batch_results.append((title, ok, msg))
        self._log(f"{prefix} {title}: {msg}")
        self._set_status(f"{prefix} {title}: {msg}")

    def _on_task_batch_finished(self):
        self.btn_cancel_task.setEnabled(False)
        self.progress_bar.setValue(100)
        ok_count = sum(1 for _, ok, _ in self.batch_results if ok)
        fail_count = len(self.batch_results) - ok_count
        self._set_status(f"Готово: успешно {ok_count}, ошибок {fail_count}")
        self._rescan_addons()

    def _on_addons_changed(self):
        # Рескан один раз в _on_task_batch_finished — избегаем N-кратных перестроений.
        pass

    def _on_installed_meta(self, dest, addon_id, version):
        folders = self.meta.setdefault("folders", {})
        folder_name = Path(dest).name
        try:
            fp = addon_scanner.folder_fingerprint(Path(dest))
        except Exception:
            fp = ""
        folders[folder_name] = {
            "addon_id": int(addon_id),
            "version": version,
            "fingerprint": fp,
            "installed_at": datetime.now().isoformat(),
        }
        settings_store.save_meta(paths.META_FILE, self.meta)

    def _on_details_ready(self, addon_id, data):
        if data:
            self.details_by_id[int(addon_id)] = data
        if self.active_catalog_item and self.active_catalog_item.id == addon_id:
            self._update_right_panel()

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _ensure_writable(self):
        try:
            if self.addons_root and not self.addons_root.exists():
                self.addons_root.mkdir(parents=True, exist_ok=True)
            test = self.addons_root / ".minion_write_test"
            test.write_text("ok", encoding="utf-8")
            test.unlink()
            return True
        except Exception as e:
            QMessageBox.warning(self, "Доступ", f"Нет прав на запись в папку AddOns:\n{e}")
            return False

    def _set_status(self, text):
        if hasattr(self, "status_label"):
            self.status_label.setText(text)

    def _log(self, msg):
        try:
            self.logger.info(msg)
        except Exception:
            pass
        if hasattr(self, "log_view"):
            self.log_view.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')} {msg}")

    def closeEvent(self, event):
        try:
            geo = self.saveGeometry().toBase64().data().decode("ascii")
            self.settings.set("window_geometry", geo)
        except Exception:
            pass
        if self.task_worker and self.task_worker.isRunning():
            self.task_worker.cancel_event.set()
            self.task_worker.wait(3000)
        if self.catalog_worker and self.catalog_worker.isRunning():
            self.catalog_worker.wait(2000)
        for t in list(self.details_threads.values()):
            try:
                t.wait(500)
            except Exception:
                pass
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setOrganizationName("MinionProto")
    w = MainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
