"""Dark palette and stylesheet for InsightHub (Ominis workstation)."""

from __future__ import annotations

BG = "#070d1b"
BG_RAISED = "#0a1326"
PANEL = "#0d1730"
PANEL_ALT = "#101d3b"
LINE = "#223352"
LINE_SOFT = "#17243f"
INK = "#dbe7ff"
MUTED = "#8fa3c8"
GLOW = "#58e1ff"
EMBER = "#ffb45c"
GREEN = "#7ef0b2"
RED = "#ff6b81"
VIOLET = "#b18cff"
# Luxury accents layered onto the WinterGate navy theme.
GOLD = "#e8c98a"
GOLD_SOFT = "#b99b63"
GOLD_DIM = "#6f5d3f"

STYLESHEET = f"""
* {{
    font-family: "Segoe UI", "Segoe UI Variable", "Noto Sans", sans-serif;
    font-size: 10pt;
    outline: 0;
}}
QMainWindow, QDialog {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #081126, stop:0.52 #060c18, stop:1 #0b0f1e);
}}
QWidget {{
    color: {INK};
}}
QToolTip {{
    background: #101a30;
    color: {INK};
    border: 1px solid {GOLD_SOFT};
    padding: 6px 9px;
    border-radius: 7px;
}}

QMenuBar {{
    background: transparent;
    border-bottom: 1px solid {GOLD_DIM};
    padding: 3px 8px;
}}
QMenuBar::item {{
    padding: 5px 11px;
    border-radius: 6px;
    color: {MUTED};
    letter-spacing: 0.3px;
}}
QMenuBar::item:selected {{ background: #101d36; color: {GOLD}; }}
QMenu {{
    background: #0c162b;
    border: 1px solid {GOLD_DIM};
    padding: 6px;
    border-radius: 9px;
}}
QMenu::item {{ padding: 7px 24px 7px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: #172846; color: {GOLD}; }}
QMenu::separator {{ height: 1px; background: {GOLD_DIM}; margin: 6px 8px; opacity: 0.5; }}

QFrame#CommandBar {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #0e1c38, stop:0.5 #09142a, stop:1 #141a31);
    border: 1px solid #33405f;
    border-top: 1px solid {GOLD_DIM};
    border-radius: 16px;
}}
QFrame#Card {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #0e1a34, stop:1 #0a1327);
    border: 1px solid #253654;
    border-radius: 13px;
}}
QFrame#SidePanel {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #0c1932, stop:1 #080f20);
    border: 1px solid #263858;
    border-top: 1px solid #4a4660;
    border-radius: 15px;
}}
QFrame#Inspector {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #0d1931, stop:1 #091123);
    border: 1px solid #263858;
    border-top: 1px solid #4a4660;
    border-radius: 15px;
}}
QFrame#Hairline {{ background: {GOLD_DIM}; max-height: 1px; min-height: 1px; }}

QLabel#BrandMark {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #2b2440, stop:0.55 #152647, stop:1 #0d1b34);
    border: 1px solid {GOLD_SOFT};
    border-radius: 12px;
    color: {GOLD};
    font-weight: 800;
    font-size: 13pt;
    letter-spacing: 0.5px;
}}
QLabel#BrandIcon {{
    background: transparent;
    border: 0;
    padding: 0;
    margin: 0;
}}
QLabel#BrandName {{
    font-size: 14pt;
    font-weight: 800;
    letter-spacing: 2.2px;
    color: #f2ead9;
}}
QLabel#BrandSub {{
    color: {GOLD_SOFT};
    font-size: 8pt;
    letter-spacing: 1.6px;
    text-transform: uppercase;
}}
QLabel#Eyebrow {{
    color: {GOLD};
    font-size: 8pt;
    font-weight: 700;
    letter-spacing: 1.8px;
    text-transform: uppercase;
}}
QLabel#PageTitle {{
    font-size: 17pt;
    font-weight: 700;
    color: #f4eee2;
    letter-spacing: 0.2px;
}}
QLabel#Hint {{ color: {MUTED}; font-size: 9pt; }}
QLabel#CardLabel {{
    color: {MUTED};
    font-size: 8pt;
    letter-spacing: 1.4px;
    text-transform: uppercase;
}}
QLabel#CardValue {{ font-size: 22pt; font-weight: 700; color: #f3ecdf; }}
QLabel#SectionLabel {{
    color: {GOLD};
    font-size: 8pt;
    font-weight: 700;
    letter-spacing: 1.5px;
    text-transform: uppercase;
}}
QLabel#Mono {{
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: 9pt;
    color: #bfd4ff;
}}
QLabel#Pill {{
    background: {PANEL_ALT};
    border: 1px solid {LINE};
    border-radius: 9px;
    color: {MUTED};
    font-size: 8pt;
    padding: 2px 8px;
}}
QLabel#PillGood {{
    background: #0f2a22;
    border: 1px solid #1f5b45;
    border-radius: 9px;
    color: {GREEN};
    font-size: 8pt;
    padding: 2px 8px;
}}
QLabel#PillWarn {{
    background: #2a2110;
    border: 1px solid #5a3a1e;
    border-radius: 9px;
    color: {EMBER};
    font-size: 8pt;
    padding: 2px 8px;
}}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit {{
    background: #071021;
    border: 1px solid #2a3a5a;
    border-radius: 9px;
    padding: 7px 10px;
    selection-background-color: #26466f;
    selection-color: #f5efe2;
    min-height: 18px;
}}
QLineEdit:hover, QSpinBox:hover, QComboBox:hover, QDateEdit:hover {{
    border-color: #3e5378;
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QComboBox:focus, QDateEdit:focus {{
    border: 1px solid {GOLD};
    background: #09152a;
}}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{
    color: #5c6c8a;
    background: #0a1120;
}}
QDateEdit:disabled {{ color: #5c6c8a; background: #0a1120; }}
QLineEdit#TargetInput {{
    font-size: 12pt;
    padding: 10px 14px;
    border-radius: 11px;
}}
QComboBox::drop-down {{ border: 0; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {PANEL};
    border: 1px solid {LINE};
    selection-background-color: {PANEL_ALT};
    selection-color: {GLOW};
    padding: 4px;
}}
QSpinBox::up-button, QSpinBox::down-button {{
    width: 16px; border: 0; background: transparent;
}}

QPushButton {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #142442, stop:1 #0e1a33);
    border: 1px solid #2d4062;
    border-radius: 9px;
    padding: 8px 14px;
    color: {INK};
}}
QPushButton:hover {{ border-color: {GOLD_SOFT}; background: #172b4d; color: #fff7e8; }}
QPushButton:pressed {{ background: #0f1c36; border-color: {GOLD_DIM}; }}
QPushButton:disabled {{ color: #5c6c8a; background: #0a1120; border-color: #16223a; }}
QPushButton#Primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #1b4a85, stop:0.55 #2464a6, stop:1 #1a4a80);
    border: 1px solid {GOLD_SOFT};
    color: #f7f1e4;
    font-weight: 700;
    letter-spacing: 0.4px;
    padding: 10px 22px;
}}
QPushButton#Primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #235b9d, stop:0.55 #2d75bd, stop:1 #215891);
    border-color: {GOLD};
}}
QPushButton#Primary:pressed {{ background: #1a426f; }}
QPushButton#Primary:disabled {{ background: #14294a; border-color: #223b5e; color: #6d82a4; }}
QPushButton#Danger {{
    background: #2a1420;
    border: 1px solid #5a2436;
    color: {RED};
}}
QPushButton#Danger:hover {{ background: #3a1a2a; border-color: #8a4058; }}

QCheckBox {{ spacing: 8px; color: {INK}; }}
QCheckBox::indicator {{
    width: 15px; height: 15px;
    border: 1px solid {LINE};
    border-radius: 4px;
    background: {BG};
}}
QCheckBox::indicator:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {GLOW}, stop:1 {GOLD_SOFT});
    border: 1px solid {GOLD};
}}
QCheckBox::indicator:disabled {{ border-color: #22304d; background: #0a1120; }}

QTabWidget::pane {{
    border: 1px solid #263858;
    border-top: 1px solid {GOLD_DIM};
    border-radius: 13px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #0c1730, stop:1 #091123);
    top: -1px;
}}
QTabBar::tab {{
    background: transparent;
    color: {MUTED};
    padding: 9px 17px;
    margin-right: 4px;
    border: 1px solid transparent;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
    font-weight: 600;
    letter-spacing: 0.3px;
}}
QTabBar::tab:hover {{ color: #f4eee2; background: #0c172c; }}
QTabBar::tab:selected {{
    color: {GOLD};
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #12223e, stop:1 #0c1730);
    border: 1px solid #334668;
    border-top: 2px solid {GOLD};
    border-bottom-color: #0c1730;
}}

QTableView, QTableWidget {{
    background: #0b1428;
    alternate-background-color: #091120;
    border: 0;
    gridline-color: #182742;
    selection-background-color: #1a3357;
    selection-color: #fff8ec;
}}
QTableView::item, QTableWidget::item {{ padding: 7px 9px; border: 0; }}
QHeaderView::section {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #101c35, stop:1 #0a1427);
    color: {GOLD_SOFT};
    border: 0;
    border-bottom: 1px solid {GOLD_DIM};
    padding: 8px;
    font-size: 8pt;
    font-weight: 700;
    letter-spacing: 1.1px;
    text-transform: uppercase;
}}
QTableCornerButton::section {{ background: #0a1427; border: 0; }}

QListWidget {{
    background: #0a1327;
    border: 1px solid #202f4d;
    border-radius: 9px;
}}
QListWidget::item {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #0d1830, stop:1 #0a1327);
    border: 1px solid #1e2d4b;
    border-radius: 9px;
    padding: 9px 11px;
    margin: 3px 2px;
}}
QListWidget::item:hover {{ border-color: {GOLD_DIM}; }}
QListWidget::item:selected {{
    border-color: {GOLD_SOFT};
    background: #152a4a;
    color: #fff8ec;
}}

QPlainTextEdit {{
    background: #050b16;
    border: 0;
    color: #c9d8f5;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: 9pt;
    padding: 10px;
    selection-background-color: #1d4b7a;
}}
QTextBrowser, QTextEdit {{
    background: #050b16;
    border: 1px solid #202f4d;
    border-radius: 9px;
    color: #d5e2fb;
    padding: 10px;
    selection-background-color: #1d4b7a;
    selection-color: #fff8ec;
}}
QTreeWidget, QTreeView {{
    background: #0b1428;
    alternate-background-color: #091120;
    border: 0;
    gridline-color: #182742;
    selection-background-color: #1a3357;
    selection-color: #fff8ec;
}}
QTreeWidget::item, QTreeView::item {{ padding: 7px 8px; border: 0; }}
QTreeWidget::item:hover, QTreeView::item:hover {{ background: #10203c; }}
QMenu::item:disabled {{ color: #5c6c8a; }}

QScrollArea {{ background: transparent; border: 0; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QWidget#InspectorBody {{ background: transparent; }}
QScrollBar:vertical {{
    background: transparent; width: 10px; margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #2a3c60; border-radius: 5px; min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{ background: {GOLD_SOFT}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar:horizontal {{
    background: transparent; height: 10px; margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: #2a3c60; border-radius: 5px; min-width: 28px;
}}
QScrollBar::handle:horizontal:hover {{ background: {GOLD_SOFT}; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QSplitter::handle {{ background: transparent; width: 8px; }}
QSplitter::handle:hover {{ background: {LINE_SOFT}; }}

QStatusBar {{
    background: #070d1b;
    border-top: 1px solid {GOLD_DIM};
    color: {MUTED};
}}
QStatusBar::item {{ border: 0; }}
QProgressBar {{
    background: #0a1327;
    border: 1px solid #34425f;
    border-radius: 7px;
    height: 12px;
    text-align: center;
    color: #f6f0e4;
    font-size: 8pt;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {GLOW}, stop:0.6 #75b9e8, stop:1 {GOLD});
    border-radius: 6px;
}}

QDialog#Sheet {{ background: {BG}; }}
QGroupBox {{
    border: 1px solid #273858;
    border-top: 1px solid {GOLD_DIM};
    border-radius: 12px;
    margin-top: 16px;
    padding: 14px 12px 10px;
    font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: {GOLD};
}}
"""
