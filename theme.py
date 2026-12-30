# -*- coding: utf-8 -*-
DARK_QSS = """
QWidget { background-color: #26282b; color: #e2e2e2; font-size: 13px; }
QFrame#topBar, QFrame#bottomBar, QFrame#sidebar { background-color: #1e2022; border: 0px; }
QFrame#rightPanel { background-color: #2c2f33; border-left: 1px solid #3a3d41; }
QLabel#panelTitle { font-size: 15px; font-weight: bold; color: #ffffff; }
QLabel#muted { color: #9aa0a6; }
QLabel#badge { background-color: #3a3d41; border-radius: 4px; padding: 2px 6px; color: #ffd166; font-weight: bold; }
QLineEdit, QComboBox, QSpinBox, QTextBrowser, QTextEdit, QPlainTextEdit, QListWidget, QTableWidget {
    background-color: #32353a; color: #e2e2e2; border: 1px solid #45494e; border-radius: 3px;
    selection-background-color: #3d6ea8;
}
QPushButton {
    background-color: #3f4348; color: #e2e2e2; border: 1px solid #555a60; border-radius: 3px;
    padding: 2px 6px;
}
QPushButton:hover { background-color: #4b5056; }
QPushButton:pressed { background-color: #363a3f; }
QPushButton:disabled { background-color: #2f3236; color: #777c82; border-color: #3c4044; }
QPushButton#navButton { text-align: left; padding-left: 14px; background-color: transparent; border: 0px; border-radius: 4px; font-size: 13px; }
QPushButton#navButton:hover { background-color: #2f3236; }
QPushButton#navButton:checked { background-color: #3d6ea8; color: #ffffff; font-weight: bold; }
QHeaderView::section { background-color: #2f3236; color: #cfd3d7; border: 1px solid #3f4348; padding: 4px; }
QTableWidget { gridline-color: #3a3d41; }
QGroupBox { border: 1px solid #45494e; border-radius: 4px; margin-top: 8px; padding-top: 6px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; color: #cfd3d7; }
QProgressBar { background-color: #32353a; border: 1px solid #45494e; border-radius: 3px; text-align: center; }
QProgressBar::chunk { background-color: #3d6ea8; }
QScrollBar:vertical { background: #2c2f33; width: 10px; }
QScrollBar::handle:vertical { background: #555a60; border-radius: 4px; min-height: 24px; }
"""

LIGHT_QSS = """
QWidget { background-color: #f3f4f6; color: #1f2328; font-size: 13px; }
QFrame#topBar, QFrame#bottomBar, QFrame#sidebar { background-color: #e7e9ec; border: 0px; }
QFrame#rightPanel { background-color: #ffffff; border-left: 1px solid #d0d4d9; }
QLabel#panelTitle { font-size: 15px; font-weight: bold; color: #111827; }
QLabel#muted { color: #6b7280; }
QLabel#badge { background-color: #ffffff; border: 1px solid #d0d4d9; border-radius: 4px; padding: 2px 6px; color: #b45309; font-weight: bold; }
QLineEdit, QComboBox, QSpinBox, QTextBrowser, QTextEdit, QPlainTextEdit, QListWidget, QTableWidget {
    background-color: #ffffff; color: #1f2328; border: 1px solid #c7ccd1; border-radius: 3px;
    selection-background-color: #3b82f6;
}
QPushButton {
    background-color: #e5e7eb; color: #1f2328; border: 1px solid #c7ccd1; border-radius: 3px;
    padding: 2px 6px;
}
QPushButton:hover { background-color: #d9dde2; }
QPushButton:pressed { background-color: #cfd4da; }
QPushButton:disabled { background-color: #f0f1f3; color: #9ca3af; border-color: #dcdfe3; }
QPushButton#navButton { text-align: left; padding-left: 14px; background-color: transparent; border: 0px; border-radius: 4px; font-size: 13px; }
QPushButton#navButton:hover { background-color: #d9dde2; }
QPushButton#navButton:checked { background-color: #3b82f6; color: #ffffff; font-weight: bold; }
QHeaderView::section { background-color: #e9ebee; color: #1f2328; border: 1px solid #c7ccd1; padding: 4px; }
QTableWidget { gridline-color: #dcdfe3; }
QGroupBox { border: 1px solid #c7ccd1; border-radius: 4px; margin-top: 8px; padding-top: 6px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; color: #374151; }
QProgressBar { background-color: #e5e7eb; border: 1px solid #c7ccd1; border-radius: 3px; text-align: center; }
QProgressBar::chunk { background-color: #3b82f6; }
QScrollBar:vertical { background: #f0f1f3; width: 10px; }
QScrollBar::handle:vertical { background: #c7ccd1; border-radius: 4px; min-height: 24px; }
"""
