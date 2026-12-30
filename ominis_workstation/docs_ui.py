"""Documentation center and the modular Documenter station for InsightHub.

Ported and modernised from the original InsightHub document tools and the
DocMan document station: an offline documentation browser, a document archive
with preview, and a multi-tab document editor with templates and HTML export.
Everything is local; files live in a user-chosen folder (by default
``~/Documents/InsightHub Documents``) or inside the active case's
``documents/`` folder.
"""

from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
    QSizePolicy, QSplitter, QTabWidget, QTextBrowser, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ominis_src import __version__ as engine_version
from ominis_src import case as case_mod

from . import __version__ as workstation_version
from . import theme
from .widgets import SectionTitle

DOCS_URL = "https://github.com/AnonCatalyst/Ominis-OSINT"
RELEASES_URL = "https://github.com/AnonCatalyst/Ominis-OSINT/releases"

_DOC_CSS = """
a { color: #e8c98a; text-decoration: none; }
h1 { color: #f2ead9; font-size: 18pt; margin-bottom: 6px; }
h2 { color: #e8c98a; font-size: 13pt; margin-top: 16px; }
h3 { color: #f0e2c4; font-size: 11pt; margin-top: 12px; }
p, li { color: #d5e2fb; }
code { background-color: #0b1428; color: #f0e2c4; }
"""


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def default_documents_folder() -> Path:
    return Path.home() / "Documents" / "InsightHub Documents"


def open_folder(path: str | Path) -> bool:
    """Open *path* in the system file manager, creating it if needed."""
    folder = Path(path).expanduser()
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False
    resolved = folder.resolve()
    try:
        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(resolved))):
            return True
    except Exception:
        pass
    try:
        if sys.platform == "win32":
            os.startfile(str(resolved))  # type: ignore[attr-defined]
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(resolved)])
            return True
        subprocess.Popen(["xdg-open", str(resolved)])
        return True
    except Exception:
        return False


def open_file_externally(path: str | Path) -> bool:
    target = Path(path).expanduser()
    if not target.exists():
        return False
    try:
        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.resolve()))):
            return True
    except Exception:
        pass
    try:
        if sys.platform == "win32":
            os.startfile(str(target.resolve()))  # type: ignore[attr-defined]
            return True
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([opener, str(target.resolve())])
        return True
    except Exception:
        return False


def _safe_name(value: str, fallback: str = "untitled") -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", str(value or "")).strip(" .-")
    name = re.sub(r"\s+", " ", name).strip()
    return (name[:96] or fallback)


def _unique_path(folder: Path, stem: str, suffix: str) -> Path:
    candidate = folder / f"{stem}{suffix}"
    index = 2
    while candidate.exists():
        candidate = folder / f"{stem}-{index}{suffix}"
        index += 1
    return candidate


def _human_size(size: int) -> str:
    value = float(max(0, int(size)))
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} GB"


def _fmt_mtime(timestamp: float) -> str:
    try:
        return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")
    except (OSError, OverflowError, ValueError):
        return "-"


# --------------------------------------------------------------------------
# in-app documentation pages
# --------------------------------------------------------------------------
DOC_TOPICS: list[tuple[str, str]] = [
    ("Getting started", """# Getting started

**InsightHub {ws}** is the native Windows investigation desk powered by the
**Ominis OSINT Identity Verification Engine {eng}**. It is a real Qt window
application: there is no embedded browser and no local web server.

## The workspace at a glance

- **Overview** - cards for the last run, detection summary and top leads.
- **Cases** - local case workspace with notes, pivots, timeline, sources,
  export, bundling and bundle verification.
- **Graph** - Maltego-style entity/link canvas built from the active case.
- **Results** - web results or username checks, with page-evidence signals.
- **Profiles** - detected/candidate profiles and their metadata.
- **Activity** - live run log from engines, StyxNet and the UI.
- **Documentation** - this offline guide.
- **Documenter** - the document archive and multi-tab editor.

## First run

1. Type a target in the top bar (name, handle, domain or phrase).
2. Choose a mode on the left: **Web search**, **Username** or **StyxNet**.
3. Press **Run** (or `Ctrl+Return`). Press `Esc` to stop a run.
4. Select any row in Results or Profiles to inspect the evidence on the right.

No key is needed for local web search and username checks. StyxNet is
optional and is only used when you select the StyxNet mode.
"""),
    ("Running investigations", """# Running investigations

## Modes

- **Web search** scrapes DuckDuckGo and Bing locally (or SerpBase when a key
  is configured), then reads the top result pages to confirm profiles.
- **Username** sweeps the 12,500-source platform catalog and inspects live
  pages. Use **Reliable curated sources only**, platform/category filters and
  **Live pages to inspect** to control the sweep.
- **StyxNet** streams live progress, ETA, results and candidate profiles from
  WinterGate's engine pool. Results appear while the run is still active.

## Reading results

Rows are tinted by evidence strength. A checked miss stays neutral so
confirmed matches stand out. The Inspector explains each signal (page
metadata, canonical URL, redirect, structured data, page content, URL shape or
StyxNet candidate). Confidence is not a probability; treat anything below 70
as a lead to verify.

## Stopping a run

Press **Stop** or `Esc`. The streaming request is cancelled through a shared
cancel check and the UI stops accepting live updates immediately.
"""),
    ("Cases workspace", """# Cases workspace

The **Cases** tab keeps local investigations together in a workspace folder
(default `Documents\\InsightHub Cases`).

- **New case** creates a case folder with `case.json`.
- **Add run** (or the toggle **Auto-create case for runs**) imports the
  finished run, including a durable `sources/` snapshot. The toggle is **off by
  default**: turn it on only if you want every completed run saved into a case
  automatically (the active case, or a new case named after the target).
- **Import report...** imports an existing Ominis JSON report (UTF-8 with or
  without a BOM).
- **Notes**, **Pivots**, **Timeline**, **Sources**, **Entities** and
  **Documents** show the active case. Entities captures handles, domains,
  emails, phones, URLs, IP addresses, wallets and account IDs. Documents
  attached to the case are copied into `documents/` and linked in `case.json`.
- **Export report** writes JSON, Markdown and HTML; **Export JSON** writes the
  full case document; **Bundle case...** packages the case, sources and
  attached documents with a SHA-256 manifest; **Verify bundle...** checks one
  offline.

Case data stays local. Bundles are consistency manifests, not sender
authentication. Right-click a row, case, entity or document for quick actions
(copy, open, pivot, attach, export).
"""),
    ("Entity graph", """# Entity graph

The **Graph** tab renders the active case as an interactive entity/link
canvas.

- Nodes are colour-coded: profiles, handles, domains, emails, phones,
  records, clusters and source queries.
- **Drag** nodes to arrange them; scroll to **zoom**; drag the background to
  **pan**.
- Use the search box and the node-type filter to focus the graph.
- Single-click a node to read its details and relationships in the
  **Inspector**.
- **Double-click** a node to load it as the next investigation target.
- **Re-layout** recalculates positions, **Fit** centres the graph, and
  **Export PNG...** saves an image.

The same deterministic graph is available from the CLI:
`ominis case graph CASE --format html|json --out FILE`.
"""),
    ("Documenter station", """# Documentation and Documenter

## Documentation center

This tab is the offline guide bundled with InsightHub. Use the search box to
filter topics; selecting a topic renders the page on the right. **Open online
docs** opens the GitHub repository and **Open Documenter** switches to the
document station.

## Documenter station

The **Documenter** tab is a modular documentation workspace with three pages:

- **Document Archive** - browse a documents folder. Create documents and
  folders, import files, rename, delete, copy paths, open items externally and
  preview text, Markdown or HTML in the preview pane. **Use case folder**
  switches the station to the active case's `documents/` folder.
- **Documenter** - a multi-tab editor. Every tab has a file name, a type
  (`md`, `txt`, `html`, `json`, `csv`, `log`), a live word/character count and
  a saved/unsaved indicator. Buttons: **New document**, **Open file...**,
  **Insert template...** (case brief, timeline, entity profile, evidence log,
  findings report), **Save**, **Save as...**, **Save all**, **Export HTML...**
  and **Close tab**.
- **Bundles** - bundle management and exploration. **Create bundle...** packs
  every file in the documents folder into a ZIP with `bundle.json` and
  `SHA256SUMS.txt`. **Browse... / Load** opens an existing bundle to inspect
  its manifest, checksums and entries in a table with a text preview.
  **Verify bundle** re-checks every checksum; **Extract selected...**,
  **Extract all...** and **Import to documents** safely extract only verified
  entries; **Open externally**, **Copy bundle path** and **Open bundle folder**
  help you work with the archive. Unsafe paths are rejected and nothing is
  extracted unless you ask.

Documents are written as UTF-8 in the shared documents folder shown at the
top of the Documenter page. Change the folder from the archive page
(**Change folder...**); the editor and bundle source follow it.
"""),
    ("Reports and output", """# Reports and output

Completed runs write the formats selected under **Case file > Output** (`txt`,
`json`, `md`, optionally `csv` and `html`) into the report folder. Turn off
**Save report files** to keep results in the window only.

- **Open report folder** (`Ctrl+O`, File menu) opens the folder containing the
  last run's reports. If no run has written files yet, it opens the folder
  selected in the case panel (creating it if needed) and reports the result in
  the status bar.
- **Open folder** on the Cases tab opens the active case folder.
- Documents attached with **Attach to case** (in the Documenter, Document
  Archive, Bundles page or Cases > Documents) are copied into `documents/`
  inside the active case folder and included in case bundles.
"""),
    ("Updates and installers", """# Updates and installers

## Updating

- **CLI:** `ominis --update` (short `ominis -up`, or `ominis update`) checks
  PyPI and the GitHub release feed and upgrades the installed environment with
  pip. `--timeout` and `--use-env-proxy` are optional.
- **InsightHub:** **Help > Check for updates...** checks the GitHub release
  feed, downloads the new installer (or portable archive), verifies its
  SHA-256 when a checksum is published, and offers **Restart now**, **Later**
  or **Exit without installing**. If you choose Later, use **Help > Restart to
  update...** or the status-bar pill when you are ready; closing with a pending
  update asks again.
- A quiet update check runs a few seconds after launch. Set the environment
  variable `INSIGHTHUB_DISABLE_UPDATE_CHECK=1` to disable it.

## Which installer is which?

- `Ominis-OSINT-CLI-<version>-win64-setup.exe` installs the **command line
  suite** (per-user Python environment and the `ominis` command).
- `InsightHub-Workstation-<version>-win64-setup.exe` installs this **desktop
  application** (`InsightHub.exe`). The portable zip contains the same exe.

The pip alternative for the CLI is `python -m pip install ominis-osint-suite`.
"""),
    ("Keyboard shortcuts", """# Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl+Return` | Run investigation |
| `Esc` | Stop the current run |
| `Ctrl+O` | Open report folder |
| `Ctrl+N` | New case |
| `F5` | Refresh case list |
| `Ctrl+Shift+A` | Add current run to the active case |
| `Ctrl+G` | Refresh case graph |
| `Ctrl+D` | Environment check (doctor) |
| `Ctrl+L` | Clear session |
| `F1` | Detection signals reference |
| `Ctrl+Q` | Exit InsightHub |

The **Docs** menu switches to the Documentation center or Documenter, starts
a new document, opens the documents folder or switches to the active case's
documents folder.

## Mouse and clipboard

- Right-click a row in Results or Profiles for quick actions: inspect, open
  link, copy link/title/row details or use it as the next target.
- Right-click the case list, entity list, pivot list, attached documents,
  document archive or bundle entries for the same kind of quick actions.
- Text in the Inspector, previews, documentation, notes, panel paths and
  status details can be selected with the mouse and copied; standard
  `Ctrl+C` / `Ctrl+V` works in every text field, and `Ctrl+C` copies selected
  table rows.
"""),
    ("Troubleshooting", """# Troubleshooting

- **StyxNet asks for a key:** request one in the WinterGate Discord. A key can
  be saved under **Tools > StyxNet settings...** or supplied through
  `STYXNET_ACCESS_KEY` / `OMINIS_STYXNET_KEY`.
- **Proxies are ignored:** environment proxies are opt-in. Enable the proxy
  pool and **Use system proxy environment** in the case panel, or pass
  `--use-env-proxy` to the CLI.
- **Open report folder shows no reports:** run an investigation with at least
  one format enabled, or choose an existing output folder in the case panel.
- **Update did not restart:** the downloaded update stays ready behind
  **Help > Restart to update...** until you restart or exit InsightHub.
- **Run diagnostics:** **Tools > Environment check...** (`Ctrl+D`) checks the
  engine, case workspace, platform catalog, imports, TLS, HTTPS, key and
  quota.

## About

InsightHub {ws} bundles Ominis engine {eng}. MIT licensed; maintained by
AnonCatalyst with the WinterGate Intelligence Collective. The build is
unsigned and no signing is claimed.
"""),
]


class DocumentationPanel(QWidget):
    """Offline documentation browser with topic search."""

    documenterRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._folder = default_documents_folder()
        self._visible: list[int] = []
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        top = QFrame()
        top.setObjectName("Card")
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(12, 10, 12, 10)
        top_layout.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(SectionTitle("DOCUMENTATION CENTER"))
        head.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search documentation...")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(280)
        self.search.textChanged.connect(self._apply_filter)
        head.addWidget(self.search)
        top_layout.addLayout(head)
        hint = QLabel(
            f"Offline guide for InsightHub {workstation_version} and Ominis "
            f"engine {engine_version}. Choose a topic on the left, or search "
            "above.")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        top_layout.addWidget(hint)
        links = QHBoxLayout()
        links.setSpacing(8)
        self.online_btn = QPushButton("Open online docs")
        self.online_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(DOCS_URL)))
        self.documenter_btn = QPushButton("Open Documenter")
        self.documenter_btn.setToolTip(
            "Switch to the Documenter station (document archive and editor)")
        self.documenter_btn.clicked.connect(self.documenterRequested.emit)
        self.folder_btn = QPushButton("Open documents folder")
        self.folder_btn.clicked.connect(self._open_documents_folder)
        for button in (self.online_btn, self.documenter_btn, self.folder_btn):
            links.addWidget(button)
        links.addStretch(1)
        top_layout.addLayout(links)
        root.addWidget(top)

        body = QSplitter(Qt.Orientation.Horizontal)
        body.setChildrenCollapsible(False)
        body.setHandleWidth(8)
        left = QFrame()
        left.setObjectName("Card")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(10, 10, 10, 10)
        left_layout.setSpacing(6)
        left_layout.addWidget(QLabel("Topics"))
        self.topics = QListWidget()
        self.topics.setMinimumWidth(190)
        self.topics.setMaximumWidth(260)
        self.topics.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.topics.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.topics.currentRowChanged.connect(self._show_topic)
        left_layout.addWidget(self.topics, 1)
        body.addWidget(left)

        right = QFrame()
        right.setObjectName("Card")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(10, 10, 10, 10)
        right_layout.setSpacing(6)
        self.caption = QLabel("")
        self.caption.setObjectName("SectionLabel")
        right_layout.addWidget(self.caption)
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        self.browser.setOpenLinks(True)
        self.browser.document().setDefaultStyleSheet(_DOC_CSS)
        right_layout.addWidget(self.browser, 1)
        body.addWidget(right)
        body.setStretchFactor(0, 0)
        body.setStretchFactor(1, 1)
        body.setSizes([230, 700])
        root.addWidget(body, 1)
        self._populate(0)

    def _rendered(self, markdown: str) -> str:
        return markdown.replace("{ws}", str(workstation_version)).replace(
            "{eng}", str(engine_version))

    def set_documents_folder(self, path: str | Path) -> None:
        self._folder = Path(path).expanduser()

    def _open_documents_folder(self) -> None:
        open_folder(self._folder)

    def _apply_filter(self, text: str = "") -> None:
        self._populate(0)

    def _populate(self, select: int = 0) -> None:
        query = self.search.text().strip().casefold()
        self.topics.blockSignals(True)
        self.topics.clear()
        self._visible = []
        for index, (title, markdown) in enumerate(DOC_TOPICS):
            hay = (title + "\n" + self._rendered(markdown)).casefold()
            if query and query not in hay:
                continue
            self._visible.append(index)
            item = QListWidgetItem(title)
            item.setData(Qt.ItemDataRole.UserRole, index)
            self.topics.addItem(item)
        self.topics.blockSignals(False)
        if not self._visible:
            self._visible = [-1]
            placeholder = QListWidgetItem("No topics match this search")
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            placeholder.setData(Qt.ItemDataRole.UserRole, -1)
            self.topics.addItem(placeholder)
            self.topics.setCurrentRow(0)
            self.caption.setText("No results")
            self.browser.setPlainText(
                "No documentation topics match your search. Clear the search "
                "box to see every topic.")
            return
        row = min(max(0, select), len(self._visible) - 1)
        self.topics.setCurrentRow(row)
        self._show_topic(row)

    def _show_topic(self, row: int) -> None:
        if row < 0 or row >= len(self._visible):
            return
        index = self._visible[row]
        if index < 0:
            return
        title, markdown = DOC_TOPICS[index]
        self.caption.setText(title)
        self.browser.setMarkdown(self._rendered(markdown))
        self.browser.verticalScrollBar().setValue(0)


# --------------------------------------------------------------------------
# Documenter templates
# --------------------------------------------------------------------------
DOC_TEMPLATES: dict[str, str] = {
    "Case brief": (
        "# Case Brief\n\n"
        "**Case:** \n**Analyst:** \n**Date:** {date}\n\n"
        "## Objective\n\n\n"
        "## Scope and authority\n\n\n"
        "## Key entities\n\n- \n\n"
        "## Findings\n\n\n"
        "## Next steps\n\n- \n"
    ),
    "Timeline": (
        "# Timeline of Events\n\n"
        "| Date (UTC) | Event | Source / evidence |\n"
        "| --- | --- | --- |\n"
        "| {date} |  |  |\n"
    ),
    "Entity profile": (
        "# Entity Profile: <name>\n\n"
        "- **Type:** handle / domain / email / person\n"
        "- **Primary identifier:** \n"
        "- **Platforms:** \n"
        "- **Confidence:** \n\n"
        "## Evidence\n\n\n"
        "## Related entities\n\n- \n"
    ),
    "Evidence log": (
        "# Evidence Log\n\n"
        "| # | Collected (UTC) | Item | Source URL / path | SHA-256 | Notes |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| 1 | {date} |  |  |  |  |\n"
    ),
    "Findings report": (
        "# Findings Report\n\n"
        "**Subject:** \n**Prepared:** {date}\n\n"
        "## Executive summary\n\n\n"
        "## Method\n\n\n"
        "## Findings\n\n1. \n\n"
        "## Limitations\n\n\n"
        "## Recommendations\n\n- \n"
    ),
}


# --------------------------------------------------------------------------
# Document Archive (file browser + preview)
# --------------------------------------------------------------------------
class DocumentArchivePanel(QWidget):
    """Browse, preview and manage documents in a local folder."""

    openDocumentRequested = Signal(str)
    folderChanged = Signal(str)
    statusMessage = Signal(str)
    caseDocumentAttached = Signal(str)

    def __init__(self, folder: str | Path | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._root = Path(folder).expanduser() if folder else default_documents_folder()
        self.folder = self._root
        self._active_case = ""
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        top = QFrame()
        top.setObjectName("Card")
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(12, 10, 12, 10)
        top_layout.setSpacing(8)
        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        path_row.addWidget(QLabel("Documents folder"))
        self.path_label = QLabel("")
        self.path_label.setObjectName("Hint")
        self.path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.path_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.path_label.setMinimumWidth(0)
        path_row.addWidget(self.path_label, 1)
        top_layout.addLayout(path_row)

        info_row = QHBoxLayout()
        info_row.setSpacing(8)
        self.info_label = QLabel("")
        self.info_label.setObjectName("Hint")
        self.info_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.info_label.setMinimumWidth(0)
        info_row.addWidget(self.info_label, 1)
        self.up_btn = QPushButton("Up")
        self.up_btn.setToolTip("Go to the parent folder")
        self.up_btn.clicked.connect(self.go_up)
        self.change_btn = QPushButton("Change folder...")
        self.change_btn.setToolTip("Choose a different documents folder")
        self.change_btn.clicked.connect(self._choose_folder)
        self.open_folder_btn = QPushButton("Open folder")
        self.open_folder_btn.setToolTip("Open the current folder in the system file manager")
        self.open_folder_btn.clicked.connect(self.open_current_folder)
        for button in (self.up_btn, self.change_btn, self.open_folder_btn):
            info_row.addWidget(button)
        top_layout.addLayout(info_row)

        actions = QGridLayout()
        actions.setHorizontalSpacing(6)
        actions.setVerticalSpacing(6)
        self.new_doc_btn = QPushButton("New document")
        self.new_doc_btn.setToolTip("Create a Markdown document in this folder and open it in the editor")
        self.new_doc_btn.clicked.connect(lambda: self.new_document())
        self.new_folder_btn = QPushButton("New folder...")
        self.new_folder_btn.clicked.connect(self._new_folder_dialog)
        self.import_btn = QPushButton("Import files...")
        self.import_btn.setToolTip("Copy files into the current documents folder")
        self.import_btn.clicked.connect(self._import_dialog)
        self.case_btn = QPushButton("Use case folder")
        self.case_btn.setToolTip("Use the active case's documents folder")
        self.case_btn.setEnabled(False)
        self.case_btn.clicked.connect(self.use_case_folder)
        self.rename_btn = QPushButton("Rename...")
        self.rename_btn.clicked.connect(self._rename_dialog)
        self.delete_btn = QPushButton("Delete")
        self.delete_btn.clicked.connect(self._delete_dialog)
        self.external_btn = QPushButton("Open externally")
        self.external_btn.clicked.connect(self._open_external)
        self.copy_btn = QPushButton("Copy path")
        self.copy_btn.clicked.connect(self._copy_path)
        self.attach_btn = QPushButton("Attach to case")
        self.attach_btn.setObjectName("Primary")
        self.attach_btn.setToolTip(
            "Copy the selected document into the active case's documents/ folder and link it in case.json")
        self.attach_btn.setEnabled(False)
        self.attach_btn.clicked.connect(lambda: self.attach_selected())
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh)
        archive_buttons = (
            self.new_doc_btn, self.new_folder_btn, self.import_btn,
            self.case_btn, self.rename_btn, self.delete_btn,
            self.external_btn, self.copy_btn,
        )
        for index, button in enumerate(archive_buttons):
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setMinimumWidth(0)
            button.setMinimumHeight(32)
            button.setStyleSheet("QPushButton { padding: 7px 8px; }")
            actions.addWidget(button, index // 4, index % 4)
        for button in (self.attach_btn, self.refresh_btn):
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setMinimumWidth(0)
            button.setMinimumHeight(32)
            button.setStyleSheet("QPushButton { padding: 7px 8px; }")
        actions.addWidget(self.attach_btn, 2, 0, 1, 2)
        actions.addWidget(self.refresh_btn, 2, 2, 1, 2)
        for column in range(4):
            actions.setColumnStretch(column, 1)
        top_layout.addLayout(actions)
        root.addWidget(top)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(8)
        left = QFrame()
        left.setObjectName("Card")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(8, 8, 8, 8)
        left_layout.setSpacing(6)
        left_layout.addWidget(SectionTitle("DOCUMENT ARCHIVE"))
        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Name", "Type", "Modified", "Size"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, header.ResizeMode.Stretch)
        for col in (1, 2, 3):
            header.setSectionResizeMode(col, header.ResizeMode.ResizeToContents)
        self.tree.setMinimumWidth(300)
        self.tree.itemSelectionChanged.connect(self._update_preview)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        left_layout.addWidget(self.tree, 1)
        hint = QLabel(
            "Double-click a folder to open it; double-click a document to edit "
            "it. Select an item to preview it here.")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        left_layout.addWidget(hint)
        split.addWidget(left)

        right = QFrame()
        right.setObjectName("Card")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(10, 10, 10, 10)
        right_layout.setSpacing(6)
        self.preview_title = QLabel("Preview")
        self.preview_title.setObjectName("SectionLabel")
        right_layout.addWidget(self.preview_title)
        self.preview_meta = QLabel("Select a document to preview it.")
        self.preview_meta.setObjectName("Hint")
        self.preview_meta.setWordWrap(True)
        right_layout.addWidget(self.preview_meta)
        self.preview = QTextBrowser()
        self.preview.setOpenExternalLinks(True)
        self.preview.document().setDefaultStyleSheet(_DOC_CSS)
        right_layout.addWidget(self.preview, 1)
        split.addWidget(right)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        split.setSizes([430, 420])
        root.addWidget(split, 1)
        self.set_folder(self._root, root=self._root, create=False)

    # -- folder management ------------------------------------------------
    def set_folder(self, path: str | Path, *, root: str | Path | None = None,
                   create: bool = True) -> None:
        folder = Path(path).expanduser()
        if create:
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                self.statusMessage.emit(f"Could not create documents folder: {exc}")
                return
        self._root = Path(root).expanduser() if root is not None else folder
        self.folder = folder
        self.path_label.setText(str(folder))
        self.path_label.setToolTip(str(folder))
        self.refresh()
        self.folderChanged.emit(str(folder))

    def set_active_case(self, case_path: str | Path | None) -> None:
        self._active_case = str(case_path or "")
        exists = bool(self._active_case) and Path(self._active_case).exists()
        self.case_btn.setEnabled(exists)
        self.attach_btn.setEnabled(exists)
        if exists:
            folder = Path(self._active_case).resolve().parent / "documents"
            self.case_btn.setToolTip(
                f"Use the active case's documents folder:\n{folder}")
            self.attach_btn.setToolTip(
                f"Attach the selected document to the active case:\n{folder}")
        else:
            self.case_btn.setToolTip(
                "Use the active case's documents folder (open a case first)")
            self.attach_btn.setToolTip(
                "Attach the selected document to the active case (open a case first)")

    def attach_selected(self, case_path: str | Path | None = None) -> dict[str, Any] | None:
        case = str(case_path or self._active_case or "")
        path = self._selected_path()
        if not case or not Path(case).exists():
            self.statusMessage.emit("Open a case first to attach documents to it.")
            return None
        if path is None or not path.is_file():
            self.statusMessage.emit("Select a document to attach first.")
            return None
        try:
            result = case_mod.attach_document(case, path, title=path.stem)
        except (OSError, ValueError) as exc:
            self.statusMessage.emit(f"Could not attach document: {exc}")
            return None
        title = str((result.get("entry") or {}).get("title") or path.name)
        self.statusMessage.emit(
            f"Attached '{title}' to case {Path(case).parent.name}")
        self.caseDocumentAttached.emit(str(result.get("document_path") or path))
        return result

    def use_case_folder(self) -> None:
        if not self._active_case or not Path(self._active_case).exists():
            self.statusMessage.emit("Open a case first to use its documents folder.")
            return
        folder = Path(self._active_case).resolve().parent / "documents"
        self.set_folder(folder, root=folder)
        self.statusMessage.emit(f"Documents folder set to {folder}")

    def _choose_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Choose documents folder", str(self.folder))
        if chosen:
            self.set_folder(chosen, root=chosen)
            self.statusMessage.emit(f"Documents folder: {chosen}")

    def go_up(self) -> None:
        if self.folder == self._root or self.folder.parent == self.folder:
            return
        try:
            self.folder.resolve().relative_to(self._root.resolve())
        except ValueError:
            return
        self.set_folder(self.folder.parent, root=self._root)

    def open_current_folder(self) -> bool:
        opened = open_folder(self.folder)
        self.statusMessage.emit(
            f"Opened documents folder: {self.folder}" if opened
            else f"Could not open {self.folder}")
        return opened

    # -- listing and preview ---------------------------------------------
    def refresh(self) -> None:
        self.tree.clear()
        if self.folder.is_dir():
            try:
                entries = sorted(
                    self.folder.iterdir(),
                    key=lambda p: (not p.is_dir(), p.name.casefold()))
            except OSError as exc:
                self.statusMessage.emit(f"Could not read documents folder: {exc}")
                entries = []
        else:
            entries = []
        files = 0
        dirs = 0
        for entry in entries:
            try:
                is_dir = entry.is_dir()
                stat = entry.stat()
            except OSError:
                continue
            if is_dir:
                dirs += 1
                kind = "Folder"
                size = ""
            else:
                files += 1
                kind = entry.suffix.lower().lstrip(".").upper() or "File"
                size = _human_size(stat.st_size)
            item = QTreeWidgetItem(
                [entry.name, kind, _fmt_mtime(stat.st_mtime), size])
            item.setData(0, Qt.ItemDataRole.UserRole, str(entry))
            item.setData(0, Qt.ItemDataRole.UserRole + 1, is_dir)
            item.setTextAlignment(3, Qt.AlignmentFlag.AlignRight |
                                  Qt.AlignmentFlag.AlignVCenter)
            if is_dir:
                item.setForeground(0, QColor(theme.GOLD))
            item.setToolTip(0, str(entry))
            self.tree.addTopLevelItem(item)
        if not entries:
            placeholder = QTreeWidgetItem(
                ["No documents yet", "", "", ""])
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            self.tree.addTopLevelItem(placeholder)
        self.info_label.setText(
            f"{dirs} folder(s), {files} file(s) in {self.folder.name or self.folder}")
        self.info_label.setToolTip(str(self.folder))
        self.up_btn.setEnabled(self.folder != self._root)
        if not self.tree.selectedItems():
            self.preview_title.setText("Preview")
            self.preview_meta.setText("Select a document to preview it.")
            self.preview.clear()

    def _selected_path(self) -> Path | None:
        items = self.tree.selectedItems()
        if not items:
            return None
        data = items[0].data(0, Qt.ItemDataRole.UserRole)
        return Path(str(data)) if data else None

    def _select_path(self, path: str | Path) -> None:
        target = str(Path(path))
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            if item.data(0, Qt.ItemDataRole.UserRole) == target:
                self.tree.setCurrentItem(item)
                self.tree.scrollToItem(item)
                return

    def _on_double_click(self, item: QTreeWidgetItem, _column: int) -> None:
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return
        target = Path(str(data))
        if target.is_dir():
            self.set_folder(target, root=self._root)
        elif target.is_file():
            self.openDocumentRequested.emit(str(target))

    def _tree_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        if item is None:
            return
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return
        self.tree.setCurrentItem(item)
        path = Path(str(data))
        is_dir = path.is_dir()
        can_attach = (not is_dir) and bool(self._active_case) \
            and Path(self._active_case).exists()
        menu = QMenu(self)
        open_item = menu.addAction("Open folder" if is_dir else "Open in editor")
        attach = menu.addAction("Attach to case")
        attach.setEnabled(can_attach)
        menu.addSeparator()
        rename = menu.addAction("Rename...")
        delete = menu.addAction("Delete")
        external = menu.addAction("Open externally")
        copy_path = menu.addAction("Copy path")
        menu.addSeparator()
        refresh = menu.addAction("Refresh")
        chosen = menu.exec(self.tree.viewport().mapToGlobal(pos))
        if chosen is open_item:
            if is_dir:
                self.set_folder(path, root=self._root)
            else:
                self.openDocumentRequested.emit(str(path))
        elif chosen is attach:
            self.attach_selected()
        elif chosen is rename:
            self._rename_dialog()
        elif chosen is delete:
            self._delete_dialog()
        elif chosen is external:
            self._open_external()
        elif chosen is copy_path:
            self._copy_path()
        elif chosen is refresh:
            self.refresh()

    def _update_preview(self) -> None:
        path = self._selected_path()
        if path is None or not path.exists():
            self.preview_title.setText("Preview")
            self.preview_meta.setText("Select a document to preview it.")
            self.preview.clear()
            return
        try:
            stat = path.stat()
        except OSError as exc:
            self.preview_title.setText(path.name)
            self.preview_meta.setText(f"Could not read: {exc}")
            self.preview.clear()
            return
        self.preview_title.setText(path.name)
        if path.is_dir():
            self.preview_meta.setText(
                f"Folder · modified {_fmt_mtime(stat.st_mtime)} · "
                "double-click to open")
            self.preview.setPlainText("")
            return
        self.preview_meta.setText(
            f"{path.name} · {_human_size(stat.st_size)} · modified "
            f"{_fmt_mtime(stat.st_mtime)} · {path.parent}")
        try:
            raw = path.read_bytes()[:262144]
        except OSError as exc:
            self.preview.setPlainText(f"Could not read file: {exc}")
            return
        if b"\x00" in raw[:2048]:
            self.preview.setPlainText(
                "Binary file - no text preview. Use Open externally to view it.")
            return
        text = raw.decode("utf-8-sig", errors="replace")
        suffix = path.suffix.lower()
        if suffix in (".md", ".markdown"):
            self.preview.setMarkdown(text)
        else:
            # HTML/source files are shown as plain text so previews never
            # render untrusted markup or fetch remote resources.
            self.preview.setPlainText(text)
        self.preview.verticalScrollBar().setValue(0)

    # -- actions ----------------------------------------------------------
    def new_document(self, name: str = "") -> Path:
        stem = _safe_name(name or "untitled", fallback="untitled")
        target = _unique_path(self.folder, stem, ".md")
        title = target.stem.replace("-", " ").replace("_", " ").title()
        try:
            target.write_text(f"# {title}\n\n", encoding="utf-8", newline="\n")
        except OSError as exc:
            self.statusMessage.emit(f"Could not create document: {exc}")
            return target
        self.refresh()
        self._select_path(target)
        self.statusMessage.emit(f"Created document: {target.name}")
        self.openDocumentRequested.emit(str(target))
        return target

    def create_folder(self, name: str) -> Path | None:
        clean = _safe_name(name, fallback="")
        if not clean:
            self.statusMessage.emit("Enter a folder name.")
            return None
        target = self.folder / clean
        try:
            target.mkdir(parents=False, exist_ok=False)
        except FileExistsError:
            self.statusMessage.emit(f"A folder or file named '{clean}' already exists.")
            return None
        except OSError as exc:
            self.statusMessage.emit(f"Could not create folder: {exc}")
            return None
        self.refresh()
        self.statusMessage.emit(f"Created folder: {clean}")
        return target

    def _new_folder_dialog(self) -> None:
        name, ok = QInputDialog.getText(self, "New folder", "Folder name:")
        if ok and name.strip():
            self.create_folder(name)

    def import_files(self, paths: list[str | Path]) -> list[Path]:
        copied: list[Path] = []
        for source in paths:
            src = Path(source).expanduser()
            if not src.is_file():
                continue
            target = _unique_path(self.folder, _safe_name(src.stem, "file"), src.suffix)
            try:
                shutil.copy2(src, target)
            except OSError as exc:
                self.statusMessage.emit(f"Could not import {src.name}: {exc}")
                continue
            copied.append(target)
        if copied:
            self.refresh()
            self._select_path(copied[0])
            self.statusMessage.emit(
                f"Imported {len(copied)} file(s) into {self.folder.name or self.folder}")
        return copied

    def _import_dialog(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Import files", str(Path.home()))
        if paths:
            self.import_files(list(paths))

    def rename_selected(self, new_name: str) -> Path | None:
        path = self._selected_path()
        if path is None or not path.exists():
            self.statusMessage.emit("Select a document or folder first.")
            return None
        clean = _safe_name(new_name, fallback="")
        if not clean or clean == path.name:
            return None
        target = path.parent / clean
        if target.exists():
            self.statusMessage.emit(f"'{clean}' already exists in this folder.")
            return None
        try:
            path.rename(target)
        except OSError as exc:
            self.statusMessage.emit(f"Could not rename: {exc}")
            return None
        self.refresh()
        self._select_path(target)
        self.statusMessage.emit(f"Renamed to {target.name}")
        return target

    def _rename_dialog(self) -> None:
        path = self._selected_path()
        if path is None:
            self.statusMessage.emit("Select a document or folder first.")
            return
        new_name, ok = QInputDialog.getText(
            self, "Rename", "New name:", text=path.name)
        if ok and new_name.strip():
            self.rename_selected(new_name.strip())

    def delete_selected(self) -> bool:
        path = self._selected_path()
        if path is None or not path.exists():
            self.statusMessage.emit("Select a document or folder first.")
            return False
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        except OSError as exc:
            self.statusMessage.emit(f"Could not delete: {exc}")
            return False
        self.refresh()
        self.statusMessage.emit(f"Deleted {path.name}")
        return True

    def _delete_dialog(self) -> None:
        path = self._selected_path()
        if path is None:
            self.statusMessage.emit("Select a document or folder first.")
            return
        detail = ("Delete this folder and everything inside it?"
                  if path.is_dir() else "Delete this document?")
        answer = QMessageBox.question(
            self, "Delete", f"{detail}\n\n{path.name}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            self.delete_selected()

    def _open_external(self) -> None:
        path = self._selected_path()
        if path is None:
            self.statusMessage.emit("Select a document or folder first.")
            return
        if open_file_externally(path):
            self.statusMessage.emit(f"Opened {path.name}")
        else:
            self.statusMessage.emit(f"Could not open {path.name}")

    def _copy_path(self) -> None:
        path = self._selected_path()
        if path is None:
            self.statusMessage.emit("Select a document or folder first.")
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(str(path))
        self.statusMessage.emit(f"Copied path: {path}")


# --------------------------------------------------------------------------
# Documenter editor (multi-tab)
# --------------------------------------------------------------------------
class _EditorTab(QWidget):
    """One open document inside the Documenter editor."""

    def __init__(self, *, filename: str = "", kind: str = "md",
                 text: str = "", path: Path | None = None) -> None:
        super().__init__()
        self.path: Path | None = Path(path).resolve() if path else None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(QLabel("File name"))
        self.filename = QLineEdit()
        self.filename.setPlaceholderText("document name (without extension)")
        self.filename.setText(filename)
        self.filename.setMinimumWidth(150)
        row.addWidget(self.filename, 1)
        self.kind = QComboBox()
        self.kind.addItems(["md", "txt", "html", "json", "csv", "log"])
        index = self.kind.findText(kind)
        if index < 0:
            self.kind.addItem(kind)
            index = self.kind.findText(kind)
        self.kind.setCurrentIndex(max(0, index))
        self.kind.setFixedWidth(86)
        row.addWidget(self.kind)
        self.count_label = QLabel("")
        self.count_label.setObjectName("Hint")
        self.count_label.setMinimumWidth(150)
        self.count_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.count_label)
        layout.addLayout(row)
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Write the document here...")
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.editor.setPlainText(text or "")
        layout.addWidget(self.editor, 1)
        self.status_label = QLabel("")
        self.status_label.setObjectName("Hint")
        self.status_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.status_label.setMinimumWidth(0)
        layout.addWidget(self.status_label)
        self.editor.textChanged.connect(self._update_count)
        self.editor.document().modificationChanged.connect(
            lambda _modified: self._update_status())
        self.filename.textEdited.connect(self._mark_dirty)
        self.kind.currentTextChanged.connect(lambda _kind: self._mark_dirty())
        self._update_count()
        self._update_status()

    def _mark_dirty(self, *_args: Any) -> None:
        self.editor.document().setModified(True)
        self._update_status()

    def _update_count(self) -> None:
        text = self.editor.toPlainText()
        words = len(text.split())
        self.count_label.setText(f"{words} words · {len(text)} chars")

    def _update_status(self) -> None:
        if self.path is not None:
            state = " · unsaved changes" if self.editor.document().isModified() else " · saved"
            self.status_label.setText(f"{self.path}{state}")
            self.status_label.setToolTip(str(self.path))
        else:
            self.status_label.setText(
                "Draft · not saved yet" if self.editor.document().isModified()
                or self.editor.toPlainText().strip() else "Not saved yet")
            self.status_label.setToolTip("")


class DocumenterEditorPanel(QWidget):
    """Multi-tab document editor with templates and HTML export."""

    statusMessage = Signal(str)
    documentSaved = Signal(str)
    caseDocumentAttached = Signal(str)

    def __init__(self, folder: str | Path | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.folder = Path(folder).expanduser() if folder else default_documents_folder()
        self._active_case = ""
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        top = QFrame()
        top.setObjectName("Card")
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(12, 10, 12, 10)
        top_layout.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(SectionTitle("DOCUMENTER"))
        row.addStretch(1)
        row.addWidget(QLabel("Save folder"))
        self.folder_label = QLabel("")
        self.folder_label.setObjectName("Hint")
        self.folder_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.folder_label.setMinimumWidth(0)
        self.folder_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.folder_label, 1)
        top_layout.addLayout(row)

        actions = QGridLayout()
        actions.setHorizontalSpacing(6)
        actions.setVerticalSpacing(6)
        self.new_btn = QPushButton("New document")
        self.new_btn.setToolTip("Open a new blank document tab")
        self.new_btn.clicked.connect(lambda: self.new_document())
        self.open_btn = QPushButton("Open file...")
        self.open_btn.setToolTip("Open a document from the documents folder")
        self.open_btn.clicked.connect(self._open_dialog)
        self.template_btn = QPushButton("Insert template...")
        self.template_btn.setToolTip("Insert a case brief, timeline, entity profile, evidence log or findings report")
        self.template_btn.clicked.connect(self._show_template_menu)
        self.save_btn = QPushButton("Save")
        self.save_btn.setToolTip("Save the current document")
        self.save_btn.clicked.connect(lambda: self.save_tab())
        self.save_as_btn = QPushButton("Save as...")
        self.save_as_btn.clicked.connect(self._save_as_dialog)
        self.save_all_btn = QPushButton("Save all")
        self.save_all_btn.setToolTip("Save every document tab that has a file name or saved path")
        self.save_all_btn.clicked.connect(lambda: self.save_all())
        self.export_btn = QPushButton("Export HTML...")
        self.export_btn.setToolTip("Export the current document as a standalone HTML page")
        self.export_btn.clicked.connect(self._export_html_dialog)
        self.close_btn = QPushButton("Close tab")
        self.close_btn.clicked.connect(lambda: self.close_tab(self.tabs.currentIndex()))
        self.attach_btn = QPushButton("Attach to case")
        self.attach_btn.setObjectName("Primary")
        self.attach_btn.setToolTip(
            "Save this document and attach a copy to the active case's documents/ folder")
        self.attach_btn.setEnabled(False)
        self.attach_btn.clicked.connect(lambda: self.attach_current())
        editor_buttons = (
            self.new_btn, self.open_btn, self.template_btn, self.save_btn,
            self.save_as_btn, self.save_all_btn, self.export_btn, self.close_btn,
        )
        for index, button in enumerate(editor_buttons):
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setMinimumWidth(0)
            button.setMinimumHeight(32)
            button.setStyleSheet("QPushButton { padding: 7px 8px; }")
            actions.addWidget(button, index // 4, index % 4)
        self.attach_btn.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.attach_btn.setMinimumWidth(0)
        self.attach_btn.setMinimumHeight(32)
        self.attach_btn.setStyleSheet("QPushButton { padding: 7px 8px; }")
        actions.addWidget(self.attach_btn, 2, 0, 1, 4)
        for column in range(4):
            actions.setColumnStretch(column, 1)
        top_layout.addLayout(actions)
        root.addWidget(top)

        card = QFrame()
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(8, 8, 8, 8)
        card_layout.setSpacing(4)
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        card_layout.addWidget(self.tabs, 1)
        self.empty_hint = QLabel(
            "No documents open. Use New document, Open file..., or Insert "
            "template... to start writing.")
        self.empty_hint.setObjectName("Hint")
        self.empty_hint.setWordWrap(True)
        card_layout.addWidget(self.empty_hint)
        root.addWidget(card, 1)
        self.set_folder(self.folder, create=False)
        self.new_document()

    # -- folder / case ----------------------------------------------------
    def set_folder(self, path: str | Path, *, create: bool = True) -> None:
        folder = Path(path).expanduser()
        if create:
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
        self.folder = folder
        self.folder_label.setText(str(folder))
        self.folder_label.setToolTip(str(folder))

    def set_active_case(self, case_path: str | Path | None) -> None:
        self._active_case = str(case_path or "")
        exists = bool(self._active_case) and Path(self._active_case).exists()
        self.attach_btn.setEnabled(exists)
        if exists:
            folder = Path(self._active_case).resolve().parent / "documents"
            self.attach_btn.setToolTip(
                f"Save this document and attach a copy to the active case:\n{folder}")
        else:
            self.attach_btn.setToolTip(
                "Save this document and attach a copy to the active case (open a case first)")

    def attach_current(self, case_path: str | Path | None = None,
                       *, index: int | None = None) -> dict[str, Any] | None:
        case = str(case_path or self._active_case or "")
        if not case or not Path(case).exists():
            self.statusMessage.emit("Open a case first to attach documents to it.")
            return None
        tab = self._tab(index)
        if tab is None:
            self.statusMessage.emit("No document tab to attach.")
            return None
        saved = self.save_tab(index) if tab.path is None else tab.path
        if saved is None:
            return None
        try:
            result = case_mod.attach_document(
                case, saved, title=tab.filename.text().strip() or saved.stem)
        except (OSError, ValueError) as exc:
            self.statusMessage.emit(f"Could not attach document: {exc}")
            return None
        title = str((result.get("entry") or {}).get("title") or saved.name)
        self.statusMessage.emit(
            f"Attached '{title}' to case {Path(case).parent.name}")
        self.caseDocumentAttached.emit(
            str(result.get("document_path") or saved))
        return result

    # -- tabs -------------------------------------------------------------
    def _tab(self, index: int | None = None) -> _EditorTab | None:
        if self.tabs.count() == 0:
            return None
        if index is None:
            index = self.tabs.currentIndex()
        if index < 0 or index >= self.tabs.count():
            return None
        widget = self.tabs.widget(index)
        return widget if isinstance(widget, _EditorTab) else None

    def _sync_empty_hint(self) -> None:
        self.empty_hint.setVisible(self.tabs.count() == 0)

    def new_document(self, *, filename: str = "", kind: str = "md",
                     text: str = "", path: str | Path | None = None,
                     focus: bool = True) -> _EditorTab:
        tab = _EditorTab(filename=filename, kind=kind, text=text,
                         path=Path(path) if path else None)
        title = filename or (Path(path).name if path else f"Document {self.tabs.count() + 1}")
        index = self.tabs.addTab(tab, title)
        self.tabs.setCurrentIndex(index)
        self._sync_empty_hint()
        if focus:
            tab.editor.setFocus()
        return tab

    def open_document(self, file_path: str | Path) -> _EditorTab | None:
        path = Path(file_path).expanduser()
        try:
            path = path.resolve()
        except OSError:
            pass
        if not path.is_file():
            self.statusMessage.emit(f"Document not found: {path}")
            return None
        for index in range(self.tabs.count()):
            tab = self._tab(index)
            if tab is not None and tab.path == path:
                self.tabs.setCurrentIndex(index)
                return tab
        try:
            raw = path.read_bytes()
        except OSError as exc:
            self.statusMessage.emit(f"Could not open {path.name}: {exc}")
            return None
        if b"\x00" in raw[:2048]:
            self.statusMessage.emit(
                f"{path.name} looks like a binary file; open it externally instead.")
            return None
        text = raw.decode("utf-8-sig", errors="replace")
        kind = path.suffix.lower().lstrip(".") or "txt"
        tab = self.new_document(
            filename=path.stem, kind=kind, text=text, path=path, focus=False)
        index = self.tabs.indexOf(tab)
        self.tabs.setTabText(index, path.name)
        self.tabs.setTabToolTip(index, str(path))
        tab.editor.document().setModified(False)
        tab._update_status()
        self.statusMessage.emit(f"Opened {path.name}")
        return tab

    def _open_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open document", str(self.folder),
            "Documents (*.md *.markdown *.txt *.html *.htm *.json *.csv *.log);;All files (*)")
        if path:
            self.open_document(path)

    def save_tab(self, index: int | None = None, *,
                 path: str | Path | None = None) -> Path | None:
        if index is None:
            index = self.tabs.currentIndex()
        tab = self._tab(index)
        if tab is None:
            self.statusMessage.emit("No document tab to save.")
            return None
        target = Path(path).expanduser() if path else None
        if target is None:
            if tab.path is not None:
                target = tab.path
            else:
                raw_name = tab.filename.text().strip()
                if not raw_name:
                    QMessageBox.warning(
                        self, "Documenter",
                        "Enter a file name before saving this document.")
                    self.statusMessage.emit("Enter a file name before saving.")
                    return None
                kind = (tab.kind.currentText().strip().lower() or "md").lstrip(".")
                target = self.folder / f"{_safe_name(raw_name)}{'' if raw_name.endswith('.' + kind) else '.' + kind}"
        else:
            target = target.resolve() if target.is_absolute() else (Path.cwd() / target).resolve()
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(tab.editor.toPlainText(), encoding="utf-8", newline="\n")
        except OSError as exc:
            QMessageBox.critical(
                self, "Documenter", f"Could not save {target}:\n{exc}")
            self.statusMessage.emit(f"Could not save {target.name}: {exc}")
            return None
        tab.path = target.resolve()
        suffix = tab.path.suffix.lower().lstrip(".")
        tab.filename.setText(tab.path.stem)
        if suffix and tab.kind.findText(suffix) < 0:
            tab.kind.addItem(suffix)
        if suffix and tab.kind.findText(suffix) >= 0:
            tab.kind.blockSignals(True)
            tab.kind.setCurrentText(suffix)
            tab.kind.blockSignals(False)
        tab.editor.document().setModified(False)
        tab._update_status()
        self.tabs.setTabText(index, tab.path.name)
        self.tabs.setTabToolTip(index, str(tab.path))
        self.statusMessage.emit(f"Saved {tab.path.name} to {tab.path.parent}")
        self.documentSaved.emit(str(tab.path))
        return tab.path

    def _save_as_dialog(self) -> None:
        tab = self._tab()
        if tab is None:
            return
        stem = _safe_name(tab.filename.text() or "untitled")
        kind = tab.kind.currentText().strip().lower() or "md"
        start_dir = tab.path.parent if tab.path else self.folder
        suggested = start_dir / f"{stem}.{kind}"
        path, _ = QFileDialog.getSaveFileName(
            self, "Save document as", str(suggested),
            "Documents (*.md *.txt *.html *.json *.csv *.log);;All files (*)")
        if path:
            self.save_tab(path=path)

    def save_all(self) -> int:
        saved = 0
        skipped = 0
        for index in range(self.tabs.count()):
            tab = self._tab(index)
            if tab is None:
                continue
            if tab.path is not None:
                if self.save_tab(index) is not None:
                    saved += 1
            elif tab.filename.text().strip() and tab.editor.toPlainText().strip():
                if self.save_tab(index) is not None:
                    saved += 1
            elif tab.editor.toPlainText().strip():
                skipped += 1
        if saved:
            suffix = f" ({skipped} draft(s) without a file name skipped)" if skipped else ""
            self.statusMessage.emit(f"Saved {saved} document(s) to {self.folder}{suffix}")
        elif skipped:
            self.statusMessage.emit(
                "Enter a file name for the draft(s) before saving.")
        else:
            self.statusMessage.emit("No documents with a file name or saved path to save.")
        return saved

    def close_tab(self, index: int) -> None:
        tab = self._tab(index)
        if tab is None:
            return
        if tab.editor.document().isModified() and tab.editor.toPlainText().strip():
            answer = QMessageBox.question(
                self, "Close document",
                f"Close '{self.tabs.tabText(index)}' without saving?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.tabs.removeTab(index)
        tab.deleteLater()
        self._sync_empty_hint()
        self.statusMessage.emit("Document tab closed.")

    # -- templates / export / rename -------------------------------------
    def insert_template(self, name: str, index: int | None = None) -> _EditorTab | None:
        template = DOC_TEMPLATES.get(name)
        if template is None:
            return None
        text = template.format(date=datetime.now().strftime("%Y-%m-%d"))
        tab = self._tab(index)
        if tab is None:
            tab = self.new_document(
                filename=_safe_name(name.lower().replace(" ", "-")),
                text=text, focus=True)
            tab.editor.document().setModified(True)
            self.statusMessage.emit(f"Inserted template: {name}")
            return tab
        if not tab.editor.toPlainText().strip():
            tab.editor.setPlainText(text)
        else:
            cursor = tab.editor.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.insertText("\n\n" + text)
            tab.editor.setTextCursor(cursor)
        tab.editor.document().setModified(True)
        if not tab.filename.text().strip() and tab.path is None:
            tab.filename.setText(_safe_name(name.lower().replace(" ", "-")))
        self.statusMessage.emit(f"Inserted template: {name}")
        return tab

    def _show_template_menu(self) -> None:
        menu = QMenu(self)
        for name in DOC_TEMPLATES:
            action = menu.addAction(name)
            action.triggered.connect(
                lambda _checked=False, template=name: self.insert_template(template))
        menu.exec(self.template_btn.mapToGlobal(
            self.template_btn.rect().bottomLeft()))

    def rename_document(self, new_name: str, index: int | None = None) -> None:
        tab = self._tab(index)
        if tab is None:
            return
        clean = _safe_name(new_name, fallback="")
        if not clean:
            return
        tab.filename.setText(clean)
        tab.editor.document().setModified(True)
        if tab.path is None:
            pos = self.tabs.indexOf(tab)
            self.tabs.setTabText(pos, clean)
        self.statusMessage.emit(
            f"Document name set to '{clean}'. Save to apply the file name.")

    def export_html(self, index: int | None = None,
                    path: str | Path | None = None) -> Path | None:
        tab = self._tab(index)
        if tab is None:
            self.statusMessage.emit("No document tab to export.")
            return None
        target = Path(path).expanduser() if path else None
        if target is None:
            return None
        title = html.escape(
            tab.filename.text().strip()
            or (tab.path.stem if tab.path else "Document"))
        content = tab.editor.toPlainText()
        kind = tab.kind.currentText().strip().lower()
        if kind in ("md", "markdown"):
            document = QTextDocument()
            document.setDefaultStyleSheet(_DOC_CSS)
            document.setMarkdown(content)
            body = document.toHtml()
        else:
            body = (
                "<!doctype html><html><head><meta charset='utf-8'>"
                f"<title>{title}</title><style>"
                "body{font-family:Segoe UI,Arial,sans-serif;max-width:860px;"
                "margin:40px auto;padding:0 20px;line-height:1.55;color:#1b2433}"
                "pre{white-space:pre-wrap;background:#f4f6f9;padding:14px;"
                "border-radius:8px}</style></head><body><h1>"
                f"{title}</h1><pre>{html.escape(content)}</pre></body></html>")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, encoding="utf-8", newline="\n")
        except OSError as exc:
            QMessageBox.critical(
                self, "Documenter", f"Could not export {target}:\n{exc}")
            self.statusMessage.emit(f"Could not export HTML: {exc}")
            return None
        self.statusMessage.emit(f"Exported HTML: {target}")
        return target

    def _export_html_dialog(self) -> None:
        tab = self._tab()
        if tab is None:
            self.statusMessage.emit("No document tab to export.")
            return
        stem = _safe_name(tab.filename.text() or "document")
        start_dir = tab.path.parent if tab.path else self.folder
        path, _ = QFileDialog.getSaveFileName(
            self, "Export HTML", str(start_dir / f"{stem}.html"),
            "HTML (*.html)")
        if path:
            self.export_html(path=path)


# --------------------------------------------------------------------------
# Documenter station (archive + editor)
# --------------------------------------------------------------------------
class DocumenterPanel(QWidget):
    """Modular document station: Archive + Documenter editor + Bundles."""

    folderChanged = Signal(str)
    statusMessage = Signal(str)
    caseDocumentAttached = Signal(str)

    def __init__(self, folder: str | Path | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        from .bundle_ui import BundlePanel

        start = Path(folder).expanduser() if folder else default_documents_folder()
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(0)
        self.tabs = QTabWidget()
        self.archive = DocumentArchivePanel(start)
        self.editor = DocumenterEditorPanel(start)
        self.bundles = BundlePanel(start)
        self.tabs.addTab(self.archive, "Document Archive")
        self.tabs.addTab(self.editor, "Documenter")
        self.tabs.addTab(self.bundles, "Bundles")
        root.addWidget(self.tabs)
        self.archive.openDocumentRequested.connect(self._open_from_archive)
        self.archive.folderChanged.connect(self._folder_changed)
        self.archive.statusMessage.connect(self.statusMessage.emit)
        self.editor.statusMessage.connect(self.statusMessage.emit)
        self.editor.documentSaved.connect(self._document_saved)
        self.bundles.statusMessage.connect(self.statusMessage.emit)
        self.bundles.documentsChanged.connect(self.archive.refresh)
        self.archive.caseDocumentAttached.connect(self.caseDocumentAttached.emit)
        self.editor.caseDocumentAttached.connect(self.caseDocumentAttached.emit)
        self.bundles.caseDocumentAttached.connect(self.caseDocumentAttached.emit)

    @property
    def folder(self) -> Path:
        return self.archive.folder

    def set_folder(self, path: str | Path) -> None:
        self.archive.set_folder(Path(path).expanduser(), root=Path(path).expanduser())

    def _folder_changed(self, path: str) -> None:
        self.editor.set_folder(path)
        self.bundles.set_source_folder(path)
        self.folderChanged.emit(path)

    def _open_from_archive(self, path: str) -> None:
        tab = self.editor.open_document(path)
        if tab is not None:
            self.tabs.setCurrentWidget(self.editor)

    def _document_saved(self, _path: str) -> None:
        self.archive.refresh()

    def set_active_case(self, case_path: str | Path | None) -> None:
        self.archive.set_active_case(case_path)
        self.editor.set_active_case(case_path)
        self.bundles.set_active_case(case_path)

    def use_case_folder(self) -> None:
        self.archive.use_case_folder()

    def open_current_folder(self) -> bool:
        return self.archive.open_current_folder()

    def new_document(self) -> _EditorTab:
        self.tabs.setCurrentWidget(self.editor)
        return self.editor.new_document()
