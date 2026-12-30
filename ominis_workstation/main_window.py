"""The InsightHub investigation workstation window (formerly Ominis Workstation)."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDate, QSettings, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
    QFileDialog, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy,
    QSpinBox, QSplitter, QTabWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from ominis_src import __version__ as engine_version
from ominis_src import case as case_mod

from . import __version__ as workstation_version
from . import backend, theme
from .backend import (MODE_SEARCH, MODE_STYXNET, MODE_USERNAME, MODES,
                      SCOPES, InvestigationRequest)
from .cases_ui import CaseManagerPanel
from .docs_ui import DocumentationPanel, DocumenterPanel, open_folder
from .graph import CaseGraphView, KIND_LABELS
from .widgets import (
    ActivityView, DataTable, Hairline, Inspector, MetricCard, Pill,
    ProfilesTable, ResultsTable, SectionTitle, SortItem, SIGNALS,
    profile_signal, signal_color, signal_label, signal_strength,
)

APP_VERSION = workstation_version
APP_NAME = "InsightHub"
ORG_NAME = "WinterGate"
DOCS_URL = "https://github.com/AnonCatalyst/Ominis-OSINT"
SERVICE_URL = "https://wintergate.org/styxnet/"
DISCORD_URL = "https://discord.gg/Rh2mzmMjMp"


def _asset_path(name: str) -> Path:
    """Resolve a bundled asset both from source and from a frozen exe."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / "ominis_workstation" / "assets" / name
    return Path(__file__).resolve().parent / "assets" / name


def _brand_icon_pixmap(size: int = 46) -> QPixmap:
    for name in ("icon.png", "icon.ico"):
        path = _asset_path(name)
        if not path.exists():
            continue
        pixmap = QPixmap(str(path))
        if not pixmap.isNull():
            return pixmap.scaled(
                size, size, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
    return QPixmap()


class CasePanel(QFrame):
    """Left column: everything that shapes one run."""

    settingsRequested = Signal()
    modeChanged = Signal(str)
    proxyChanged = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SidePanel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        head = SectionTitle("Case file")
        layout.addWidget(head)
        hint = QLabel("Options apply to the next run.")
        hint.setObjectName("Hint")
        layout.addWidget(hint)

        self.mode = QComboBox()
        self.mode.addItems(list(MODES))
        layout.addWidget(self._field("Mode", self.mode))

        # Web search engines
        self.engine_group = QGroupBox("Engines")
        engine_layout = QVBoxLayout(self.engine_group)
        engine_layout.setSpacing(6)
        self.engine_boxes: dict[str, QCheckBox] = {}
        for name, label in (("duckduckgo", "DuckDuckGo"),
                            ("bing", "Bing"),
                            ("serpbase", "SerpBase (API key)")):
            box = QCheckBox(label)
            box.setChecked(name in ("duckduckgo", "bing"))
            self.engine_boxes[name] = box
            engine_layout.addWidget(box)
        self.engine_note = QLabel("Scraped locally. Proxies are off by default.")
        self.engine_note.setObjectName("Hint")
        self.engine_note.setWordWrap(True)
        engine_layout.addWidget(self.engine_note)
        layout.addWidget(self.engine_group)

        self.scan_group = QGroupBox("Page inspection")
        scan_layout = QVBoxLayout(self.scan_group)
        scan_layout.setSpacing(6)
        self.scan_pages = QCheckBox("Read result pages and verify profiles")
        self.scan_pages.setChecked(True)
        self.scan_pages.setToolTip(
            "Fetch each result page and record whether its metadata, "
            "canonical URL, structured data, or visible text matches the "
            "query. This is the same evidence the username checker uses.")
        scan_layout.addWidget(self.scan_pages)
        self.scan_limit = QSpinBox()
        self.scan_limit.setRange(1, 100)
        self.scan_limit.setValue(10)
        self.scan_limit.setToolTip("How many of the top results to inspect.")
        scan_row = QHBoxLayout()
        scan_row.addWidget(QLabel("Pages to inspect"))
        scan_row.addWidget(self.scan_limit, 1)
        scan_layout.addLayout(scan_row)
        self.scan_pages.toggled.connect(self.scan_limit.setEnabled)
        layout.addWidget(self.scan_group)

        self.proxy_group = QGroupBox("Proxies (optional)")
        proxy_layout = QVBoxLayout(self.proxy_group)
        proxy_layout.setSpacing(6)
        self.proxy_toggle = QCheckBox("Route through a proxy pool")
        proxy_layout.addWidget(self.proxy_toggle)
        self.proxy_edit = QPlainTextEdit()
        self.proxy_edit.setPlaceholderText(
            "One endpoint per line, for example\n"
            "http://host:8080\n"
            "socks5://host:1080")
        self.proxy_edit.setFixedHeight(64)
        self.proxy_edit.setEnabled(False)
        proxy_layout.addWidget(self.proxy_edit)
        self.env_proxy = QCheckBox("Use system proxy environment")
        self.env_proxy.setToolTip(
            "Honour HTTP_PROXY, HTTPS_PROXY and ALL_PROXY. Off by default so "
            "a stale proxy variable cannot silently empty a run.")
        self.env_proxy.setEnabled(False)
        proxy_layout.addWidget(self.env_proxy)
        proxy_note = QLabel(
            "Off by default. Entries are used for this session only and are "
            "never written to a report or the activity log.")
        proxy_note.setObjectName("Hint")
        proxy_note.setWordWrap(True)
        proxy_layout.addWidget(proxy_note)
        self.proxy_toggle.toggled.connect(self._proxy_toggled)
        layout.addWidget(self.proxy_group)

        self.max_results = QSpinBox()
        self.max_results.setRange(1, 1000)
        self.max_results.setValue(25)
        self.max_field = self._field("Max results", self.max_results)
        layout.addWidget(self.max_field)

        self.filters_group = QGroupBox("Filters")
        filter_layout = QGridLayout(self.filters_group)
        filter_layout.setContentsMargins(10, 12, 10, 8)
        filter_layout.setSpacing(8)
        self.language = QLineEdit()
        self.language.setPlaceholderText("en")
        self.language.setMaxLength(8)
        self.country = QLineEdit()
        self.country.setPlaceholderText("US")
        self.country.setMaxLength(8)
        filter_layout.addWidget(QLabel("Language"), 0, 0)
        filter_layout.addWidget(self.language, 0, 1)
        filter_layout.addWidget(QLabel("Country"), 1, 0)
        filter_layout.addWidget(self.country, 1, 1)
        self.date_toggle = QCheckBox("Date range")
        self.since = QDateEdit(QDate.currentDate().addMonths(-6))
        self.until = QDateEdit(QDate.currentDate())
        for widget in (self.since, self.until):
            widget.setCalendarPopup(True)
            widget.setDisplayFormat("yyyy-MM-dd")
            widget.setEnabled(False)
        self.date_toggle.toggled.connect(self.since.setEnabled)
        self.date_toggle.toggled.connect(self.until.setEnabled)
        filter_layout.addWidget(self.date_toggle, 2, 0, 1, 2)
        filter_layout.addWidget(QLabel("From"), 3, 0)
        filter_layout.addWidget(self.since, 3, 1)
        filter_layout.addWidget(QLabel("To"), 4, 0)
        filter_layout.addWidget(self.until, 4, 1)
        layout.addWidget(self.filters_group)

        # Username options
        self.username_group = QGroupBox("Username check")
        username_layout = QVBoxLayout(self.username_group)
        username_layout.setSpacing(6)
        self.include_all = QCheckBox("Include every checked URL in the report")
        self.include_all.setChecked(True)
        username_layout.addWidget(self.include_all)
        self.username_reliable = QCheckBox(
            "Reliable curated sources only (faster)")
        self.username_reliable.setChecked(False)
        self.username_reliable.setToolTip(
            "Check only the curated reliable platform set instead of the "
            "full 12,500 source catalog.")
        username_layout.addWidget(self.username_reliable)
        self.username_platforms = QLineEdit()
        self.username_platforms.setPlaceholderText("e.g. github, x.com")
        self.username_platforms.setToolTip(
            "Optional comma-separated platform names or hosts to check.")
        username_layout.addWidget(
            self._field("Platform filter", self.username_platforms))
        self.username_categories = QLineEdit()
        self.username_categories.setPlaceholderText("e.g. dev, social")
        self.username_categories.setToolTip(
            "Optional comma-separated catalog categories to check.")
        username_layout.addWidget(
            self._field("Category filter", self.username_categories))
        self.username_max_pages = QSpinBox()
        self.username_max_pages.setRange(1, 50)
        self.username_max_pages.setValue(10)
        self.username_max_pages.setToolTip(
            "How many deduplicated live-search result pages to inspect.")
        username_layout.addWidget(
            self._field("Live pages to inspect", self.username_max_pages))
        self.concurrency = QSpinBox()
        self.concurrency.setRange(1, 64)
        self.concurrency.setValue(32)
        concurrency_row = QHBoxLayout()
        concurrency_row.addWidget(QLabel("Parallel checks"))
        concurrency_row.addWidget(self.concurrency, 1)
        username_layout.addLayout(concurrency_row)
        layout.addWidget(self.username_group)

        # StyxNet options
        self.styxnet_group = QGroupBox("StyxNet")
        styx_layout = QVBoxLayout(self.styxnet_group)
        styx_layout.setSpacing(6)
        self.styxnet_engines = QSpinBox()
        self.styxnet_engines.setRange(1, 200)
        self.styxnet_engines.setValue(35)
        styx_layout.addWidget(self._field("Engine cap", self.styxnet_engines))
        styx_layout.addWidget(QLabel("Scopes"))
        self.scope_boxes: dict[str, QCheckBox] = {}
        for scope in ("surface", "onion", "deep"):
            box = QCheckBox(scope.title())
            box.setChecked(True)
            self.scope_boxes[scope] = box
            styx_layout.addWidget(box)
        key_row = QHBoxLayout()
        self.key_status = Pill("No key saved")
        key_row.addWidget(self.key_status)
        key_row.addStretch(1)
        key_button = QPushButton("Configure")
        key_button.clicked.connect(self.settingsRequested)
        key_row.addWidget(key_button)
        styx_layout.addLayout(key_row)
        note = QLabel(f"Access is free. Request it in the WinterGate Discord: "
                      f"<a href='{DISCORD_URL}'>discord.gg/Rh2mzmMjMp</a>")
        note.setOpenExternalLinks(True)
        note.setWordWrap(True)
        note.setObjectName("Hint")
        styx_layout.addWidget(note)
        layout.addWidget(self.styxnet_group)

        output = QGroupBox("Report")
        output_layout = QVBoxLayout(output)
        output_layout.setSpacing(6)
        self.out_dir = QLineEdit()
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse)
        dir_row = QHBoxLayout()
        dir_row.addWidget(self.out_dir, 1)
        dir_row.addWidget(browse)
        output_layout.addLayout(dir_row)
        self.save_report = QCheckBox("Save report files")
        self.save_report.setChecked(True)
        self.save_report.setToolTip(
            "Uncheck to keep results in the window only. No files are written "
            "and no report folder is created.")
        output_layout.addWidget(self.save_report)
        output_layout.addWidget(QLabel("Formats"))
        format_row = QGridLayout()
        self.format_boxes: dict[str, QCheckBox] = {}
        for index, name in enumerate(("txt", "json", "md", "csv")):
            box = QCheckBox(name.upper())
            box.setChecked(name in ("txt", "json", "md"))
            self.format_boxes[name] = box
            format_row.addWidget(box, index // 2, index % 2)
        output_layout.addLayout(format_row)
        self.save_report.toggled.connect(self._report_toggled)
        layout.addWidget(output)

        layout.addStretch(1)

        self.mode.currentTextChanged.connect(self._mode_changed)
        self._mode_changed(self.mode.currentText())

    def _field(self, label: str, widget: QWidget) -> QWidget:
        wrapper = QWidget()
        box = QVBoxLayout(wrapper)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        name = QLabel(label)
        name.setObjectName("Hint")
        box.addWidget(name)
        box.addWidget(widget)
        return wrapper

    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Choose a report folder", self.out_dir.text())
        if folder:
            self.out_dir.setText(folder)

    def _mode_changed(self, mode: str) -> None:
        is_username = mode == MODE_USERNAME
        is_styxnet = mode == MODE_STYXNET
        self.engine_group.setVisible(not is_username and not is_styxnet)
        self.scan_group.setVisible(not is_username)
        self.max_field.setVisible(not is_username)
        self.max_results.setEnabled(not is_username)
        self.filters_group.setVisible(not is_username)
        self.username_group.setVisible(is_username)
        self.styxnet_group.setVisible(is_styxnet)
        self.date_toggle.setEnabled(not is_username)
        for widget in (self.since, self.until):
            widget.setEnabled(not is_username and self.date_toggle.isChecked())
        if is_username:
            self.engine_note.setText(
                "Identity verification: 12,500 platform sources plus live "
                "search and page-evidence inspection.")
        elif is_styxnet:
            self.engine_note.setText("One request to the WinterGate pool.")
        else:
            self.engine_note.setText("Scraped locally. Proxies are off by default.")
        self.modeChanged.emit(mode)

    def selected_engines(self) -> tuple[str, ...]:
        return tuple(name for name, box in self.engine_boxes.items()
                     if box.isChecked())

    def selected_formats(self) -> tuple[str, ...]:
        if not self.save_report.isChecked():
            return ()
        return tuple(name for name, box in self.format_boxes.items()
                     if box.isChecked())

    def selected_proxies(self) -> tuple[str, ...]:
        if not self.proxy_toggle.isChecked():
            return ()
        entries: list[str] = []
        for line in self.proxy_edit.toPlainText().splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                entries.append(line)
        return tuple(dict.fromkeys(entries))

    def _proxy_toggled(self, enabled: bool) -> None:
        self.proxy_edit.setEnabled(enabled)
        self.env_proxy.setEnabled(enabled)
        self.proxyChanged.emit()

    def _report_toggled(self, enabled: bool) -> None:
        for box in self.format_boxes.values():
            box.setEnabled(enabled)
        self.out_dir.setEnabled(enabled)

    def selected_scopes(self) -> tuple[str, ...]:
        return tuple(name for name, box in self.scope_boxes.items()
                     if box.isChecked())

    def set_key_status(self, text: str, ok: bool) -> None:
        self.key_status.setText(text)
        self.key_status.set_kind("good" if ok else "")

    def set_running(self, running: bool) -> None:
        self.setEnabled(not running)

    def load_values(self, settings: QSettings) -> None:
        mode = settings.value("run/mode", MODE_SEARCH, type=str)
        index = self.mode.findText(mode)
        if index >= 0:
            self.mode.setCurrentIndex(index)
        self.max_results.setValue(settings.value("run/max_results", 25, type=int))
        self.language.setText(settings.value("run/language", "", type=str))
        self.country.setText(settings.value("run/country", "", type=str))
        saved_dir = settings.value("run/out_dir", "", type=str)
        self.out_dir.setText(saved_dir or str(_default_cases_dir()))
        self.out_dir.setCursorPosition(0)
        saved = settings.value("run/engines", "duckduckgo,bing", type=str).split(",")
        for name, box in self.engine_boxes.items():
            box.setChecked(name in saved)
        self.include_all.setChecked(
            settings.value("run/include_all", True, type=bool))
        self.username_reliable.setChecked(
            settings.value("run/username_reliable_only", False, type=bool))
        self.username_platforms.setText(
            settings.value("run/username_platforms", "", type=str))
        self.username_categories.setText(
            settings.value("run/username_categories", "", type=str))
        self.username_max_pages.setValue(
            settings.value("run/username_max_pages", 10, type=int))
        self.scan_pages.setChecked(
            settings.value("run/scan_pages", True, type=bool))
        self.scan_limit.setValue(
            settings.value("run/scan_limit", 10, type=int))
        self.save_report.setChecked(
            settings.value("run/save_report", True, type=bool))
        self._report_toggled(self.save_report.isChecked())
        self.concurrency.setValue(
            settings.value("run/concurrency", 32, type=int))
        self.styxnet_engines.setValue(
            settings.value("run/styxnet_engines", 35, type=int))
        scopes = settings.value("run/scopes", "surface,onion,deep",
                                type=str).split(",")
        for name, box in self.scope_boxes.items():
            box.setChecked(name in scopes)

    def save_values(self, settings: QSettings) -> None:
        settings.setValue("run/mode", self.mode.currentText())
        settings.setValue("run/max_results", self.max_results.value())
        settings.setValue("run/language", self.language.text().strip())
        settings.setValue("run/country", self.country.text().strip())
        settings.setValue("run/out_dir", self.out_dir.text().strip())
        settings.setValue("run/engines", ",".join(self.selected_engines()))
        settings.setValue("run/include_all", self.include_all.isChecked())
        settings.setValue("run/username_reliable_only", self.username_reliable.isChecked())
        settings.setValue("run/username_platforms", self.username_platforms.text().strip())
        settings.setValue("run/username_categories", self.username_categories.text().strip())
        settings.setValue("run/username_max_pages", self.username_max_pages.value())
        settings.setValue("run/scan_pages", self.scan_pages.isChecked())
        settings.setValue("run/scan_limit", self.scan_limit.value())
        settings.setValue("run/save_report", self.save_report.isChecked())
        settings.setValue("run/concurrency", self.concurrency.value())
        settings.setValue("run/styxnet_engines", self.styxnet_engines.value())
        settings.setValue("run/scopes", ",".join(self.selected_scopes()))


def _default_cases_dir() -> Path:
    documents = Path.home() / "Documents"
    return documents / "InsightHub Cases"


class OverviewPage(QWidget):
    resultActivated = Signal(dict)
    profileActivated = Signal(dict)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        head = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.title = QLabel("Ready for a new case")
        self.title.setObjectName("PageTitle")
        self.subtitle = QLabel("Enter a target above and choose a mode.")
        self.subtitle.setObjectName("Hint")
        self.subtitle.setWordWrap(True)
        titles.addWidget(self.title)
        titles.addWidget(self.subtitle)
        head.addLayout(titles, 1)
        self.mode_pill = Pill("idle")
        head.addWidget(self.mode_pill, 0, Qt.AlignTop)
        layout.addLayout(head)

        metrics = QHBoxLayout()
        metrics.setSpacing(10)
        self.card_a = MetricCard("Results")
        self.card_b = MetricCard("Profiles", accent=theme.GLOW)
        self.card_c = MetricCard("Engines", accent=theme.EMBER)
        self.card_d = MetricCard("Elapsed", "0 ms", accent=theme.VIOLET)
        for card in (self.card_a, self.card_b, self.card_c, self.card_d):
            metrics.addWidget(card)
        layout.addLayout(metrics)

        self.mentions = QLabel("")
        self.mentions.setObjectName("Hint")
        self.mentions.setWordWrap(True)
        layout.addWidget(self.mentions)

        self.detections = QLabel("")
        self.detections.setObjectName("Hint")
        self.detections.setWordWrap(True)
        self.detections.setTextFormat(Qt.RichText)
        layout.addWidget(self.detections)

        leads_head = QHBoxLayout()
        leads_head.addWidget(SectionTitle("Top leads"))
        leads_head.addStretch(1)
        self.leads_note = QLabel("")
        self.leads_note.setObjectName("Hint")
        leads_head.addWidget(self.leads_note)
        layout.addLayout(leads_head)

        self.leads = QListWidget()
        self.leads.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.leads.itemActivated.connect(self._lead_chosen)
        self.leads.itemClicked.connect(self._lead_chosen)
        self.leads.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.leads.customContextMenuRequested.connect(self._lead_menu)
        layout.addWidget(self.leads, 1)

        self.hint = QLabel(
            "Reports are written automatically when a run finishes. "
            "Select any row to inspect it, or double-click to open the link. "
            "Marks: ◆ detected profile · ✓ confirmed match · ✗ request error.")
        self.hint.setObjectName("Hint")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        self._payload: dict[str, Any] | None = None

    def reset(self) -> None:
        self._payload = None
        self.title.setText("Running...")
        self.subtitle.setText("The engine is working. Activity streams in the log.")
        self.mode_pill.setText("running")
        self.mode_pill.set_kind("warn")
        self.card_a.set_value("-")
        self.card_b.set_value("-")
        self.card_c.set_value("-")
        self.card_d.set_value("-")
        self.mentions.setText("")
        self.detections.setText("")
        self.leads.clear()
        self.leads_note.setText("")

    def clear(self) -> None:
        self._payload = None
        self.title.setText("Ready for a new case")
        self.subtitle.setText("Enter a target above and choose a mode.")
        self.mode_pill.setText("idle")
        self.mode_pill.set_kind("")
        self.card_a.label.setText("Results")
        self.card_b.label.setText("Profiles")
        self.card_c.label.setText("Engines")
        self.card_a.set_value("0")
        self.card_b.set_value("0")
        self.card_c.set_value("0")
        self.card_d.set_value("0 ms")
        self.mentions.setText("")
        self.detections.setText("")
        self.leads.clear()
        self.leads_note.setText("")

    def load(self, payload: dict[str, Any]) -> None:
        self._payload = payload
        mode = payload.get("mode") or MODE_SEARCH
        target = payload.get("target") or ""
        summary = payload.get("summary") or {}
        elapsed = int(payload.get("elapsed_ms") or 0)
        self.title.setText(target)
        self.mode_pill.setText(str(mode).lower())
        self.mode_pill.set_kind("good" if mode != MODE_STYXNET else "warn")

        if mode == MODE_USERNAME:
            self.card_a.label.setText("Checked")
            self.card_b.label.setText("Matches")
            self.card_c.label.setText("Errors")
            self.card_a.set_value(summary.get("checked", 0))
            self.card_b.set_value(summary.get("found", 0))
            self.card_c.set_value(summary.get("errors", 0))
            pages = summary.get("pages_fetched", 0)
            raw_results = summary.get("raw_results", 0)
            dedup_results = summary.get("deduplicated_results", 0)
            self.subtitle.setText(
                f"{summary.get('found', 0)} matched profile(s) across "
                f"{summary.get('checked', 0)} checked source(s) · "
                f"{pages} live page(s) inspected from {raw_results} raw / "
                f"{dedup_results} deduplicated result(s).")
            self.mentions.setText("")
        else:
            self.card_a.label.setText("Results")
            self.card_b.label.setText("Profiles")
            self.card_c.label.setText("Engines")
            self.card_a.set_value(summary.get("results", 0))
            self.card_b.set_value(summary.get("profiles", 0))
            engines = summary.get("engines") or []
            meta = summary.get("styxnet_meta") or {}
            if mode == MODE_STYXNET and meta.get("engines"):
                self.card_c.set_value(meta.get("engines"))
            else:
                self.card_c.set_value(len(engines) if engines else 0)
            mentions = summary.get("mentions") or {}
            if mentions:
                parts = [f"<b>{_esc(k)}</b> &times;{_esc(v)}"
                         for k, v in mentions.items()]
                self.mentions.setText("Mentions: " + " &nbsp; ".join(parts))
            else:
                self.mentions.setText("No mention counts were produced.")
            if mode == MODE_STYXNET:
                engines = meta.get("engines")
                note = f" · {engines} engines pooled" if engines else ""
                self.subtitle.setText(
                    f"StyxNet returned {summary.get('results', 0)} organic "
                    f"result(s) and {summary.get('profiles', 0)} candidate "
                    f"profile(s)" + note + ".")
            else:
                self.subtitle.setText(
                    f"{summary.get('results', 0)} results from "
                    f"{', '.join(engines) or 'no engines'}.")
        self.card_d.set_value(f"{elapsed} ms")
        self.detections.setText(self._detection_summary(payload))

        self.leads.clear()
        leads: list[tuple[str, dict[str, Any], str]] = []
        if mode == MODE_USERNAME:
            for profile in payload.get("profiles", [])[:8]:
                leads.append(("profile", profile,
                              f"{profile.get('platform') or 'Unknown'}  ·  "
                              f"{profile.get('confidence', 0)}%  ·  "
                              f"{signal_label(profile_signal(profile))}"))
        else:
            for record in payload.get("results", [])[:6]:
                leads.append(("result", record,
                              f"{record.get('title') or record.get('url')}"))
            for profile in payload.get("profiles", [])[:4]:
                leads.append(("profile", profile,
                              f"{profile.get('platform') or 'Unknown'}  ·  "
                              f"{profile.get('confidence', 0)}%  ·  "
                              f"{signal_label(profile_signal(profile))}"))
        for kind, data, label in leads:
            item = QListWidgetItem(_ellipsis(label, 110))
            item.setData(Qt.UserRole, kind)
            item.setData(Qt.UserRole + 1, data)
            self.leads.addItem(item)
        if not leads:
            item = QListWidgetItem("No leads in this run.")
            item.setFlags(Qt.NoItemFlags)
            self.leads.addItem(item)
        written = payload.get("paths") or {}
        if written:
            self.leads_note.setText(
                f"{len(written)} report file(s) written")
        else:
            self.leads_note.setText("")

    def _detection_summary(self, payload: dict[str, Any]) -> str:
        profiles = payload.get("profiles") or []
        results = payload.get("results") or []
        mode = payload.get("mode")
        chunks: list[str] = []
        if profiles:
            counts: dict[str, int] = {}
            for profile in profiles:
                key = profile_signal(profile)
                counts[key] = counts.get(key, 0) + 1
            rank = {"strong": 4, "medium": 3, "candidate": 2,
                    "error": 1, "none": 0}
            order = sorted(counts, key=lambda key: (
                -rank.get(signal_strength(key), 0), signal_label(key)))
            parts = [
                f"<span style='color:{signal_color(key)}'>"
                f"<b>{_esc(signal_label(key))}</b> &times;{counts[key]}</span>"
                for key in order
            ]
            chunks.append(
                f"{len(profiles)} profile lead"
                f"{'s' if len(profiles) != 1 else ''}: "
                + " &nbsp;&middot;&nbsp; ".join(parts))
        if mode != MODE_USERNAME and profiles and results:
            known = {str(profile.get("profile_url") or "").rstrip("/").casefold()
                     for profile in profiles}
            hits = sum(
                1 for record in results
                if str(record.get("url") or "").rstrip("/").casefold() in known)
            if hits:
                chunks.append(
                    f"{hits} of {len(results)} results resolve to a detected profile")
        if not chunks:
            return ""
        return "Detection: " + " &nbsp;|&nbsp; ".join(chunks)

    def _lead_chosen(self, item: QListWidgetItem) -> None:
        kind = item.data(Qt.UserRole)
        data = item.data(Qt.UserRole + 1)
        if not isinstance(data, dict):
            return
        if kind == "profile":
            self.profileActivated.emit(data)
        else:
            self.resultActivated.emit(data)

    def _lead_menu(self, pos) -> None:
        item = self.leads.itemAt(pos)
        if item is None or item.data(Qt.UserRole + 1) is None:
            return
        self.leads.setCurrentItem(item)
        menu = QMenu(self)
        inspect = menu.addAction("Inspect in panel")
        copy_text = menu.addAction("Copy lead text")
        chosen = menu.exec(self.leads.viewport().mapToGlobal(pos))
        if chosen is inspect:
            self._lead_chosen(item)
        elif chosen is copy_text and QApplication.clipboard() is not None:
            QApplication.clipboard().setText(item.text())


def _esc(value: object) -> str:
    import html

    return html.escape(str(value or ""))


def _ellipsis(text: str, limit: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _profiles_from_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Return profile rows from any report shape (profiles, hits or results).

    Some imported/older payloads carry matched hits or platform-tagged results
    without a separate ``profiles`` list; deriving rows keeps the Profiles tab
    useful instead of showing an empty table.
    """
    profiles = [dict(item) for item in (payload.get("profiles") or [])
                if isinstance(item, dict)]
    if profiles:
        return profiles
    seen: set[tuple[str, str]] = set()
    for hit in payload.get("hits") or []:
        if not isinstance(hit, dict):
            continue
        url = str(hit.get("url") or hit.get("profile_url") or "")
        if not url:
            continue
        matched = bool(hit.get("matched") or hit.get("match")
                       or hit.get("signal") not in (None, "", "checked", "error"))
        if not matched:
            continue
        key = (str(hit.get("platform") or "").casefold(),
               url.rstrip("/").casefold())
        if key in seen:
            continue
        seen.add(key)
        signal = str(hit.get("match") or hit.get("signal") or "")
        profiles.append({
            "platform": hit.get("platform") or "Unknown",
            "category": hit.get("category") or "",
            "profile_url": url,
            "url": url,
            "handle": hit.get("handle") or "",
            "confidence": hit.get("confidence") or 0,
            "source": signal,
            "match": signal,
            "signal": signal,
            "detail": hit.get("detail") or "",
            "status": hit.get("status") or 0,
            "title": hit.get("display_name") or hit.get("title") or "",
            "display_name": hit.get("display_name") or "",
            "verified": bool(hit.get("matched")),
            "matched": bool(hit.get("matched")),
        })
    if profiles:
        return profiles
    for record in payload.get("results") or []:
        if not isinstance(record, dict):
            continue
        platform = str(record.get("platform")
                       or record.get("profile_platform") or "")
        url = str(record.get("url") or "")
        if not platform or not url:
            continue
        key = ("", url.rstrip("/").casefold())
        if key in seen:
            continue
        seen.add(key)
        signal = str(record.get("signal") or "url")
        profiles.append({
            "platform": platform,
            "category": record.get("category") or "",
            "profile_url": url,
            "url": url,
            "handle": record.get("handle") or "",
            "confidence": record.get("confidence") or 0,
            "source": signal,
            "match": signal,
            "signal": signal,
            "detail": record.get("detail") or "",
            "status": record.get("status") or 0,
            "title": record.get("title") or "",
            "verified": bool(record.get("matched")),
            "matched": bool(record.get("matched")),
        })
    return profiles


class SettingsDialog(QDialog):
    """Card-based settings dialog: output, cases, StyxNet, updates, documents."""

    def __init__(self, parent: QWidget | None = None, *, settings=None,
                 auto_check: bool = True, documents_folder: str = "",
                 styxnet_endpoint: str = "", styxnet_engines: int = 35,
                 styxnet_scopes: tuple[str, ...] = SCOPES,
                 auto_add: bool = False, out_dir: str = "") -> None:
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("InsightHub settings")
        self.setObjectName("Sheet")
        self.setMinimumSize(700, 720)
        self.resize(760, 780)
        self.check_now_requested = False
        self.out_dir_value = str(out_dir or self._get("run/out_dir", str(_default_cases_dir())))
        self.auto_add_value = bool(auto_add)
        self.auto_check_value = bool(auto_check)
        self.documents_folder_value = str(documents_folder or "")
        self.styxnet_endpoint_value = str(styxnet_endpoint or "")
        self.styxnet_engines_value = int(styxnet_engines)
        self.styxnet_scopes_value = tuple(styxnet_scopes)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 16)
        outer.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        eyebrow = QLabel("SETTINGS")
        eyebrow.setObjectName("Eyebrow")
        titles.addWidget(eyebrow)
        title = QLabel("Settings")
        title.setObjectName("PageTitle")
        titles.addWidget(title)
        head.addLayout(titles, 1)
        close_top = QPushButton("Cancel")
        close_top.clicked.connect(self.reject)
        head.addWidget(close_top, 0, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(head)
        subtitle = QLabel(
            "Preferences apply to the next run and are saved per user on this "
            "machine. StyxNet is optional; saved keys are never displayed again.")
        subtitle.setObjectName("Hint")
        subtitle.setWordWrap(True)
        outer.addWidget(subtitle)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 6, 0)
        body.setSpacing(10)

        def make_card(title_text: str, hint_text: str = "") -> tuple[QFrame, QVBoxLayout]:
            card = QFrame()
            card.setObjectName("Card")
            layout = QVBoxLayout(card)
            layout.setContentsMargins(14, 12, 14, 12)
            layout.setSpacing(8)
            layout.addWidget(SectionTitle(title_text))
            if hint_text:
                hint = QLabel(hint_text)
                hint.setObjectName("Hint")
                hint.setWordWrap(True)
                layout.addWidget(hint)
            return card, layout

        # --- Output & cases ------------------------------------------------
        card, layout = make_card(
            "OUTPUT & CASES",
            "Where reports are written and how completed runs interact with local cases.")
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        grid.addWidget(QLabel("Report folder"), 0, 0)
        self.out_dir_edit = QLineEdit(self.out_dir_value)
        self.out_dir_edit.setPlaceholderText("Folder for report files")
        grid.addWidget(self.out_dir_edit, 0, 1)
        out_browse = QPushButton("Browse...")
        out_browse.clicked.connect(self._browse_out_dir)
        grid.addWidget(out_browse, 0, 2)
        layout.addLayout(grid)
        self.auto_add_box = QCheckBox("Auto-create case for completed runs (off by default)")
        self.auto_add_box.setChecked(self.auto_add_value)
        self.auto_add_box.setToolTip(
            "Off by default. When on, each completed run is added to the active "
            "case, or a new case named after the target is created automatically.")
        layout.addWidget(self.auto_add_box)
        body.addWidget(card)

        # --- StyxNet --------------------------------------------------------
        card, layout = make_card(
            "STYXNET (OPTIONAL)",
            "Access is free right now but needs a key. Request one in the WinterGate Discord; keys are issued by hand.")
        link = QLabel(f"<a href='{DISCORD_URL}'>{DISCORD_URL}</a>")
        link.setOpenExternalLinks(True)
        layout.addWidget(link)
        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        self.status = QLabel(backend.key_status())
        self.status.setObjectName("Mono")
        key_row.addWidget(self.status, 1)
        save_key = QPushButton("Save key")
        save_key.setObjectName("Primary")
        save_key.clicked.connect(self._save)
        clear_key = QPushButton("Remove saved key")
        clear_key.setObjectName("Danger")
        clear_key.clicked.connect(self._clear)
        key_row.addWidget(save_key)
        key_row.addWidget(clear_key)
        layout.addLayout(key_row)
        self.key_input = QLineEdit()
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_input.setPlaceholderText("sgn_... or 64-character WIC Account key")
        layout.addWidget(self.key_input)
        key_note = QLabel(
            "InsightHub reads STYXNET_ACCESS_KEY or OMINIS_STYXNET_KEY if either "
            "is set, otherwise it uses the key file under ~/.config/ominis. It "
            "writes only that key file.")
        key_note.setObjectName("Hint")
        key_note.setWordWrap(True)
        layout.addWidget(key_note)
        layout.addWidget(Hairline())
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        grid.addWidget(QLabel("Custom endpoint"), 0, 0)
        self.endpoint_edit = QLineEdit(self.styxnet_endpoint_value)
        self.endpoint_edit.setPlaceholderText(backend.styxnet.DEFAULT_ENDPOINT)
        self.endpoint_edit.setToolTip(
            "Leave empty to use the built-in StyxNet endpoint. "
            f"Default: {backend.styxnet.DEFAULT_ENDPOINT}")
        grid.addWidget(self.endpoint_edit, 0, 1, 1, 2)
        grid.addWidget(QLabel("Engines per search"), 1, 0)
        self.engines_spin = QSpinBox()
        self.engines_spin.setRange(1, int(backend.styxnet.MAX_ENGINES))
        self.engines_spin.setValue(max(1, min(int(self.styxnet_engines_value),
                                               int(backend.styxnet.MAX_ENGINES))))
        grid.addWidget(self.engines_spin, 1, 1)
        grid.addWidget(QLabel("Scopes"), 2, 0)
        scope_row = QHBoxLayout()
        scope_row.setSpacing(12)
        self.scope_boxes: dict[str, QCheckBox] = {}
        for name in SCOPES:
            box = QCheckBox(name)
            box.setChecked(name in self.styxnet_scopes_value)
            self.scope_boxes[name] = box
            scope_row.addWidget(box)
        scope_row.addStretch(1)
        grid.addLayout(scope_row, 2, 1, 1, 2)
        layout.addLayout(grid)
        body.addWidget(card)

        # --- Updates --------------------------------------------------------
        card, layout = make_card(
            "UPDATES",
            "InsightHub can quietly check GitHub for a newer InsightHub release after launch. "
            "Updates are always verified and you choose when to restart.")
        self.auto_check_box = QCheckBox("Check for updates quietly after launch")
        self.auto_check_box.setChecked(self.auto_check_value)
        layout.addWidget(self.auto_check_box)
        update_row = QHBoxLayout()
        update_row.setSpacing(8)
        check_now = QPushButton("Check for updates now")
        check_now.clicked.connect(self._check_now)
        docs_btn = QPushButton("Open online documentation")
        docs_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(DOCS_URL)))
        update_row.addWidget(check_now)
        update_row.addWidget(docs_btn)
        update_row.addStretch(1)
        layout.addLayout(update_row)
        body.addWidget(card)

        # --- Documents ------------------------------------------------------
        card, layout = make_card(
            "DOCUMENTS",
            "Default folder for the Document Archive, the Documenter and document bundles.")
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        grid.addWidget(QLabel("Documents folder"), 0, 0)
        self.docs_edit = QLineEdit(self.documents_folder_value)
        self.docs_edit.setPlaceholderText(str(_default_cases_dir().parent / "InsightHub Documents"))
        grid.addWidget(self.docs_edit, 0, 1)
        docs_browse = QPushButton("Browse...")
        docs_browse.clicked.connect(self._browse_docs_dir)
        grid.addWidget(docs_browse, 0, 2)
        layout.addLayout(grid)
        body.addWidget(card)

        # --- Desktop --------------------------------------------------------
        card, layout = make_card(
            "DESKTOP",
            "The installer creates a Desktop shortcut. For the portable build, "
            "or after moving the folder, create the shortcuts here.")
        shortcut = QPushButton("Create Desktop and Start menu shortcuts")
        shortcut.clicked.connect(self._install_shortcut)
        layout.addWidget(shortcut, 0, Qt.AlignmentFlag.AlignLeft)
        body.addWidget(card)
        body.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.save_btn = QPushButton("Save settings")
        self.save_btn.setObjectName("Primary")
        self.save_btn.clicked.connect(self._save_and_accept)
        footer.addWidget(self.save_btn)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)
        footer.addStretch(1)
        links = QHBoxLayout()
        links.setSpacing(8)
        service = QPushButton("Open the StyxNet page")
        service.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(SERVICE_URL)))
        repo = QPushButton("Project documentation")
        repo.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(DOCS_URL)))
        links.addWidget(service)
        links.addWidget(repo)
        footer.addLayout(links)
        outer.addLayout(footer)

    def _get(self, key: str, default: str) -> str:
        if self.settings is None:
            return default
        try:
            value = self.settings.value(key, default, type=str)
        except TypeError:
            value = self.settings.value(key, default)
        return str(value) if value not in (None, "") else default

    def _browse_out_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Choose report folder", self.out_dir_edit.text().strip())
        if chosen:
            self.out_dir_edit.setText(chosen)

    def _browse_docs_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Choose documents folder", self.docs_edit.text().strip())
        if chosen:
            self.docs_edit.setText(chosen)

    def _refresh(self) -> None:
        self.status.setText(backend.key_status())

    def _install_shortcut(self) -> None:
        try:
            created = backend.create_shortcuts()
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Shortcut not created", str(exc))
            return
        QMessageBox.information(
            self, "Shortcut created",
            "Created:\n" + "\n".join(str(path) for path in created))

    def _save(self) -> None:
        try:
            backend.save_key(self.key_input.text())
        except ValueError as exc:
            QMessageBox.warning(self, "Key not saved", str(exc))
            return
        self.key_input.clear()
        self._refresh()
        QMessageBox.information(self, "Key saved",
                                "The StyxNet key is saved for this account.")

    def _clear(self) -> None:
        if backend.clear_key():
            self._refresh()
            QMessageBox.information(self, "Key removed",
                                    "The saved StyxNet key was deleted.")

    def _collect(self) -> None:
        self.out_dir_value = self.out_dir_edit.text().strip() or str(_default_cases_dir())
        self.auto_add_value = self.auto_add_box.isChecked()
        self.auto_check_value = self.auto_check_box.isChecked()
        self.documents_folder_value = self.docs_edit.text().strip()
        self.styxnet_endpoint_value = self.endpoint_edit.text().strip()
        self.styxnet_engines_value = int(self.engines_spin.value())
        self.styxnet_scopes_value = tuple(
            name for name, box in self.scope_boxes.items() if box.isChecked())

    def _check_now(self) -> None:
        self._collect()
        self.check_now_requested = True
        self._save_to_settings()
        self.accept()

    def _save_to_settings(self) -> None:
        if self.settings is None:
            return
        self.settings.setValue("run/out_dir", self.out_dir_value)
        self.settings.setValue("cases/auto_add", bool(self.auto_add_value))
        self.settings.setValue("updates/auto_check", bool(self.auto_check_value))
        self.settings.setValue("styxnet/endpoint", self.styxnet_endpoint_value)
        self.settings.setValue("run/styxnet_engines", int(self.styxnet_engines_value))
        self.settings.setValue("run/scopes", ",".join(self.styxnet_scopes_value))
        if self.documents_folder_value:
            self.settings.setValue("documents/folder", self.documents_folder_value)

    def _save_and_accept(self) -> None:
        self._collect()
        self._save_to_settings()
        self.accept()


class DoctorDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Environment check")
        self.setObjectName("Sheet")
        self.setMinimumSize(620, 560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        eyebrow = QLabel("DIAGNOSTICS")
        eyebrow.setObjectName("Eyebrow")
        layout.addWidget(eyebrow)
        title = QLabel("Environment check")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        self.note = QLabel("Running checks...")
        self.note.setObjectName("Hint")
        layout.addWidget(self.note)

        self.table = DataTable(["Check", "State", "Detail"], {0: 190, 1: 90})
        self.table.allow_sorting = False
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.reject)
        layout.addWidget(close)

        self.worker = backend.DoctorWorker(self)
        self.worker.finished.connect(self._loaded)
        self.worker.start()

    def _loaded(self, checks: list[dict[str, Any]]) -> None:
        # Failures first: the operator should not have to scroll to find the
        # one line that needs action.
        ordered = sorted(checks, key=lambda check: bool(check.get("ok")))
        rows = []
        failed: list[str] = []
        for check in ordered:
            ok = bool(check.get("ok"))
            if not ok:
                failed.append(str(check.get("label") or "check"))
            state = SortItem("PASS" if ok else "FAIL")
            state.setForeground(QColor(theme.GREEN if ok else theme.RED))
            rows.append([
                SortItem(check.get("label") or ""),
                state,
                SortItem(check.get("detail") or ""),
            ])
        self.table.fill(rows)
        if not failed:
            self.note.setText("All checks passed.")
        else:
            self.note.setText(
                f"{len(failed)} check(s) need attention: " + ", ".join(failed))


class SignalsDialog(QDialog):
    """Reference for every detection label used in the tables."""

    ORDER = ("metadata", "canonical", "redirect", "structured", "body",
             "url", "registry", "styxnet", "checked", "error")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Detection signals")
        self.setObjectName("Sheet")
        self.setMinimumSize(780, 620)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 16)
        layout.setSpacing(10)
        eyebrow = QLabel("REFERENCE")
        eyebrow.setObjectName("Eyebrow")
        layout.addWidget(eyebrow)
        title = QLabel("Detection signals")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        intro = QLabel(
            "Every profile row records how it was found. Strong signals come "
            "from the page itself; the URL pattern is a lead until the page "
            "is opened. Hover any signal, or select a row, to see the same "
            "explanation in the inspector.")
        intro.setObjectName("Hint")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        table = DataTable(["Signal", "Strength", "What it means"],
                          {0: 170, 1: 95})
        table.allow_sorting = False
        table.horizontalHeader().setStretchLastSection(True)
        rows = []
        for key in self.ORDER:
            entry = SIGNALS[key]
            label = SortItem(entry["label"])
            label.setForeground(QColor(entry["color"]))
            label.setToolTip(entry["note"])
            strength = SortItem(entry["strength"].title())
            strength.setForeground(QColor(
                theme.RED if entry["strength"] == "error"
                else theme.EMBER if entry["strength"] == "candidate"
                else theme.GREEN if entry["strength"] == "strong"
                else theme.MUTED))
            note = SortItem(entry["note"])
            note.setToolTip(entry["note"])
            rows.append([label, strength, note])
        table.fill(rows)
        layout.addWidget(table, 1)

        marks = QLabel(
            "Marks: ✓ confirmed match · ✗ request error · · checked miss · "
            "◆ detected profile. Rows are tinted by signal strength; a checked "
            "miss stays neutral.")
        marks.setObjectName("Hint")
        marks.setWordWrap(True)
        layout.addWidget(marks)

        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.reject)
        layout.addWidget(close)


class AboutDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        self.setObjectName("Sheet")
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(10)
        eyebrow = QLabel("WINTERGATE INTELLIGENCE COLLECTIVE")
        eyebrow.setObjectName("Eyebrow")
        layout.addWidget(eyebrow)
        title = QLabel(APP_NAME)
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        version = QLabel(f"InsightHub {APP_VERSION} · engine {engine_version} · "
                         f"Python {sys.version.split()[0]}")
        version.setObjectName("Hint")
        layout.addWidget(version)

        body = QLabel(
            "InsightHub is a native Windows investigation desk powered by the "
            "Ominis OSINT Identity Verification Engine. This is a real Qt "
            "window application, not a browser page. Search the public web, "
            "verify usernames across 12,500 platform sources with live "
            "page-evidence inspection and profile metadata, query WinterGate's "
            "StyxNet pool, and organize investigations in local cases with a "
            "Maltego-style entity graph - all in one window.")
        body.setWordWrap(True)
        layout.addWidget(body)

        layout.addWidget(Hairline())
        identity = QLabel(
            "MIT licensed. Maintained by AnonCatalyst with the WinterGate "
            "Intelligence Collective. The collective is independent and "
            "unincorporated. This build is unsigned; no signing is claimed.")
        identity.setWordWrap(True)
        identity.setObjectName("Hint")
        layout.addWidget(identity)

        links = QHBoxLayout()
        for label, url in (("wintergate.org", "https://wintergate.org"),
                           ("GitHub", DOCS_URL),
                           ("StyxNet", SERVICE_URL),
                           ("Discord", DISCORD_URL)):
            button = QPushButton(label)
            button.clicked.connect(
                lambda _=False, target=url: QDesktopServices.openUrl(QUrl(target)))
            links.addWidget(button)
        links.addStretch(1)
        layout.addLayout(links)

        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.reject)
        layout.addWidget(close)


class UpdateDialog(QDialog):
    """Prompt for an available InsightHub release."""

    def __init__(self, info: dict[str, Any], mode: str = "installed",
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.info = dict(info)
        self.mode = mode
        self.start_update = False
        self.setWindowTitle("InsightHub update available")
        self.setObjectName("Sheet")
        self.setMinimumWidth(620)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(10)
        eyebrow = QLabel("WINTERGATE INTELLIGENCE COLLECTIVE")
        eyebrow.setObjectName("Eyebrow")
        layout.addWidget(eyebrow)
        title = QLabel(f"InsightHub {info.get('latest')} is available")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        current = QLabel(
            f"Installed: InsightHub {info.get('current') or APP_VERSION}  "
            f"Latest: {info.get('latest')} ({info.get('tag') or 'release'})")
        current.setObjectName("Hint")
        current.setWordWrap(True)
        layout.addWidget(current)
        if mode == "installed":
            blurb = (
                "Update now downloads the Windows installer and checks its "
                "SHA-256 checksum when one is published. You then choose "
                "when to restart InsightHub to apply the update.")
        elif mode == "portable":
            blurb = (
                "Update now downloads the portable archive and checks its "
                "SHA-256 checksum when one is published. You then choose "
                "when to restart InsightHub to apply the update.")
        else:
            blurb = (
                "This copy runs from source. Update the package with "
                "'ominis --update' (or git pull in the repository), then "
                "restart InsightHub.")
        note = QLabel(blurb)
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addWidget(Hairline())
        notes = str(info.get("notes") or "").strip()
        if notes:
            heading = QLabel("RELEASE NOTES")
            heading.setObjectName("SectionLabel")
            layout.addWidget(heading)
            body = QPlainTextEdit()
            body.setReadOnly(True)
            body.setPlainText(notes)
            body.setMaximumHeight(220)
            layout.addWidget(body)
        links = QHBoxLayout()
        page = QPushButton("Open release page")
        if info.get("url"):
            page.clicked.connect(
                lambda: QDesktopServices.openUrl(QUrl(str(info.get("url")))))
        else:
            page.setEnabled(False)
        links.addWidget(page)
        links.addStretch(1)
        layout.addLayout(links)
        buttons = QDialogButtonBox()
        later = buttons.addButton("Later", QDialogButtonBox.ButtonRole.RejectRole)
        later.clicked.connect(self.reject)
        if mode in ("installed", "portable"):
            now = buttons.addButton("Update now",
                                    QDialogButtonBox.ButtonRole.AcceptRole)
            now.setObjectName("Primary")
            now.setDefault(True)
            now.clicked.connect(self._accept_update)
        layout.addWidget(buttons)
        for button in buttons.buttons():
            button.setAutoDefault(False)

    def _accept_update(self) -> None:
        self.start_update = True
        self.accept()


class UpdateReadyDialog(QDialog):
    """Ask whether to restart InsightHub now to apply a downloaded update."""

    def __init__(self, version: str, verified: bool = False,
                 parent: QWidget | None = None, *, allow_exit: bool = False) -> None:
        super().__init__(parent)
        self.restart_now = False
        self.exit_without_update = False
        self.setWindowTitle("Restart InsightHub to update")
        self.setObjectName("Sheet")
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(10)
        eyebrow = QLabel("WINTERGATE INTELLIGENCE COLLECTIVE")
        eyebrow.setObjectName("Eyebrow")
        layout.addWidget(eyebrow)
        title = QLabel(f"InsightHub {version} is ready to install")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        note = QLabel(
            "The update was downloaded"
            + (" and its SHA-256 checksum verified." if verified else ".")
            + " Restart InsightHub to close the app, install the update "
              "and reopen the new version.")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addWidget(Hairline())
        buttons = QDialogButtonBox()
        if allow_exit:
            exit_button = buttons.addButton(
                "Exit without installing",
                QDialogButtonBox.ButtonRole.DestructiveRole)
            exit_button.setAutoDefault(False)
            exit_button.clicked.connect(self._exit_without)
        later = buttons.addButton("Later", QDialogButtonBox.ButtonRole.RejectRole)
        later.clicked.connect(self.reject)
        restart = buttons.addButton(
            "Restart now", QDialogButtonBox.ButtonRole.AcceptRole)
        restart.setObjectName("Primary")
        restart.setDefault(True)
        restart.clicked.connect(self._restart)
        layout.addWidget(buttons)
        for button in buttons.buttons():
            button.setAutoDefault(False)

    def _restart(self) -> None:
        self.restart_now = True
        self.accept()

    def _exit_without(self) -> None:
        self.exit_without_update = True
        self.reject()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} · WinterGate IC")
        self.setMinimumSize(QSize(1180, 760))
        self.resize(1460, 920)
        self.settings = QSettings(ORG_NAME, "OminisWorkstation")
        self.worker: backend.InvestigationWorker | None = None
        self.payload: dict[str, Any] | None = None
        self._live_records: list[dict[str, Any]] = []
        self._live_profiles: list[dict[str, Any]] = []
        self._live_record_keys: set[str] = set()
        self._live_profile_keys: set[str] = set()
        self._live_switched = False
        self._live_dirty_results = False
        self._live_dirty_profiles = False
        self._live_flush_timer = QTimer(self)
        self._live_flush_timer.setSingleShot(True)
        self._live_flush_timer.setInterval(55)
        self._live_flush_timer.timeout.connect(self._flush_live_tables)
        self._active_case = ""
        self._graph_data: dict[str, Any] = {}
        self._update_worker: backend.UpdateCheckWorker | None = None
        self._update_download_worker: backend.UpdateDownloadWorker | None = None
        self._update_silent = False
        self._last_update_info: dict[str, Any] | None = None
        self._pending_update: dict[str, Any] | None = None
        self._update_restarting = False

        self._build_actions()
        self._build_ui()
        self._restore()

    # ------------------------------------------------------------------ UI
    def _build_actions(self) -> None:
        self.act_run = QAction("Run investigation", self)
        self.act_run.setShortcut("Ctrl+Return")
        self.act_run.triggered.connect(self.run_investigation)
        self.act_stop = QAction("Stop", self)
        self.act_stop.setShortcut("Esc")
        self.act_stop.triggered.connect(self.stop_investigation)
        self.act_settings = QAction("Settings...", self)
        self.act_settings.setToolTip("Output, cases, StyxNet, updates and documents settings")
        self.act_settings.triggered.connect(self.open_settings)
        self.act_open = QAction("Open report folder", self)
        self.act_open.setShortcut("Ctrl+O")
        self.act_open.triggered.connect(self.open_output)
        self.act_doctor = QAction("Environment check...", self)
        self.act_doctor.setShortcut("Ctrl+D")
        self.act_doctor.triggered.connect(self.open_doctor)
        self.act_shortcut = QAction("Install desktop shortcut...", self)
        self.act_shortcut.triggered.connect(self.install_shortcut)
        self.act_clear = QAction("Clear session", self)
        self.act_clear.setShortcut("Ctrl+L")
        self.act_clear.triggered.connect(self.clear_session)
        self.act_quit = QAction("Exit", self)
        self.act_quit.setShortcut("Ctrl+Q")
        self.act_quit.triggered.connect(self.close)
        self.act_docs = QAction("Documentation", self)
        self.act_docs.triggered.connect(
            lambda: QDesktopServices.openUrl(QUrl(DOCS_URL)))
        self.act_signals = QAction("Detection signals...", self)
        self.act_signals.setShortcut("F1")
        self.act_signals.triggered.connect(self.open_signals)
        self.act_update = QAction("Check for updates...", self)
        self.act_update.triggered.connect(self.check_for_updates)
        self.act_apply_update = QAction("Restart to update...", self)
        self.act_apply_update.setVisible(False)
        self.act_apply_update.triggered.connect(self._prompt_apply_update)
        self.act_about = QAction("About...", self)
        self.act_about.triggered.connect(self.open_about)
        self.act_new_case = QAction("New case...", self)
        self.act_new_case.setShortcut("Ctrl+N")
        self.act_new_case.triggered.connect(self._new_case)
        self.act_refresh_cases = QAction("Refresh cases", self)
        self.act_refresh_cases.setShortcut("F5")
        self.act_refresh_cases.triggered.connect(self._refresh_cases)
        self.act_add_run = QAction("Add current run to case", self)
        self.act_add_run.setShortcut("Ctrl+Shift+A")
        self.act_add_run.triggered.connect(self._add_current_run_to_case)
        self.act_refresh_graph = QAction("Refresh case graph", self)
        self.act_refresh_graph.setShortcut("Ctrl+G")
        self.act_refresh_graph.triggered.connect(self._refresh_graph)
        self.act_export_graph = QAction("Export graph image...", self)
        self.act_export_graph.triggered.connect(self._export_graph_png)

        file_menu = self.menuBar().addMenu("File")
        file_menu.addAction(self.act_run)
        file_menu.addAction(self.act_open)
        file_menu.addSeparator()
        file_menu.addAction(self.act_quit)

        cases_menu = self.menuBar().addMenu("Cases")
        cases_menu.addAction(self.act_new_case)
        cases_menu.addAction(self.act_refresh_cases)
        cases_menu.addAction(self.act_add_run)
        cases_menu.addSeparator()
        cases_menu.addAction(self.act_refresh_graph)
        cases_menu.addAction(self.act_export_graph)

        docs_menu = self.menuBar().addMenu("Docs")
        self.act_docs_center = QAction("Documentation center", self)
        self.act_docs_center.triggered.connect(self._show_documentation)
        self.act_documenter = QAction("Documenter (document station)", self)
        self.act_documenter.triggered.connect(self._show_documenter)
        self.act_new_doc = QAction("New document", self)
        self.act_new_doc.triggered.connect(self._new_document)
        self.act_docs_folder = QAction("Open documents folder", self)
        self.act_docs_folder.triggered.connect(self._open_documents_folder)
        self.act_case_docs = QAction("Use active case documents folder", self)
        self.act_case_docs.setEnabled(False)
        self.act_case_docs.triggered.connect(self._use_case_documents_folder)
        docs_menu.addAction(self.act_docs_center)
        docs_menu.addAction(self.act_documenter)
        docs_menu.addAction(self.act_new_doc)
        docs_menu.addSeparator()
        docs_menu.addAction(self.act_docs_folder)
        docs_menu.addAction(self.act_case_docs)

        tools_menu = self.menuBar().addMenu("Tools")
        tools_menu.addAction(self.act_stop)
        tools_menu.addAction(self.act_clear)
        tools_menu.addSeparator()
        tools_menu.addAction(self.act_settings)
        tools_menu.addAction(self.act_doctor)
        tools_menu.addAction(self.act_shortcut)

        help_menu = self.menuBar().addMenu("Help")
        help_menu.addAction(self.act_signals)
        help_menu.addAction(self.act_docs)
        help_menu.addSeparator()
        help_menu.addAction(self.act_update)
        help_menu.addAction(self.act_apply_update)
        help_menu.addAction(self.act_about)

    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 12, 16, 10)
        root.setSpacing(12)

        bar = QFrame()
        bar.setObjectName("CommandBar")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(14, 12, 14, 12)
        bar_layout.setSpacing(12)

        # Show the real InsightHub icon (the UmbraForge "Sovereign Lens")
        # instead of initials; fall back to "IH" only if the asset is missing.
        brand_pixmap = _brand_icon_pixmap(46)
        mark = QLabel()
        mark.setObjectName("BrandIcon")
        mark.setAlignment(Qt.AlignCenter)
        mark.setFixedSize(46, 46)
        if brand_pixmap.isNull():
            mark.setObjectName("BrandMark")
            mark.setText("IH")
        else:
            mark.setPixmap(brand_pixmap)
            mark.setToolTip("InsightHub")
            mark.setAccessibleName("InsightHub icon")
        bar_layout.addWidget(mark)
        brand = QVBoxLayout()
        brand.setSpacing(0)
        name = QLabel("INSIGHTHUB")
        name.setObjectName("BrandName")
        sub = QLabel("Investigation Workstation")
        sub.setObjectName("BrandSub")
        brand.addWidget(name)
        brand.addWidget(sub)
        bar_layout.addLayout(brand)
        bar_layout.addSpacing(10)

        self.target = QLineEdit()
        self.target.setObjectName("TargetInput")
        self.target.setPlaceholderText(
            "Target: name, username, domain, or phrase")
        self.target.returnPressed.connect(self.run_investigation)
        self.target.setClearButtonEnabled(True)
        bar_layout.addWidget(self.target, 1)

        self.mode = QComboBox()
        self.mode.addItems(list(MODES))
        self.mode.setMinimumWidth(132)
        self.mode.currentTextChanged.connect(self._mode_changed)
        bar_layout.addWidget(self.mode)

        self.run_button = QPushButton("Run")
        self.run_button.setObjectName("Primary")
        self.run_button.clicked.connect(self.run_investigation)
        bar_layout.addWidget(self.run_button)

        self.stop_button = QPushButton("Stop")
        self.stop_button.setObjectName("Danger")
        self.stop_button.clicked.connect(self.stop_investigation)
        self.stop_button.setEnabled(False)
        bar_layout.addWidget(self.stop_button)
        root.addWidget(bar)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(8)

        self.case_panel = CasePanel()
        self.case_panel.settingsRequested.connect(self.open_settings)
        self.case_panel.modeChanged.connect(self._panel_mode_changed)
        self.case_panel.proxyChanged.connect(self._update_proxy_pill)
        side_scroll = QScrollArea()
        side_scroll.setWidgetResizable(True)
        side_scroll.setFrameShape(QFrame.NoFrame)
        side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        side_scroll.setWidget(self.case_panel)
        side_scroll.setMinimumWidth(300)
        side_scroll.setMaximumWidth(360)
        splitter.addWidget(side_scroll)

        self.tabs = QTabWidget()
        self.overview = OverviewPage()
        self.overview.resultActivated.connect(self._show_result)
        self.overview.profileActivated.connect(self._show_profile)
        self.results_table = ResultsTable()
        self.profiles_table = ProfilesTable()
        self.activity = ActivityView()

        self.results_tab = QWidget()
        results_layout = QVBoxLayout(self.results_tab)
        results_layout.setContentsMargins(14, 12, 14, 14)
        results_layout.setSpacing(8)
        self.results_caption = QLabel("No results yet.")
        self.results_caption.setObjectName("Hint")
        results_layout.addWidget(self.results_caption)
        results_layout.addWidget(self.results_table, 1)

        self.profiles_tab = QWidget()
        profiles_layout = QVBoxLayout(self.profiles_tab)
        profiles_layout.setContentsMargins(14, 12, 14, 14)
        profiles_layout.setSpacing(8)
        self.profiles_caption = QLabel("No profiles yet.")
        self.profiles_caption.setObjectName("Hint")
        profiles_layout.addWidget(self.profiles_caption)
        profiles_layout.addWidget(self.profiles_table, 1)

        self.activity_tab = QWidget()
        activity_layout = QVBoxLayout(self.activity_tab)
        activity_layout.setContentsMargins(0, 0, 0, 0)
        activity_layout.addWidget(self.activity)

        self.cases_panel = CaseManagerPanel()
        self.cases_panel.caseActivated.connect(self._on_case_activated)
        self.cases_panel.pivotRequested.connect(self._on_pivot_requested)
        self.cases_panel.statusMessage.connect(self._on_case_status)
        self.cases_panel.addRequested.connect(self._add_current_run_to_case)
        self.cases_panel.documentOpenRequested.connect(self._open_case_document)
        self.cases_panel.caseDocumentAttached.connect(self._on_case_document_attached)
        self.cases_tab = QWidget()
        cases_layout = QVBoxLayout(self.cases_tab)
        cases_layout.setContentsMargins(0, 0, 0, 0)
        cases_layout.addWidget(self.cases_panel)

        self.graph_view = CaseGraphView()
        self.graph_view.nodeSelected.connect(self._on_graph_node_selected)
        self.graph_view.pivotRequested.connect(self._on_pivot_requested)
        self.graph_tab = QWidget()
        graph_layout = QVBoxLayout(self.graph_tab)
        graph_layout.setContentsMargins(12, 10, 12, 10)
        graph_layout.setSpacing(8)
        graph_controls = QHBoxLayout()
        graph_controls.setSpacing(6)
        self.graph_search = QLineEdit()
        self.graph_search.setPlaceholderText("Search graph nodes...")
        self.graph_search.setClearButtonEnabled(True)
        self.graph_search.setMaximumWidth(230)
        self.graph_search.textChanged.connect(self._apply_graph_filter)
        self.graph_filter = QComboBox()
        self.graph_filter.addItem("All node types", "")
        for kind, label in sorted(KIND_LABELS.items(), key=lambda pair: pair[1]):
            self.graph_filter.addItem(label, kind)
        self.graph_filter.currentIndexChanged.connect(self._apply_graph_filter)
        self.graph_fit_btn = QPushButton("Fit")
        self.graph_fit_btn.clicked.connect(self.graph_view.fit_graph)
        self.graph_relayout_btn = QPushButton("Re-layout")
        self.graph_relayout_btn.clicked.connect(self._relayout_graph)
        self.graph_export_btn = QPushButton("Export PNG...")
        self.graph_export_btn.clicked.connect(self._export_graph_png)
        for widget in (self.graph_search, self.graph_filter, self.graph_fit_btn,
                       self.graph_relayout_btn, self.graph_export_btn):
            graph_controls.addWidget(widget)
        graph_controls.addStretch(1)
        graph_layout.addLayout(graph_controls)
        self.graph_caption = QLabel(
            "Open or create a case in the Cases tab to explore its entity graph. "
            "Drag nodes, scroll to zoom, drag the background to pan and double-click a node to pivot.")
        self.graph_caption.setObjectName("Hint")
        self.graph_caption.setWordWrap(True)
        graph_layout.addWidget(self.graph_caption)
        graph_layout.addWidget(self.graph_view, 1)

        self.documentation_panel = DocumentationPanel()
        self.documentation_panel.documenterRequested.connect(self._show_documenter)
        self.documentation_tab = QWidget()
        documentation_layout = QVBoxLayout(self.documentation_tab)
        documentation_layout.setContentsMargins(0, 0, 0, 0)
        documentation_layout.addWidget(self.documentation_panel)

        self.documenter_panel = DocumenterPanel()
        self.documenter_panel.statusMessage.connect(self._on_documenter_status)
        self.documenter_panel.folderChanged.connect(self._on_documents_folder_changed)
        self.documenter_panel.caseDocumentAttached.connect(self._on_case_document_attached)
        self.documenter_tab = QWidget()
        documenter_layout = QVBoxLayout(self.documenter_tab)
        documenter_layout.setContentsMargins(0, 0, 0, 0)
        documenter_layout.addWidget(self.documenter_panel)

        self.tabs.addTab(self.overview, "Overview")
        self.tabs.addTab(self.cases_tab, "Cases")
        self.tabs.addTab(self.graph_tab, "Graph")
        self.tabs.addTab(self.results_tab, "Results")
        self.tabs.addTab(self.profiles_tab, "Profiles")
        self.tabs.addTab(self.activity_tab, "Activity")
        self.tabs.addTab(self.documentation_tab, "Documentation")
        self.tabs.addTab(self.documenter_tab, "Documenter")
        splitter.addWidget(self.tabs)

        self.inspector = Inspector()
        splitter.addWidget(self.inspector)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([320, 800, 320])
        root.addWidget(splitter, 1)

        self.setCentralWidget(central)

        self.results_table.itemSelectionChanged.connect(
            lambda: self._inspect_selection(self.results_table))
        self.profiles_table.itemSelectionChanged.connect(
            lambda: self._inspect_selection(self.profiles_table))
        for table in (self.results_table, self.profiles_table):
            table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            table.customContextMenuRequested.connect(
                lambda pos, target=table: self._table_context_menu(target, pos))
        status = self.statusBar()
        self.status_label = QLabel("Ready")
        status.addWidget(self.status_label, 1)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(280)
        self.progress.setTextVisible(True)
        self.progress.setFormat("%p%")
        self.progress.setVisible(False)
        status.addPermanentWidget(self.progress)
        self.case_pill = Pill("No case")
        self.case_pill.setToolTip("Active InsightHub case")
        status.addPermanentWidget(self.case_pill)
        self.proxy_pill = Pill("Proxies off")
        status.addPermanentWidget(self.proxy_pill)
        self.key_pill = Pill(backend.key_status())
        status.addPermanentWidget(self.key_pill)
        self.update_pill = Pill("", "good")
        self.update_pill.setVisible(False)
        status.addPermanentWidget(self.update_pill)

        self.mode.currentTextChanged.connect(self._sync_panel_mode)
        self._sync_panel_mode(self.mode.currentText())
        self._update_key_pills()
        self._update_proxy_pill()

    # -------------------------------------------------------------- helpers
    def _restore(self) -> None:
        geometry = self.settings.value("window/geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)
        self.case_panel.load_values(self.settings)
        mode = self.case_panel.mode.currentText()
        index = self.mode.findText(mode)
        if index >= 0:
            self.mode.setCurrentIndex(index)
        last_target = self.settings.value("run/target", "", type=str)
        self.target.setText(last_target)
        workspace = (self.settings.value("cases/workspace", "", type=str)
                     or str(Path.home() / "Documents" / "InsightHub Cases"))
        self.cases_panel.set_workspace(workspace)
        self.cases_panel.auto_add.setChecked(
            self.settings.value("cases/auto_add", False, type=bool))
        self._auto_update_check = self.settings.value(
            "updates/auto_check", True, type=bool)
        self._styxnet_endpoint = self.settings.value(
            "styxnet/endpoint", "", type=str)
        saved_docs = self.settings.value("documents/folder", "", type=str)
        if saved_docs:
            self.documenter_panel.set_folder(saved_docs)
        last_case = self.settings.value("cases/last_case", "", type=str)
        if last_case and Path(last_case).exists():
            self.cases_panel.activate_case(last_case)
        else:
            self._refresh_graph()

    def _save_window(self) -> None:
        self.settings.setValue("window/geometry", self.saveGeometry())
        self.settings.setValue("run/target", self.target.text())
        self.case_panel.save_values(self.settings)
        self.settings.setValue("cases/workspace", str(self.cases_panel.workspace))
        self.settings.setValue("cases/auto_add", self.cases_panel.auto_add.isChecked())
        self.settings.setValue("cases/last_case", self._active_case)

    def _mode_changed(self, mode: str) -> None:
        if mode == MODE_USERNAME:
            self.target.setPlaceholderText("Username, for example AnonCatalyst")
        elif mode == MODE_STYXNET:
            self.target.setPlaceholderText("Query for the WinterGate engine pool")
        else:
            self.target.setPlaceholderText(
                "Target: name, username, domain, or phrase")

    def _panel_mode_changed(self, mode: str) -> None:
        index = self.mode.findText(mode)
        if index >= 0 and self.mode.currentIndex() != index:
            self.mode.blockSignals(True)
            self.mode.setCurrentIndex(index)
            self.mode.blockSignals(False)
        self._mode_changed(mode)

    def _sync_panel_mode(self, mode: str) -> None:
        index = self.case_panel.mode.findText(mode)
        if index >= 0 and self.case_panel.mode.currentIndex() != index:
            # The panel updates its own groups and echoes the mode back.
            self.case_panel.mode.setCurrentIndex(index)
        self._mode_changed(mode)

    def _update_key_pills(self) -> None:
        status = backend.key_status()
        self.key_pill.setText(status)
        self.key_pill.set_kind("good" if backend.styxnet.load_key() else "")
        self.case_panel.set_key_status(status, bool(backend.styxnet.load_key()))

    def _update_proxy_pill(self) -> None:
        panel = self.case_panel
        if not panel.proxy_toggle.isChecked():
            text, kind = "Proxies off", ""
        else:
            entries = panel.selected_proxies()
            if entries:
                text, kind = f"{len(entries)} proxy endpoint(s)", "warn"
            elif panel.env_proxy.isChecked():
                text, kind = "System proxy", "warn"
            else:
                text, kind = "Proxy pool empty", "warn"
        self.proxy_pill.setText(text)
        self.proxy_pill.set_kind(kind)

    # ----------------------------------------------------------- cases/graph
    def _new_case(self) -> None:
        self.cases_panel._new_case_dialog()

    def _refresh_cases(self) -> None:
        self.cases_panel.refresh()
        self._update_case_pill()
        self._refresh_graph()

    def _add_current_run_to_case(self) -> None:
        if not self._active_case:
            self.status_label.setText("No active case - select or create one in Cases first.")
            self.activity.append_event("Add to case skipped: no active case.")
            return
        if not isinstance(self.payload, dict):
            self.status_label.setText("No completed run available to add to the case.")
            self.activity.append_event("Add to case skipped: no completed run yet.")
            return
        target = str(self.payload.get("target") or "")
        mode = str(self.payload.get("mode") or "run")
        self.cases_panel.add_current_run(
            self.payload, label=f"InsightHub {mode}: {target}")
        self._refresh_graph()

    def _on_case_activated(self, path: str) -> None:
        self._active_case = str(path)
        self._update_case_pill()
        self._refresh_graph()
        if hasattr(self, "documenter_panel"):
            self.documenter_panel.set_active_case(self._active_case)
        if hasattr(self, "act_case_docs"):
            self.act_case_docs.setEnabled(
                bool(self._active_case) and Path(self._active_case).exists())
        self.activity.append_event(f"Case active: {path}")

    def _on_case_status(self, message: str) -> None:
        self.activity.append_event(message)
        self.status_label.setText(message)
        self._update_case_pill()
        if message.startswith(("Case updated", "Imported report", "Note added",
                               "Document attached", "Document detached")):
            self._refresh_graph()

    def _update_case_pill(self) -> None:
        if not self._active_case:
            self.case_pill.setText("No case")
            self.case_pill.set_kind("")
            self.case_pill.setToolTip("Active InsightHub case")
            return
        name = Path(self._active_case).parent.name
        try:
            data = case_mod.load_case(self._active_case)
            name = str(data.get("name") or name)
        except Exception:
            pass
        self.case_pill.setText("Case: " + (name[:22] + "…" if len(name) > 22 else name))
        self.case_pill.set_kind("good")
        self.case_pill.setToolTip(self._active_case)

    def _refresh_graph(self) -> None:
        if not self._active_case or not Path(self._active_case).exists():
            self._graph_data = {}
            self.graph_view.set_graph({"nodes": [], "edges": []})
            self.graph_caption.setText(
                "Open or create a case in the Cases tab to explore its entity graph. "
                "Drag nodes, scroll to zoom, drag the background to pan and double-click a node to pivot.")
            return
        try:
            data = case_mod.load_case(self._active_case)
            graph = case_mod.build_graph(data)
        except Exception as exc:
            self._graph_data = {}
            self.graph_view.set_graph({"nodes": [], "edges": []})
            self.graph_caption.setText(f"Could not build case graph: {exc}")
            return
        self._graph_data = graph
        self.graph_view.set_graph(graph, relayout=True, fit=True)
        stats = graph.get("stats") or {}
        self.graph_caption.setText(
            f"{data.get('name') or 'Case'} · {stats.get('nodes', 0)} nodes · "
            f"{stats.get('edges', 0)} edges · drag nodes, scroll to zoom, double-click a node to pivot.")
        self._apply_graph_filter()

    def _relayout_graph(self) -> None:
        if not self._graph_data:
            return
        self.graph_view.set_graph(self._graph_data, relayout=True, fit=True)
        self._apply_graph_filter()

    def _apply_graph_filter(self) -> None:
        if not hasattr(self, "graph_view"):
            return
        kind = self.graph_filter.currentData() if hasattr(self, "graph_filter") else ""
        query = self.graph_search.text() if hasattr(self, "graph_search") else ""
        self.graph_view.apply_filter(query, str(kind or ""))

    def _export_graph_png(self) -> None:
        if not self._active_case or not self._graph_data.get("nodes"):
            self.status_label.setText("No case graph to export.")
            return
        default = (case_mod.case_path(self._active_case).parent / "exports" /
                   (str(self._graph_data.get("case") or "case").replace(" ", "-").lower() + "-graph.png"))
        path, _ = QFileDialog.getSaveFileName(
            self, "Export case graph", str(default), "PNG image (*.png)")
        if not path:
            return
        try:
            output = self.graph_view.export_png(path)
            self.activity.append_event(f"Graph exported: {output}")
            self.status_label.setText(f"Graph exported: {output}")
        except Exception as exc:
            QMessageBox.warning(self, "Graph export failed", str(exc))

    def _on_graph_node_selected(self, node: dict[str, Any]) -> None:
        if not node:
            self.inspector.clear()
            return
        related: list[str] = []
        node_id = str(node.get("id") or "")
        nodes_by_id = {str(n.get("id")): n for n in self._graph_data.get("nodes", [])
                       if isinstance(n, dict)}
        for edge in self._graph_data.get("edges", []):
            if not isinstance(edge, dict):
                continue
            if edge.get("source") == node_id:
                other = nodes_by_id.get(str(edge.get("target")), {})
                related.append(f"— {edge.get('relation')} → {other.get('label', edge.get('target'))}")
            elif edge.get("target") == node_id:
                other = nodes_by_id.get(str(edge.get("source")), {})
                related.append(f"← {edge.get('relation')} — {other.get('label', edge.get('source'))}")
        self.inspector.show_graph_node(node, related)

    def _on_pivot_requested(self, kind: str, value: str) -> None:
        value = str(value or "").strip()
        if not value:
            return
        kind = str(kind or "search").lower()
        mode = MODE_USERNAME if kind in {"username", "handle", "user"} else (
            MODE_STYXNET if kind == "styxnet" else MODE_SEARCH)
        self.target.setText(value)
        index = self.mode.findText(mode)
        if index >= 0:
            self.mode.setCurrentIndex(index)
        self.tabs.setCurrentWidget(self.overview)
        self.status_label.setText(f"Pivot ready ({mode}): {value} - press Run to investigate.")
        self.activity.append_event(f"Pivot loaded into target [{mode}]: {value}")
        self.target.setFocus()

    # ------------------------------------------------------ live UI batching
    def _schedule_live_flush(self) -> None:
        if not self._live_flush_timer.isActive():
            self._live_flush_timer.start()

    def _flush_live_tables(self) -> None:
        if not self._live_dirty_results and not self._live_dirty_profiles:
            return
        profile_map = {
            str(profile.get("profile_url") or ""): str(
                profile.get("platform") or "profile")
            for profile in self._live_profiles
            if profile.get("profile_url")
        }
        if self._live_dirty_profiles:
            self.profiles_table.load(self._live_profiles)
        if self._live_dirty_results or self._live_dirty_profiles:
            self.results_table.set_signal_mode(False)
            self.results_table.load(self._live_records, profile_map)
        if self._live_records:
            self.results_caption.setText(
                f"Streaming live: {len(self._live_records)} result(s) "
                "received so far - run still in progress...")
            self.tabs.setTabText(self.tabs.indexOf(self.results_tab),
                                 f"Results ({len(self._live_records)})")
            self.overview.card_a.set_value(len(self._live_records))
        if self._live_profiles:
            self.profiles_caption.setText(
                f"Streaming live: {len(self._live_profiles)} candidate "
                "profile(s) received so far - run still in progress; "
                "candidates are unverified.")
            self.tabs.setTabText(self.tabs.indexOf(self.profiles_tab),
                                 f"Profiles ({len(self._live_profiles)})")
            self.overview.card_b.set_value(len(self._live_profiles))
        self._live_dirty_results = False
        self._live_dirty_profiles = False

    def install_shortcut(self) -> None:
        try:
            created = backend.create_shortcuts()
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Shortcut not created", str(exc))
            return
        self.activity.append_event(
            "Shortcuts: " + ", ".join(path.name for path in created))
        QMessageBox.information(
            self, "Shortcut created",
            "Desktop and Start menu shortcuts now point at this build.")

    def _set_running(self, running: bool) -> None:
        self.run_button.setEnabled(not running)
        self.stop_button.setEnabled(running)
        self.target.setEnabled(not running)
        self.mode.setEnabled(not running)
        self.case_panel.set_running(running)
        self.act_run.setEnabled(not running)
        self.act_stop.setEnabled(running)
        self.progress.setVisible(running)
        if running:
            self.progress.setRange(0, 0)
            self.progress.setFormat("Starting...")
        else:
            self.progress.setRange(0, 100)
            self.progress.setValue(0)
            self.progress.setFormat("%p%")

    def _build_request(self) -> InvestigationRequest:
        panel = self.case_panel
        formats = panel.selected_formats()
        mode = self.mode.currentText()
        if mode == MODE_SEARCH and not panel.selected_engines():
            raise ValueError("Choose at least one engine.")
        if mode == MODE_STYXNET and not panel.selected_scopes():
            raise ValueError("Choose at least one StyxNet scope.")
        proxies = panel.selected_proxies()
        if panel.proxy_toggle.isChecked() and not proxies \
                and not panel.env_proxy.isChecked():
            raise ValueError(
                "Proxy pool is enabled but empty. Add an endpoint or turn it off.")
        since = panel.since.date().toString("yyyy-MM-dd") \
            if panel.date_toggle.isChecked() and mode == MODE_SEARCH else ""
        until = panel.until.date().toString("yyyy-MM-dd") \
            if panel.date_toggle.isChecked() and mode == MODE_SEARCH else ""
        return InvestigationRequest(
            mode=mode,
            target=self.target.text().strip(),
            engines=panel.selected_engines() or ("duckduckgo", "bing"),
            max_results=panel.max_results.value(),
            language=panel.language.text().strip(),
            country=panel.country.text().strip(),
            since=since,
            until=until,
            out_dir=Path(panel.out_dir.text().strip() or _default_cases_dir()),
            formats=formats,
            proxies=proxies,
            use_env_proxy=panel.proxy_toggle.isChecked() and panel.env_proxy.isChecked(),
            scan_pages=panel.scan_pages.isChecked(),
            scan_limit=panel.scan_limit.value(),
            concurrency=panel.concurrency.value(),
            include_all=panel.include_all.isChecked(),
            username_categories=panel.username_categories.text().strip(),
            username_platforms=panel.username_platforms.text().strip(),
            username_reliable_only=panel.username_reliable.isChecked(),
            username_max_pages=panel.username_max_pages.value(),
            styxnet_engines=panel.styxnet_engines.value(),
            styxnet_scopes=panel.selected_scopes(),
            styxnet_endpoint=getattr(self, "_styxnet_endpoint", ""),
        )

    def _inspect_selection(self, table: DataTable) -> None:
        if table is self.results_table:
            record = self._selected_record()
            if record:
                self.inspector.show_result(record)
        else:
            profile = self._selected_profile()
            if profile:
                self.inspector.show_profile(profile)

    def _selected_record(self) -> dict[str, Any] | None:
        return self.results_table.selected_payload()

    def _selected_profile(self) -> dict[str, Any] | None:
        return self.profiles_table.selected_payload()

    # ---------------------------------------------------------------- run
    def run_investigation(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        try:
            request = self._build_request()
            if not request.target:
                raise ValueError("Enter a target first.")
        except ValueError as exc:
            self.status_label.setText(str(exc))
            QMessageBox.warning(self, "Cannot start", str(exc))
            return

        self.payload = None
        self.results_table.setRowCount(0)
        self.profiles_table.setRowCount(0)
        self.results_caption.setText("No results yet.")
        self.profiles_caption.setText("No profiles yet.")
        self.inspector.clear()
        self.overview.reset()
        self._live_records = []
        self._live_profiles = []
        self._live_record_keys = set()
        self._live_profile_keys = set()
        self._live_switched = False
        self._live_dirty_results = False
        self._live_dirty_profiles = False
        self._live_flush_timer.stop()
        self.tabs.setTabText(self.tabs.indexOf(self.results_tab), "Results")
        self.tabs.setTabText(self.tabs.indexOf(self.profiles_tab), "Profiles")
        self.activity.append_event(f"--- {request.mode}: {request.target} ---")
        self.tabs.setCurrentWidget(self.overview)
        self.status_label.setText("Running...")
        self._set_running(True)

        worker = backend.InvestigationWorker(request, self)
        worker.log.connect(self.activity.append_event)
        worker.progress.connect(self._on_progress)
        worker.update.connect(self._on_live_update)
        worker.finished.connect(self._on_finished)
        worker.failed.connect(self._on_failed)
        self.worker = worker
        worker.start()

    def _on_progress(self, done: int, total: int) -> None:
        if total <= 0:
            self.progress.setRange(0, 0)
            return
        self.progress.setRange(0, total)
        self.progress.setValue(min(done, total))
        self.status_label.setText(f"Running... {done}/{total}")

    def _on_live_update(self, event: dict[str, Any]) -> None:
        """Render live StyxNet stream updates while the run is still active."""
        if not isinstance(event, dict):
            return
        kind = str(event.get("type") or "")
        if kind == "styx_start":
            total = int(event.get("engines_total") or 0)
            mode = str(event.get("mode") or "")
            cached = " | cached" if event.get("cached") else ""
            if total > 0:
                self.progress.setRange(0, total)
                self.progress.setValue(0)
                self.progress.setFormat("%v/%m engines")
            else:
                self.progress.setRange(0, 0)
                self.progress.setFormat("Live")
            self.status_label.setText(
                f"Streaming StyxNet... {total or '?'} engine(s){cached}")
            self.overview.subtitle.setText(
                f"StyxNet streaming {total or 0} engine(s)"
                + (f" - {mode}" if mode else "")
                + (" - cached result" if event.get("cached") else "")
                + ". Results appear in the Results and Profiles tabs as they arrive.")
        elif kind == "styx_phase":
            message = str(event.get("msg") or event.get("phase") or "").strip()
            if message:
                self.overview.subtitle.setText(message)
                self.status_label.setText(f"StyxNet: {message}")
        elif kind == "styx_progress":
            checked = int(event.get("checked") or 0)
            total = int(event.get("total") or 0)
            results = int(event.get("results") or 0)
            eta = str(event.get("eta") or "").strip()
            if total > 0:
                self.progress.setRange(0, total)
                self.progress.setValue(min(checked, total))
                self.progress.setFormat("%v/%m engines")
            else:
                self.progress.setRange(0, 0)
                self.progress.setFormat("Live")
            parts = [f"Streaming StyxNet... engines {checked}/{total}"]
            if results:
                parts.append(f"{results} result(s)")
            if eta and eta not in {"-", "--", "n/a"} \
                    and "estimating" not in eta.lower():
                parts.append(f"ETA {eta}")
            self.status_label.setText(" | ".join(parts))
            if total:
                self.overview.card_c.set_value(checked)
            if results:
                self.overview.card_a.set_value(results)
        elif kind == "styx_result":
            record = event.get("record") or {}
            if not isinstance(record, dict):
                return
            url = str(record.get("url") or "")
            if not url:
                return
            key = url.rstrip("/").casefold()
            if key in self._live_record_keys:
                return
            self._live_record_keys.add(key)
            item = dict(record)
            item["position"] = len(self._live_records) + 1
            item.pop("live", None)
            self._live_records.append(item)
            self._live_dirty_results = True
            self._schedule_live_flush()
            if not self._live_switched:
                self.tabs.setCurrentWidget(self.results_tab)
                self._live_switched = True
        elif kind == "styx_profile":
            profile = event.get("profile") or {}
            if not isinstance(profile, dict):
                return
            url = str(profile.get("profile_url") or "")
            platform = str(profile.get("platform") or "")
            if not url and not platform:
                return
            key = (url.rstrip("/").casefold() + "|" + platform.casefold())
            if key in self._live_profile_keys:
                return
            self._live_profile_keys.add(key)
            self._live_profiles.append(dict(profile))
            self._live_dirty_profiles = True
            self._schedule_live_flush()
            if not self._live_switched:
                self.tabs.setCurrentWidget(self.profiles_tab)
                self._live_switched = True
        elif kind == "styx_self":
            note = str(event.get("note") or "").strip()
            if note:
                self.overview.subtitle.setText(note)

    def _on_finished(self, payload: dict[str, Any]) -> None:
        self._set_running(False)
        self.worker = None
        self._live_flush_timer.stop()
        self._live_dirty_results = False
        self._live_dirty_profiles = False
        self._live_records = []
        self._live_profiles = []
        self._live_record_keys = set()
        self._live_profile_keys = set()
        self.tabs.setTabText(self.tabs.indexOf(self.results_tab), "Results")
        self.tabs.setTabText(self.tabs.indexOf(self.profiles_tab), "Profiles")
        self.payload = payload
        self.overview.load(payload)
        mode = payload.get("mode")
        if mode == MODE_USERNAME:
            self._load_username(payload)
        else:
            self._load_search(payload)
        summary = payload.get("summary") or {}
        if mode == MODE_USERNAME:
            parts = [("checked", "checked"), ("found", "matched"),
                     ("errors", "errors")]
        else:
            parts = [("results", "results"), ("profiles", "profiles"),
                     ("engines", "engines")]
        fragments = []
        for key, label in parts:
            value = summary.get(key)
            if key == "engines":
                value = summary.get("styxnet_meta", {}).get("engines") or (
                    len(value) if isinstance(value, list) else value)
            if value is None:
                continue
            if isinstance(value, list):
                value = len(value)
            fragments.append(f"{label}: {value}")
        self.status_label.setText(" | ".join(fragments) or "Done")
        self._update_key_pills()
        paths = payload.get("paths") or {}
        if paths:
            self.activity.append_event(
                "Reports written: " + ", ".join(Path(p).name for p in paths.values()))
        self.act_open.setEnabled(True)
        if self.cases_panel.auto_add.isChecked():
            if not self._active_case or not Path(self._active_case).exists():
                created = self.cases_panel.create_case_for_run(payload)
                if created:
                    self.activity.append_event(
                        "Auto-created case: " + Path(created).parent.name)
            if self._active_case and Path(self._active_case).exists():
                self.cases_panel.add_current_run(
                    payload,
                    label=f"InsightHub {payload.get('mode')}: {payload.get('target')}")
                self._refresh_graph()

    def _on_failed(self, message: str) -> None:
        self._set_running(False)
        self.worker = None
        self._live_flush_timer.stop()
        self._live_dirty_results = False
        self._live_dirty_profiles = False
        self._live_records = []
        self._live_profiles = []
        self._live_record_keys = set()
        self._live_profile_keys = set()
        self.tabs.setTabText(self.tabs.indexOf(self.results_tab), "Results")
        self.tabs.setTabText(self.tabs.indexOf(self.profiles_tab), "Profiles")
        self.status_label.setText("Stopped." if message.startswith("Stopped") else "Failed.")
        self.activity.append_event(f"error  {message}")
        if message.startswith("Stopped"):
            return
        QMessageBox.warning(self, "Investigation failed", message)

    def _load_search(self, payload: dict[str, Any]) -> None:
        records = payload.get("results") or []
        profiles = _profiles_from_payload(payload)
        if profiles and not payload.get("profiles"):
            payload["profiles"] = profiles
        profile_map = {
            str(profile.get("profile_url") or ""): str(
                profile.get("platform") or "profile")
            for profile in profiles
            if profile.get("profile_url")
        }
        self.results_table.set_signal_mode(False)
        self.results_table.load(records, profile_map)
        self.profiles_table.load(profiles)
        known = {url.rstrip("/").casefold() for url in profile_map}
        resolved = sum(
            1 for record in records
            if str(record.get("url") or "").rstrip("/").casefold() in known)
        summary = payload.get("summary") or {}
        scanned = int(summary.get("scanned") or 0)
        page_matches = int(summary.get("page_matches") or 0)
        if not page_matches:
            page_matches = sum(
                1 for profile in profiles
                if signal_strength(profile_signal(profile)) == "strong")
        # Once pages have been read, the Signal column is more useful than the
        # engine name: it says what the page itself proved.
        self.results_table.set_signal_mode(bool(scanned))
        self.results_caption.setText(
            f"{len(records)} result(s) · {resolved} resolved to a profile · "
            f"{scanned} page(s) inspected · {page_matches} page match(es) · "
            f"{len(payload.get('errors') or [])} warning(s)")
        if payload.get("mode") == MODE_STYXNET:
            meta = summary.get("styxnet_meta") or {}
            self.profiles_caption.setText(
                f"{len(profiles)} candidate profile(s) · "
                f"{meta.get('engines', '?')} engines · "
                f"archive {meta.get('archive_id', 'n/a')} · "
                "candidates are unverified")
        elif profiles:
            self.profiles_caption.setText(
                f"{len(profiles)} detected profile(s) · "
                f"{page_matches} confirmed by page evidence")
        else:
            self.profiles_caption.setText(
                "0 profiles detected · read result pages, enable a Username "
                "check or try a StyxNet run to populate profiles.")
        self.tabs.setCurrentWidget(self.overview)

    def _load_username(self, payload: dict[str, Any]) -> None:
        hits = payload.get("hits") or []
        profiles = payload.get("profiles") or _profiles_from_payload(payload)
        if profiles and not payload.get("profiles"):
            payload["profiles"] = profiles
        self.profiles_table.load(profiles)
        # The Results tab lists every checked template, so an operator can see
        # what was rejected as well as what matched.
        records = []
        for index, hit in enumerate(hits, start=1):
            if hit.get("error"):
                signal = "error"
            elif hit.get("match"):
                signal = hit.get("match")
            elif hit.get("signal") in ("blocked", "error"):
                signal = "error"
            else:
                signal = "checked"
            label = hit.get("display_name") or hit.get("platform") or hit.get("url") or ""
            records.append({
                "position": index,
                "engine": signal,
                "signal": signal,
                "signal_mode": True,
                "matched": bool(hit.get("matched")),
                "error": hit.get("error") or "",
                "status": hit.get("status") or 0,
                "confidence": hit.get("confidence") or 0,
                "platform": hit.get("platform") or "",
                "profile_platform": hit.get("platform")
                if hit.get("matched") else "",
                "title": label,
                "url": hit.get("url") or "",
                "final_url": hit.get("final_url") or "",
                "detail": hit.get("detail") or "",
                "snippet": hit.get("detail") or hit.get("title")
                or hit.get("error") or "",
                "signal_name": hit.get("signal") or "",
            })
        self.results_table.set_signal_mode(True)
        self.results_table.load(records)
        summary = payload.get("summary") or {}
        counts = summary.get("signal_counts") or {}
        signal_text = ", ".join(f"{k}={v}" for k, v in counts.items())
        self.results_caption.setText(
            f"{summary.get('checked', 0)} checked · "
            f"{summary.get('found', 0)} matched · "
            f"{summary.get('errors', 0)} error(s) · "
            f"{summary.get('pages_fetched', 0)} live page(s) inspected · "
            f"{summary.get('raw_results', 0)} raw / "
            f"{summary.get('deduplicated_results', 0)} deduplicated"
            + (f" · {signal_text}" if signal_text else ""))
        clusters = int(summary.get("clusters") or 0)
        pivots = int(summary.get("pivots") or 0)
        if profiles:
            self.profiles_caption.setText(
                f"{len(profiles)} matched profile(s) · "
                f"{summary.get('pages_fetched', 0)} live page(s) inspected · "
                f"{clusters} identity cluster(s) · {pivots} pivot(s) · "
                "signal shows how each one was confirmed")
        else:
            self.profiles_caption.setText(
                f"0 matched profiles across {summary.get('checked', 0)} "
                f"checked source(s) · {summary.get('pages_fetched', 0)} live "
                "page(s) inspected · adjust the platform/category filters or "
                "turn off 'Reliable curated sources only' to widen the sweep.")
        self.tabs.setCurrentWidget(self.overview)

    # --------------------------------------------------------------- actions
    def stop_investigation(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.status_label.setText("Stopping...")
            self.activity.append_event("stop requested")
            self.worker.cancel()

    def _report_folder(self) -> Path | None:
        """Folder for Open report folder: last written report, else the configured out dir."""
        paths = (self.payload or {}).get("paths") or {}
        for value in paths.values():
            if not value:
                continue
            candidate = Path(str(value)).expanduser()
            folder = candidate if candidate.is_dir() else candidate.parent
            try:
                if folder.exists():
                    return folder.resolve()
            except OSError:
                continue
        raw = str(self.case_panel.out_dir.text() or "").strip()
        if not raw:
            return None
        candidate = Path(raw).expanduser()
        if candidate.exists() and candidate.is_file():
            candidate = candidate.parent
        return candidate

    def open_output(self) -> None:
        folder = self._report_folder()
        if folder is None:
            message = ("No report folder is available yet. Choose an output "
                       "folder in the case panel or finish a run first.")
            self.status_label.setText(message)
            QMessageBox.information(self, "Open report folder", message)
            return
        if not open_folder(folder):
            message = f"Could not open the report folder:\n{folder}"
            self.status_label.setText("Could not open report folder.")
            QMessageBox.warning(self, "Open report folder", message)
            return
        self.status_label.setText(f"Opened report folder: {folder}")
        self.activity.append_event(f"Opened report folder: {folder}")

    def open_settings(self) -> None:
        dialog = SettingsDialog(
            self, settings=self.settings,
            auto_check=getattr(self, "_auto_update_check", True),
            documents_folder=str(self.documenter_panel.folder),
            styxnet_endpoint=getattr(self, "_styxnet_endpoint", ""),
            styxnet_engines=self.case_panel.styxnet_engines.value(),
            styxnet_scopes=self.case_panel.selected_scopes(),
            auto_add=self.cases_panel.auto_add.isChecked(),
            out_dir=self.case_panel.out_dir.text().strip(),
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.case_panel.out_dir.setText(dialog.out_dir_value)
            self.cases_panel.auto_add.setChecked(bool(dialog.auto_add_value))
            self._auto_update_check = bool(dialog.auto_check_value)
            self._styxnet_endpoint = dialog.styxnet_endpoint_value
            self.case_panel.styxnet_engines.setValue(
                int(dialog.styxnet_engines_value))
            for name, box in self.case_panel.scope_boxes.items():
                box.setChecked(name in dialog.styxnet_scopes_value)
            if (dialog.documents_folder_value
                    and dialog.documents_folder_value != str(self.documenter_panel.folder)):
                self.documenter_panel.set_folder(dialog.documents_folder_value)
            self._update_key_pills()
            self._update_case_pill()
            if dialog.check_now_requested:
                QTimer.singleShot(0, self.check_for_updates)

    # --------------------------------------------------- docs / documenter
    def _show_documentation(self) -> None:
        self.tabs.setCurrentWidget(self.documentation_tab)

    def _show_documenter(self) -> None:
        self.tabs.setCurrentWidget(self.documenter_tab)

    def _new_document(self) -> None:
        self._show_documenter()
        self.documenter_panel.new_document()

    def _open_documents_folder(self) -> None:
        self.documenter_panel.open_current_folder()

    def _use_case_documents_folder(self) -> None:
        if not self._active_case:
            self.status_label.setText("No active case - select or create one in Cases first.")
            return
        self._show_documenter()
        self.documenter_panel.use_case_folder()

    def _on_documenter_status(self, message: str) -> None:
        self.status_label.setText(message)
        self.activity.append_event(f"Documenter: {message}")

    def _on_documents_folder_changed(self, path: str) -> None:
        self.settings.setValue("documents/folder", path)
        if hasattr(self, "documentation_panel"):
            self.documentation_panel.set_documents_folder(path)

    def _on_case_document_attached(self, path: str) -> None:
        if self._active_case:
            self.cases_panel.reload_if_active(self._active_case)
        self._refresh_graph()
        self.status_label.setText(
            f"Document attached to case: {Path(str(path)).name}")
        self.activity.append_event(
            f"Document attached to case: {Path(str(path)).name}")

    def _open_case_document(self, path: str) -> None:
        self._show_documenter()
        tab = self.documenter_panel.editor.open_document(path)
        if tab is not None:
            self.documenter_panel.tabs.setCurrentWidget(
                self.documenter_panel.editor)
            self.status_label.setText(
                f"Opened case document in Documenter: {Path(str(path)).name}")

    def _table_context_menu(self, table: DataTable, pos) -> None:
        row = table.rowAt(pos.y())
        if row < 0:
            return
        payload = table.row_payload(row)
        if not isinstance(payload, dict) or not payload:
            return
        is_profile = table is self.profiles_table
        url = str(payload.get("profile_url") or payload.get("url") or "")
        title = str(payload.get("display_name") or payload.get("platform")
                    or payload.get("title") or url)
        handle = str(payload.get("handle") or "").lstrip("@").strip()
        menu = QMenu(self)
        inspect = menu.addAction("Inspect in panel")
        open_link = menu.addAction("Open link in browser")
        open_link.setEnabled(url.startswith(("http://", "https://")))
        copy_url = menu.addAction("Copy link / URL")
        copy_url.setEnabled(bool(url))
        copy_title = menu.addAction("Copy title / platform")
        copy_title.setEnabled(bool(title))
        copy_row = menu.addAction("Copy row details")
        menu.addSeparator()
        pivot = menu.addAction("Use as next investigation target")
        pivot.setEnabled(bool(handle or title or url))
        chosen = menu.exec(table.viewport().mapToGlobal(pos))
        if chosen is None:
            return
        clipboard = QApplication.clipboard()
        if chosen is inspect:
            if is_profile:
                self._show_profile(payload)
            else:
                self._show_result(payload)
        elif chosen is open_link and url.startswith(("http://", "https://")):
            QDesktopServices.openUrl(QUrl(url))
        elif chosen is copy_url and clipboard is not None:
            clipboard.setText(url)
            self.status_label.setText("Copied link to clipboard.")
        elif chosen is copy_title and clipboard is not None:
            clipboard.setText(title)
            self.status_label.setText("Copied title to clipboard.")
        elif chosen is copy_row and clipboard is not None:
            lines = []
            for key, value in sorted(payload.items()):
                if str(key).startswith("_") or value in (None, "", [], {}):
                    continue
                if isinstance(value, (str, int, float, bool)):
                    lines.append(f"{key}: {value}")
            clipboard.setText("\n".join(lines))
            self.status_label.setText("Copied row details to clipboard.")
        elif chosen is pivot:
            if handle:
                self._on_pivot_requested("username", handle)
            elif payload.get("profile_url") or is_profile:
                self._on_pivot_requested("search", title or url)
            else:
                self._on_pivot_requested("search", url or title)

    def open_doctor(self) -> None:
        DoctorDialog(self).exec()
        self._update_key_pills()

    # ------------------------------------------------------------- updates
    def _update_proxy_enabled(self) -> bool:
        try:
            return bool(self.case_panel.proxy_toggle.isChecked()
                        and self.case_panel.env_proxy.isChecked())
        except Exception:
            return False

    def silent_update_check(self) -> None:
        """Background release check started shortly after launch."""
        if not getattr(self, "_auto_update_check", True):
            return
        if os.environ.get("INSIGHTHUB_DISABLE_UPDATE_CHECK", "").strip().lower() in {
                "1", "true", "yes", "on"}:
            return
        self._start_update_check(silent=True)

    def check_for_updates(self) -> None:
        if self._pending_update:
            self._prompt_apply_update()
            return
        self._start_update_check(silent=False)

    def _start_update_check(self, *, silent: bool) -> None:
        if (self._update_worker is not None
                and self._update_worker.isRunning()):
            return
        self._update_silent = silent
        self._last_update_info = None
        if not silent:
            self.status_label.setText("Checking for InsightHub updates...")
        worker = backend.UpdateCheckWorker(
            APP_VERSION, self._update_proxy_enabled(), self)
        worker.finished.connect(self._on_update_checked)
        worker.failed.connect(self._on_update_check_failed)
        self._update_worker = worker
        worker.start()

    def _on_update_checked(self, info: dict[str, Any]) -> None:
        silent = self._update_silent
        self._update_silent = False
        info = dict(info or {})
        self._last_update_info = info
        available = bool(info.get("available"))
        if available:
            if not self._pending_update:
                self.update_pill.setText(f"Update {info.get('latest')}")
                self.update_pill.setToolTip(
                    f"InsightHub {info.get('latest')} is available - "
                    "Help > Check for updates")
                self.update_pill.setVisible(True)
        elif not self._pending_update:
            self.update_pill.setVisible(False)
        if not silent:
            self.status_label.setText("Ready")
        if not available:
            if not silent:
                QMessageBox.information(
                    self, "InsightHub is up to date",
                    f"InsightHub {APP_VERSION} is the latest version.")
            return
        if silent:
            if self.status_label.text() in ("Ready", ""):
                self.status_label.setText(
                    f"Update available: InsightHub {info.get('latest')} "
                    "(Help > Check for updates)")
            return
        pending = self._pending_update or {}
        if (pending
                and str(pending.get("version") or "")
                == str(info.get("latest") or "")):
            self._prompt_apply_update()
            return
        dialog = UpdateDialog(info, backend.update_install_mode(), self)
        if (dialog.exec() == QDialog.DialogCode.Accepted
                and dialog.start_update):
            self._start_update_download(info)

    def _on_update_check_failed(self, message: str) -> None:
        silent = self._update_silent
        self._update_silent = False
        if silent:
            if self.status_label.text().startswith(
                    "Checking for InsightHub updates"):
                self.status_label.setText("Ready")
            return
        self.status_label.setText("Ready")
        QMessageBox.warning(
            self, "Update check failed",
            "Could not check for InsightHub updates.\n\n" + str(message))

    def _start_update_download(self, info: dict[str, Any]) -> None:
        mode = backend.update_install_mode()
        if mode == "source":
            QMessageBox.information(
                self, "Update from source",
                "This copy of InsightHub is running from source. Update the "
                "package with 'ominis --update' (or git pull), then restart "
                "InsightHub.")
            return
        if (self._update_download_worker is not None
                and self._update_download_worker.isRunning()):
            return
        self._last_update_info = dict(info or {})
        self.status_label.setText(
            f"Downloading InsightHub {info.get('latest')}...")
        self.progress.setRange(0, 0)
        self.progress.setVisible(True)
        worker = backend.UpdateDownloadWorker(
            info, mode, self._update_proxy_enabled(), self)
        worker.progress.connect(self._on_update_progress)
        worker.finished.connect(self._on_update_downloaded)
        worker.failed.connect(self._on_update_download_failed)
        self._update_download_worker = worker
        worker.start()

    def _on_update_progress(self, done: int, total: int) -> None:
        if total > 0:
            self.progress.setRange(0, int(total))
            self.progress.setValue(min(int(done), int(total)))
        else:
            self.progress.setRange(0, 0)

    def _on_update_downloaded(self, prepared: dict[str, Any]) -> None:
        self.progress.setVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        prepared = dict(prepared or {})
        self._pending_update = prepared
        version = str(prepared.get("version")
                      or (self._last_update_info or {}).get("latest") or "")
        self._mark_update_ready(version, bool(prepared.get("verified")))
        self._prompt_apply_update(prepared)

    def _mark_update_ready(self, version: str, verified: bool = False) -> None:
        self.update_pill.setText("Restart to update")
        self.update_pill.setToolTip(
            f"InsightHub {version} is downloaded - "
            "Help > Restart to update to apply it")
        self.update_pill.setVisible(True)
        self.act_apply_update.setText(
            f"Restart to update to {version}..." if version
            else "Restart to update...")
        self.act_apply_update.setVisible(True)
        suffix = " (SHA-256 verified)" if verified else ""
        self.status_label.setText(
            f"InsightHub {version} is ready{suffix} - restart to apply the update.")

    def _prompt_apply_update(self, prepared: dict[str, Any] | None = None) -> None:
        prepared = prepared or self._pending_update
        if not prepared:
            return
        version = str(prepared.get("version") or "the latest version")
        dialog = UpdateReadyDialog(
            version, bool(prepared.get("verified")), self)
        if (dialog.exec() == QDialog.DialogCode.Accepted
                and dialog.restart_now):
            self._apply_pending_update()

    def _apply_pending_update(self, *, quit_app: bool = True) -> bool:
        prepared = self._pending_update
        if not prepared:
            return False
        try:
            backend.apply_workstation_update(prepared)
        except Exception as exc:
            QMessageBox.warning(
                self, "Update failed",
                "Could not start the InsightHub update helper.\n\n" + str(exc))
            return False
        self._update_restarting = True
        self._pending_update = None
        self.act_apply_update.setVisible(False)
        version = str(prepared.get("version") or "")
        self.status_label.setText(
            f"Restarting to install InsightHub {version}...".replace("  ", " "))
        if quit_app:
            self._finish_for_update()
        return True

    def _finish_for_update(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _on_update_download_failed(self, message: str) -> None:
        self.progress.setVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.status_label.setText("Ready")
        QMessageBox.warning(
            self, "Update download failed",
            "The InsightHub update could not be downloaded.\n\n"
            + str(message))

    def open_about(self) -> None:
        AboutDialog(self).exec()

    def open_signals(self) -> None:
        SignalsDialog(self).exec()

    def clear_session(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        self.payload = None
        self.target.clear()
        self.results_table.setRowCount(0)
        self.profiles_table.setRowCount(0)
        self.activity.clear_log()
        self.inspector.clear()
        self.overview.clear()
        self.tabs.setCurrentWidget(self.overview)
        self.results_caption.setText("No results yet.")
        self.profiles_caption.setText("No profiles yet.")
        self.status_label.setText("Ready")

    def _show_result(self, record: dict[str, Any]) -> None:
        self.inspector.show_result(record)
        self.tabs.setCurrentWidget(self.results_tab)
        self._select_matching(self.results_table, record.get("url"))

    def _show_profile(self, profile: dict[str, Any]) -> None:
        self.inspector.show_profile(profile)
        self.tabs.setCurrentWidget(self.profiles_tab)
        self._select_matching(self.profiles_table, profile.get("profile_url"))

    def _select_matching(self, table: DataTable, url: object) -> None:
        if not url:
            return
        for row in range(table.rowCount()):
            item = table.item(row, table.link_column)
            if item is not None and item.data(Qt.UserRole + 1) == url:
                table.selectRow(row)
                table.scrollToItem(item)
                return

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt name
        if self.worker is not None and self.worker.isRunning():
            answer = QMessageBox.question(
                self, "Run in progress",
                "An investigation is still running. Stop it and exit?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            self.worker.cancel()
            self.worker.wait(5000)
        if self._pending_update and not self._update_restarting:
            pending = self._pending_update
            dialog = UpdateReadyDialog(
                str(pending.get("version") or "the latest version"),
                bool(pending.get("verified")), self, allow_exit=True)
            dialog.exec()
            if dialog.exit_without_update:
                self._pending_update = None
            elif dialog.restart_now:
                if not self._apply_pending_update(quit_app=False):
                    event.ignore()
                    return
            else:
                event.ignore()
                return
        for worker in (self._update_worker, self._update_download_worker):
            if worker is not None and worker.isRunning():
                worker.wait(12000)
        self._save_window()
        event.accept()
