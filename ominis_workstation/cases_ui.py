"""Case workspace manager for InsightHub.

A local-first case explorer built on ``ominis_src.case`` and
``ominis_src.case_bundle``: create/open/import/export/bundle/verify cases,
add investigator notes, review suggested pivots and inspect the case timeline.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
    QSizePolicy, QSplitter, QTabWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from ominis_src import case as case_mod
from ominis_src import case_bundle, report

from . import theme
from .docs_ui import open_file_externally, open_folder
from .widgets import SectionTitle


def _fmt_time(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return "-"
    return text.replace("T", " ")[:16].replace("Z", "")


class CaseManagerPanel(QWidget):
    """Cases tab: workspace list, actions and active-case details."""

    caseActivated = Signal(str)
    pivotRequested = Signal(str, str)
    statusMessage = Signal(str)
    addRequested = Signal()
    documentOpenRequested = Signal(str)
    caseDocumentAttached = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.workspace = Path.home() / "Documents" / "InsightHub Cases"
        self.active_case = ""
        self._cases: list[dict[str, Any]] = []
        self._data: dict[str, Any] | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        top = QFrame()
        top.setObjectName("Card")
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(12, 10, 12, 10)
        top_layout.setSpacing(8)
        # Workspace path on its own row so a long path never pushes the
        # controls or the action buttons out of the panel.
        ws_row = QHBoxLayout()
        ws_row.setSpacing(8)
        ws_row.addWidget(QLabel("Workspace"))
        self.workspace_label = QLabel(str(self.workspace))
        self.workspace_label.setObjectName("Hint")
        self.workspace_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.workspace_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.workspace_label.setMinimumWidth(0)
        self.workspace_label.setToolTip(str(self.workspace))
        ws_row.addWidget(self.workspace_label, 1)
        top_layout.addLayout(ws_row)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        self.auto_add = QCheckBox("Auto-create case for runs")
        self.auto_add.setChecked(False)
        self.auto_add.setToolTip(
            "Off by default. When on, each completed investigation is added to "
            "the active case, or a new case named after the target is created "
            "automatically if no case is active.")
        controls.addWidget(self.auto_add)
        controls.addStretch(1)
        self.browse_btn = QPushButton("Change...")
        self.browse_btn.clicked.connect(self._choose_workspace)
        controls.addWidget(self.browse_btn)
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh)
        controls.addWidget(self.refresh_btn)
        top_layout.addLayout(controls)

        # Two even rows of four buttons: every label fits inside its button at
        # the minimum window width instead of spilling past the border.
        actions = QGridLayout()
        actions.setHorizontalSpacing(6)
        actions.setVerticalSpacing(6)
        self.new_btn = QPushButton("New case")
        self.new_btn.setObjectName("Primary")
        self.new_btn.setToolTip("Create a new local investigation case")
        self.new_btn.clicked.connect(self._new_case_dialog)
        self.add_run_btn = QPushButton("Add run")
        self.add_run_btn.setToolTip(
            "Add the current run to the active case (Ctrl+Shift+A)")
        self.add_run_btn.clicked.connect(self.addRequested.emit)
        self.import_btn = QPushButton("Import report...")
        self.import_btn.setToolTip("Import an Ominis JSON report into the active case")
        self.import_btn.clicked.connect(self._import_report_dialog)
        self.folder_btn = QPushButton("Open folder")
        self.folder_btn.setToolTip("Open the active case folder")
        self.folder_btn.clicked.connect(self._open_case_folder)
        self.export_btn = QPushButton("Export report")
        self.export_btn.setToolTip("Export a merged case report (JSON/MD/HTML)")
        self.export_btn.clicked.connect(self.export_report)
        self.export_json_btn = QPushButton("Export JSON")
        self.export_json_btn.setToolTip("Export the full case JSON document")
        self.export_json_btn.clicked.connect(self.export_case_json)
        self.bundle_btn = QPushButton("Bundle case...")
        self.bundle_btn.setToolTip("Package the case and sources into a verifiable ZIP")
        self.bundle_btn.clicked.connect(self._bundle_dialog)
        self.verify_btn = QPushButton("Verify bundle...")
        self.verify_btn.setToolTip("Verify an exported case bundle offline")
        self.verify_btn.clicked.connect(self._verify_bundle_dialog)
        action_buttons = (
            self.new_btn, self.add_run_btn, self.import_btn, self.folder_btn,
            self.export_btn, self.export_json_btn, self.bundle_btn,
            self.verify_btn,
        )
        for index, button in enumerate(action_buttons):
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setMinimumWidth(0)
            button.setMinimumHeight(32)
            button.setStyleSheet("QPushButton { padding: 7px 8px; }")
            actions.addWidget(button, index // 4, index % 4)
        for column in range(4):
            actions.setColumnStretch(column, 1)
        top_layout.addLayout(actions)
        root.addWidget(top)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(8)

        left = QFrame()
        left.setObjectName("Card")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(12, 10, 12, 10)
        left_layout.setSpacing(6)
        head_row = QHBoxLayout()
        head_row.addWidget(SectionTitle("CASES"))
        head_row.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter cases...")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(200)
        self.search.textChanged.connect(self._populate_table)
        head_row.addWidget(self.search)
        left_layout.addLayout(head_row)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Case", "Updated", "Recs", "Profs", "Ents", "Src"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        for col, width in ((1, 72), (2, 44), (3, 58), (4, 52), (5, 40)):
            self.table.setColumnWidth(col, width)
        for col, tip in ((2, "Imported records"), (3, "Matched profiles"),
                         (4, "Extracted entities"), (5, "Source snapshots")):
            item = self.table.horizontalHeaderItem(col)
            if item is not None:
                item.setToolTip(tip)
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        self.table.cellDoubleClicked.connect(lambda *_: self._on_row_selected())
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._case_table_menu)
        left_layout.addWidget(self.table, 1)
        self.case_hint = QLabel("Create a case to keep runs, notes, entities and pivots together. "
                                "Completed runs are saved automatically when a case is active.")
        self.case_hint.setObjectName("Hint")
        self.case_hint.setWordWrap(True)
        left_layout.addWidget(self.case_hint)
        splitter.addWidget(left)

        right = QFrame()
        right.setObjectName("Card")
        left.setMinimumWidth(500)
        splitter.setSizes([515, 395])
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)

        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 10, 12, 10)
        right_layout.setSpacing(6)
        self.case_title = QLabel("No active case")
        self.case_title.setObjectName("SectionLabel")
        right_layout.addWidget(self.case_title)
        self.case_summary = QLabel("Select or create a case to view its notes, pivots and timeline.")
        self.case_summary.setObjectName("Hint")
        self.case_summary.setWordWrap(True)
        self.case_summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        right_layout.addWidget(self.case_summary)

        self.detail_tabs = QTabWidget()
        self.detail_tabs.setStyleSheet(
            "QTabBar::tab { padding: 7px 8px; margin-right: 2px; }")
        notes_tab = QWidget()
        notes_layout = QVBoxLayout(notes_tab)
        notes_layout.setContentsMargins(8, 8, 8, 8)
        notes_layout.setSpacing(6)
        self.notes_list = QListWidget()
        self.notes_list.setWordWrap(True)
        self.notes_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.notes_list.customContextMenuRequested.connect(
            lambda pos: self._list_copy_menu(self.notes_list, pos))
        notes_layout.addWidget(self.notes_list, 1)
        note_row = QHBoxLayout()
        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText("Add an investigator note...")
        self.note_input.returnPressed.connect(self.add_note)
        self.note_btn = QPushButton("Add note")
        self.note_btn.clicked.connect(self.add_note)
        note_row.addWidget(self.note_input, 1)
        note_row.addWidget(self.note_btn)
        notes_layout.addLayout(note_row)
        self.detail_tabs.addTab(notes_tab, "Notes")

        pivots_tab = QWidget()
        pivots_layout = QVBoxLayout(pivots_tab)
        pivots_layout.setContentsMargins(8, 8, 8, 8)
        pivots_layout.setSpacing(6)
        self.pivots_list = QListWidget()
        self.pivots_list.setWordWrap(True)
        self.pivots_list.itemDoubleClicked.connect(self._use_pivot_item)
        self.pivots_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.pivots_list.customContextMenuRequested.connect(self._pivot_menu)
        pivots_layout.addWidget(self.pivots_list, 1)
        pivot_row = QHBoxLayout()
        pivot_hint = QLabel("Double-click a pivot or use the button to load it as the next target.")
        pivot_hint.setObjectName("Hint")
        pivot_hint.setWordWrap(True)
        self.pivot_btn = QPushButton("Use pivot")
        self.pivot_btn.clicked.connect(self._use_selected_pivot)
        pivot_row.addWidget(pivot_hint, 1)
        pivot_row.addWidget(self.pivot_btn)
        pivots_layout.addLayout(pivot_row)
        self.detail_tabs.addTab(pivots_tab, "Pivots")

        timeline_tab = QWidget()
        timeline_layout = QVBoxLayout(timeline_tab)
        timeline_layout.setContentsMargins(8, 8, 8, 8)
        self.timeline_view = QPlainTextEdit()
        self.timeline_view.setReadOnly(True)
        self.timeline_view.setMaximumBlockCount(2000)
        timeline_layout.addWidget(self.timeline_view)
        self.detail_tabs.addTab(timeline_tab, "Timeline")

        sources_tab = QWidget()
        sources_layout = QVBoxLayout(sources_tab)
        sources_layout.setContentsMargins(8, 8, 8, 8)
        self.sources_list = QListWidget()
        self.sources_list.setWordWrap(True)
        sources_layout.addWidget(self.sources_list)
        for listing in (self.notes_list, self.pivots_list, self.sources_list):
            listing.setResizeMode(QListWidget.ResizeMode.Adjust)
            listing.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            listing.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.detail_tabs.addTab(sources_tab, "Sources")

        entities_tab = QWidget()
        entities_layout = QVBoxLayout(entities_tab)
        entities_layout.setContentsMargins(8, 8, 8, 8)
        entities_layout.setSpacing(6)
        entity_hint = QLabel(
            "Extracted entities (handles, domains, emails, phones, URLs, IPs, "
            "wallets and account IDs). Double-click to load as the next target.")
        entity_hint.setObjectName("Hint")
        entity_hint.setWordWrap(True)
        entities_layout.addWidget(entity_hint)
        self.entities_list = QListWidget()
        self.entities_list.setWordWrap(True)
        self.entities_list.itemDoubleClicked.connect(self._entity_activated)
        self.entities_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.entities_list.customContextMenuRequested.connect(self._entity_menu)
        entities_layout.addWidget(self.entities_list, 1)
        self.detail_tabs.addTab(entities_tab, "Entities")

        documents_tab = QWidget()
        documents_layout = QVBoxLayout(documents_tab)
        documents_layout.setContentsMargins(8, 8, 8, 8)
        documents_layout.setSpacing(6)
        document_hint = QLabel(
            "Documents attached to this case are copied into documents/ and "
            "included in case bundles. Double-click to open in the Documenter.")
        document_hint.setObjectName("Hint")
        document_hint.setWordWrap(True)
        documents_layout.addWidget(document_hint)
        self.documents_list = QListWidget()
        self.documents_list.setWordWrap(True)
        self.documents_list.itemDoubleClicked.connect(
            lambda _item: self.open_selected_document())
        self.documents_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.documents_list.customContextMenuRequested.connect(self._document_menu)
        documents_layout.addWidget(self.documents_list, 1)
        doc_actions = QGridLayout()
        doc_actions.setHorizontalSpacing(6)
        doc_actions.setVerticalSpacing(6)
        self.attach_doc_btn = QPushButton("Attach files...")
        self.attach_doc_btn.setToolTip(
            "Copy one or more documents into the active case and link them in case.json")
        self.attach_doc_btn.clicked.connect(self.attach_document_dialog)
        self.open_doc_btn = QPushButton("Open in Documenter")
        self.open_doc_btn.clicked.connect(self.open_selected_document)
        self.external_doc_btn = QPushButton("Open externally")
        self.external_doc_btn.clicked.connect(self._open_selected_document_externally)
        self.detach_doc_btn = QPushButton("Detach")
        self.detach_doc_btn.clicked.connect(self._detach_document_dialog)
        for index, button in enumerate((self.attach_doc_btn, self.open_doc_btn,
                                        self.external_doc_btn, self.detach_doc_btn)):
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setMinimumWidth(0)
            button.setMinimumHeight(32)
            button.setStyleSheet("QPushButton { padding: 7px 8px; }")
            doc_actions.addWidget(button, index // 2, index % 2)
        for column in range(2):
            doc_actions.setColumnStretch(column, 1)
        documents_layout.addLayout(doc_actions)
        for listing in (self.entities_list, self.documents_list):
            listing.setResizeMode(QListWidget.ResizeMode.Adjust)
            listing.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            listing.setTextElideMode(Qt.TextElideMode.ElideNone)
        docs_tab_index = self.detail_tabs.addTab(documents_tab, "Docs")
        self.detail_tabs.setTabToolTip(
            docs_tab_index, "Documents attached to this case")
        right_layout.addWidget(self.detail_tabs, 1)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([520, 620])
        root.addWidget(splitter, 1)

    # ------------------------------------------------------------- workspace
    def set_workspace(self, path: str | Path) -> None:
        self.workspace = Path(path).expanduser()
        self.workspace_label.setText(str(self.workspace))
        self.workspace_label.setToolTip(str(self.workspace))
        self.refresh()

    def _choose_workspace(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Choose cases workspace", str(self.workspace))
        if chosen:
            self.set_workspace(chosen)
            self.statusMessage.emit(f"Cases workspace: {chosen}")

    def refresh(self) -> None:
        try:
            self._cases = case_mod.list_cases(self.workspace) if self.workspace.exists() else []
        except Exception as exc:
            self._cases = []
            self.statusMessage.emit(f"Could not scan cases: {exc}")
        self._populate_table()
        if self.active_case and Path(self.active_case).exists():
            self._load_details()
        elif self._cases and not self.active_case:
            # Don't auto-activate silently; user picks or creates a case.
            self._clear_detail()

    def _populate_table(self) -> None:
        query = self.search.text().strip().casefold()
        rows = [item for item in self._cases
                if not query or query in str(item.get("name") or "").casefold()
                or query in str(item.get("path") or "").casefold()]
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        for entry in rows:
            row = self.table.rowCount()
            self.table.insertRow(row)
            name = QTableWidgetItem(str(entry.get("name") or "Untitled"))
            name.setData(Qt.ItemDataRole.UserRole, str(entry.get("path") or ""))
            name.setToolTip(
                f"{entry.get('path') or ''}\n"
                f"Records {entry.get('records') or 0} · Profiles {entry.get('profiles') or 0} · "
                f"Entities {entry.get('entities') or 0} · Sources {entry.get('sources') or 0}")
            updated_text = _fmt_time(entry.get("updated_at"))
            updated_item = QTableWidgetItem(
                updated_text[5:10] if len(updated_text) >= 16 else updated_text)
            updated_item.setToolTip(updated_text)
            values = [
                name,
                updated_item,
                QTableWidgetItem(str(entry.get("records") or 0)),
                QTableWidgetItem(str(entry.get("profiles") or 0)),
                QTableWidgetItem(str(entry.get("entities") or 0)),
                QTableWidgetItem(str(entry.get("sources") or 0)),
            ]
            for col, cell in enumerate(values):
                if col >= 2:
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, col, cell)
            if self.active_case and self._same_case(entry.get("path"), self.active_case):
                self.table.selectRow(row)
        self.table.blockSignals(False)
        self.case_hint.setText(
            f"{len(self._cases)} case(s) in workspace. 'Auto-create case for runs' is off by "
            "default; turn it on to save completed runs automatically." if self._cases else
            "No cases yet. Create one with New case, then attach runs or documents to it.")

    @staticmethod
    def _same_case(a: Any, b: Any) -> bool:
        if not a or not b:
            return False
        try:
            return Path(str(a)).resolve().samefile(Path(str(b)).resolve())
        except OSError:
            return str(a).casefold() == str(b).casefold()

    def _selected_row_path(self) -> str:
        items = self.table.selectedItems()
        if not items:
            return ""
        row = items[0].row()
        cell = self.table.item(row, 0)
        return str(cell.data(Qt.ItemDataRole.UserRole) or "") if cell else ""

    def _on_row_selected(self) -> None:
        path = self._selected_row_path()
        if path and not self._same_case(path, self.active_case):
            self.activate_case(path)

    def activate_case(self, path: str | Path) -> bool:
        target = case_mod.case_path(path)
        if not target.exists():
            return False
        self.active_case = str(target)
        self._load_details()
        self._populate_table()
        self.caseActivated.emit(self.active_case)
        return True

    def _clear_detail(self) -> None:
        self._data = None
        self.case_title.setText("No active case")
        self.case_summary.setText("Select or create a case to view its notes, pivots and timeline.")
        self.notes_list.clear()
        self.pivots_list.clear()
        self.timeline_view.clear()
        self.sources_list.clear()
        self.entities_list.clear()
        self.documents_list.clear()

    def create_case_for_run(self, payload: dict[str, Any]) -> str:
        """Create a new case in the workspace named after a run's target."""
        target = str(payload.get("target") or "investigation").strip() or "investigation"
        try:
            self.workspace.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.statusMessage.emit(f"Could not create auto case: {exc}")
            return ""
        base = re.sub(r"[^A-Za-z0-9._-]+", "-", target).strip("-._")[:40] or "investigation"
        candidate = self.workspace / base
        index = 2
        while candidate.exists():
            candidate = self.workspace / f"{base}-{index}"
            index += 1
        try:
            case_mod.init_case(candidate, name=target[:80])
        except (OSError, ValueError) as exc:
            self.statusMessage.emit(f"Could not create auto case: {exc}")
            return ""
        self.refresh()
        self.activate_case(candidate)
        return str(case_mod.case_path(candidate))

    # -- attached documents ----------------------------------------------
    def _documents(self) -> list[dict[str, Any]]:
        if not isinstance(self._data, dict):
            return []
        docs = self._data.get("documents")
        return [doc for doc in docs if isinstance(doc, dict)] if isinstance(docs, list) else []

    def _selected_document(self) -> dict[str, Any] | None:
        items = self.documents_list.selectedItems()
        if not items:
            return None
        data = items[0].data(Qt.ItemDataRole.UserRole)
        return data if isinstance(data, dict) else None

    def _document_full_path(self, entry: dict[str, Any]) -> Path | None:
        if not self.active_case:
            return None
        rel = str(entry.get("path") or "")
        if not rel:
            return None
        return Path(self.active_case).parent / rel

    def attach_document_dialog(self) -> None:
        if not self.active_case:
            self.statusMessage.emit("Select or create a case before attaching documents.")
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Attach documents to case", str(Path.home()),
            "Documents (*.md *.txt *.html *.htm *.json *.csv *.log);;All files (*)")
        self.attach_documents(paths)

    def attach_documents(self, paths: list[str | Path]) -> list[dict[str, Any]]:
        if not self.active_case:
            self.statusMessage.emit("Select or create a case before attaching documents.")
            return []
        attached: list[dict[str, Any]] = []
        for path in paths or []:
            try:
                result = case_mod.attach_document(self.active_case, path)
            except (OSError, ValueError) as exc:
                self.statusMessage.emit(f"Could not attach {Path(str(path)).name}: {exc}")
                continue
            attached.append(result)
            self.caseDocumentAttached.emit(
                str(result.get("document_path") or path))
        if attached:
            self._load_details()
            self.statusMessage.emit(
                f"Document attached: {len(attached)} file(s) linked to {Path(self.active_case).parent.name}")
        return attached

    def open_selected_document(self) -> None:
        entry = self._selected_document()
        if entry is None:
            self.statusMessage.emit("Select an attached document first.")
            return
        full = self._document_full_path(entry)
        if full is None or not full.is_file():
            self.statusMessage.emit("Attached document file is missing from the case folder.")
            return
        self.documentOpenRequested.emit(str(full))

    def _open_selected_document_externally(self) -> None:
        entry = self._selected_document()
        if entry is None:
            self.statusMessage.emit("Select an attached document first.")
            return
        full = self._document_full_path(entry)
        if full is None or not full.is_file():
            self.statusMessage.emit("Attached document file is missing from the case folder.")
            return
        if open_file_externally(full):
            self.statusMessage.emit(f"Opened attached document: {full.name}")
        else:
            self.statusMessage.emit(f"Could not open attached document: {full.name}")

    def detach_selected_document(self, *, confirm: bool = True) -> bool:
        entry = self._selected_document()
        if entry is None or not self.active_case:
            self.statusMessage.emit("Select an attached document first.")
            return False
        rel = str(entry.get("path") or "")
        title = str(entry.get("title") or Path(rel).name)
        if confirm:
            answer = QMessageBox.question(
                self, "Detach document",
                f"Detach '{title}' from this case?\n\n"
                "The copied file in documents/ will be removed; the case "
                "bundle will no longer include it.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return False
        try:
            case_mod.detach_document(self.active_case, rel)
        except (OSError, ValueError) as exc:
            self.statusMessage.emit(f"Could not detach document: {exc}")
            return False
        self._load_details()
        self.statusMessage.emit(f"Document detached: {title}")
        return True

    def _detach_document_dialog(self) -> None:
        self.detach_selected_document(confirm=True)

    def _document_menu(self, pos) -> None:
        item = self.documents_list.itemAt(pos)
        if item is None:
            return
        self.documents_list.setCurrentItem(item)
        menu = QMenu(self)
        open_doc = menu.addAction("Open in Documenter")
        open_ext = menu.addAction("Open externally")
        copy_path = menu.addAction("Copy document path")
        menu.addSeparator()
        detach = menu.addAction("Detach from case...")
        chosen = menu.exec(self.documents_list.viewport().mapToGlobal(pos))
        if chosen is open_doc:
            self.open_selected_document()
        elif chosen is open_ext:
            self._open_selected_document_externally()
        elif chosen is copy_path:
            entry = self._selected_document()
            full = self._document_full_path(entry) if entry else None
            if full is not None and QApplication.clipboard() is not None:
                QApplication.clipboard().setText(str(full))
                self.statusMessage.emit("Copied document path to clipboard.")
        elif chosen is detach:
            self.detach_selected_document(confirm=True)

    # -- entities helpers -------------------------------------------------
    def _entity_activated(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        kind = str(item.data(Qt.ItemDataRole.UserRole) or "")
        value = str(item.data(Qt.ItemDataRole.UserRole + 1) or "")
        if not value:
            return
        pivot_kind = "username" if kind == "handle" else "search"
        self.pivotRequested.emit(pivot_kind, value)

    def _entity_menu(self, pos) -> None:
        item = self.entities_list.itemAt(pos)
        if item is None:
            return
        self.entities_list.setCurrentItem(item)
        value = str(item.data(Qt.ItemDataRole.UserRole + 1) or "")
        kind = str(item.data(Qt.ItemDataRole.UserRole) or "")
        menu = QMenu(self)
        use = menu.addAction("Use as next investigation target")
        copy_value = menu.addAction("Copy value")
        copy_line = menu.addAction("Copy line")
        chosen = menu.exec(self.entities_list.viewport().mapToGlobal(pos))
        if chosen is use:
            self._entity_activated(item)
        elif chosen is copy_value and QApplication.clipboard() is not None:
            QApplication.clipboard().setText(value)
            self.statusMessage.emit("Copied entity value to clipboard.")
        elif chosen is copy_line and QApplication.clipboard() is not None:
            QApplication.clipboard().setText(item.text())
            self.statusMessage.emit("Copied entity to clipboard.")

    # -- list / table context menus --------------------------------------
    def _list_copy_menu(self, listing: QListWidget, pos) -> None:
        item = listing.itemAt(pos)
        if item is None:
            return
        listing.setCurrentItem(item)
        menu = QMenu(self)
        copy_line = menu.addAction("Copy line")
        chosen = menu.exec(listing.viewport().mapToGlobal(pos))
        if chosen is copy_line and QApplication.clipboard() is not None:
            QApplication.clipboard().setText(item.text())
            self.statusMessage.emit("Copied to clipboard.")

    def _pivot_menu(self, pos) -> None:
        item = self.pivots_list.itemAt(pos)
        if item is None:
            return
        self.pivots_list.setCurrentItem(item)
        menu = QMenu(self)
        use = menu.addAction("Use pivot")
        copy_line = menu.addAction("Copy pivot line")
        chosen = menu.exec(self.pivots_list.viewport().mapToGlobal(pos))
        if chosen is use:
            self._use_pivot_item(item)
        elif chosen is copy_line and QApplication.clipboard() is not None:
            QApplication.clipboard().setText(item.text())
            self.statusMessage.emit("Copied pivot to clipboard.")

    def _case_table_menu(self, pos) -> None:
        item = self.table.itemAt(pos)
        if item is None:
            return
        row = item.row()
        cell = self.table.item(row, 0)
        path = str(cell.data(Qt.ItemDataRole.UserRole) or "") if cell else ""
        if not path:
            return
        name = cell.text() if cell else Path(path).parent.name
        self.table.selectRow(row)
        menu = QMenu(self)
        open_case = menu.addAction("Open case")
        open_folder_action = menu.addAction("Open case folder")
        copy_path = menu.addAction("Copy case path")
        copy_name = menu.addAction("Copy case name")
        menu.addSeparator()
        export_json = menu.addAction("Export case JSON")
        bundle = menu.addAction("Bundle case...")
        refresh = menu.addAction("Refresh cases")
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen is open_case:
            self.activate_case(path)
        elif chosen is open_folder_action:
            open_folder(Path(path).resolve().parent if Path(path).is_file() else Path(path))
        elif chosen is copy_path and QApplication.clipboard() is not None:
            QApplication.clipboard().setText(path)
            self.statusMessage.emit("Copied case path to clipboard.")
        elif chosen is copy_name and QApplication.clipboard() is not None:
            QApplication.clipboard().setText(name)
            self.statusMessage.emit("Copied case name to clipboard.")
        elif chosen is export_json:
            if not self._same_case(path, self.active_case):
                self.activate_case(path)
            self.export_case_json()
        elif chosen is bundle:
            if not self._same_case(path, self.active_case):
                self.activate_case(path)
            self._bundle_dialog()
        elif chosen is refresh:
            self.refresh()

    def _load_details(self) -> None:
        if not self.active_case:
            self._clear_detail()
            return
        try:
            data = case_mod.load_case(self.active_case)
        except Exception as exc:
            self._clear_detail()
            self.case_title.setText("Case could not be opened")
            self.case_summary.setText(str(exc))
            return
        self._data = data
        summ = case_mod.summary(data)
        self.case_title.setText(str(summ.get("name") or "Case"))
        self.case_summary.setText(
            f"{self.active_case}\n"
            f"Sources {summ['sources']} ? Documents {summ.get('documents', 0)} ? Notes {summ['notes']} ? Timeline {summ['timeline']} ? "
            f"Records {summ['records']} ? Profiles {summ['profiles']} ? Entities {summ['entities']} ? "
            f"Clusters {summ.get('clusters', 0)} ? Pivots {summ.get('pivots', 0)}\n"
            f"Updated {_fmt_time(summ.get('updated_at'))}")
        self.notes_list.clear()
        for note in reversed(data.get("notes") or []):
            if isinstance(note, dict):
                item = QListWidgetItem(f"{_fmt_time(note.get('time'))}  {note.get('text') or ''}")
                item.setData(Qt.ItemDataRole.UserRole, note)
                self.notes_list.addItem(item)
        self.pivots_list.clear()
        for pivot in case_mod.suggest_pivots(data, limit=60):
            item = QListWidgetItem(
                f"[{pivot.get('kind')}] {pivot.get('value')}  -  {pivot.get('reason')}")
            item.setData(Qt.ItemDataRole.UserRole, pivot)
            self.pivots_list.addItem(item)
        if not self.pivots_list.count():
            placeholder = QListWidgetItem("No pivots suggested yet. Import a report or run an investigation.")
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            self.pivots_list.addItem(placeholder)
        lines = []
        for event in data.get("timeline") or []:
            if isinstance(event, dict):
                lines.append(f"{_fmt_time(event.get('time'))}  {event.get('event')}  {event.get('detail')}")
        self.timeline_view.setPlainText("\n".join(lines[-500:]) or "No timeline events yet.")
        self.sources_list.clear()
        for src in data.get("sources") or []:
            if isinstance(src, dict):
                sha = str(src.get("sha256") or "")[:12]
                self.sources_list.addItem(
                    f"{src.get('label') or 'report'}  |  query={src.get('query') or '-'}  |  "
                    f"{_fmt_time(src.get('imported_at'))}  |  sha256={sha}...\n{src.get('path') or ''}")
        # Entities extracted from every imported observation.
        self.entities_list.clear()
        entities = ((data.get("observations") or {}).get("entities") or [])
        entities = [ent for ent in entities if isinstance(ent, dict)]
        entities.sort(key=lambda ent: (str(ent.get("type") or ""), str(ent.get("value") or "").casefold()))
        for ent in entities:
            kind = str(ent.get("type") or "other")
            value = str(ent.get("value") or "")
            source = str(ent.get("source") or "")
            item = QListWidgetItem(f"[{kind}] {value}  -  {source or 'report'}")
            item.setData(Qt.ItemDataRole.UserRole, kind)
            item.setData(Qt.ItemDataRole.UserRole + 1, value)
            item.setToolTip(f"{kind}: {value}\nSource: {source or 'report'}")
            self.entities_list.addItem(item)
        if not entities:
            placeholder = QListWidgetItem(
                "No entities yet. Import a report or run an investigation; "
                "handles, domains, emails, phones, URLs, IPs and wallets are captured.")
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            self.entities_list.addItem(placeholder)
        # Documents attached to this case.
        self.documents_list.clear()
        documents = self._documents()
        for entry in documents:
            rel = str(entry.get("path") or "")
            title = str(entry.get("title") or Path(rel).stem or "Document")
            sha = str(entry.get("sha256") or "")[:12]
            size = int(entry.get("size") or 0)
            size_text = f"{size} B" if size < 1024 else f"{size / 1024:.1f} KB"
            item = QListWidgetItem(
                f"{title}  |  {size_text}  |  sha256={sha}...  |  "
                f"attached {_fmt_time(entry.get('attached_at'))}\n{rel}")
            item.setData(Qt.ItemDataRole.UserRole, entry)
            item.setToolTip(f"{rel}\nSHA-256: {entry.get('sha256') or ''}")
            self.documents_list.addItem(item)
        if not documents:
            placeholder = QListWidgetItem(
                "No documents attached yet. Use Attach files..., or Attach to case "
                "in the Documenter, to copy a document into documents/ and link it here.")
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            self.documents_list.addItem(placeholder)

    # -------------------------------------------------------------- actions
    def _new_case_dialog(self) -> None:
        name, ok = _text_prompt(self, "New case", "Case name:", "New investigation")
        if not ok or not name.strip():
            return
        clean = name.strip()
        slug = "".join(ch if ch.isalnum() or ch in "-_. " else "-" for ch in clean).strip(" .-") or "case"
        target = self.workspace / slug
        try:
            if case_mod.case_path(target).exists():
                raise ValueError(f"a case already exists at {target}")
            case_mod.init_case(target, name=clean)
            self.active_case = str(case_mod.case_path(target))
            self.refresh()
            self._load_details()
            self.caseActivated.emit(self.active_case)
            self.statusMessage.emit(f"Case created: {self.active_case}")
        except Exception as exc:
            QMessageBox.warning(self, "Could not create case", str(exc))

    def _import_report_dialog(self) -> None:
        if not self.active_case:
            QMessageBox.information(self, "No active case", "Create or select a case first.")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Ominis JSON report", str(self.workspace), "JSON report (*.json)")
        if path:
            self.import_report(path)

    def import_report(self, report_path: str | Path) -> dict[str, Any] | None:
        if not self.active_case:
            return None
        try:
            result = case_mod.add_report(self.active_case, report_path)
        except Exception as exc:
            QMessageBox.warning(self, "Import failed", str(exc))
            return None
        self.refresh()
        self._load_details()
        self.statusMessage.emit(
            f"Imported report into case: +{result['added_records']} records, "
            f"+{result['added_profiles']} profiles, +{result['added_entities']} entities")
        return result

    def add_current_run(self, payload: dict[str, Any], label: str = "") -> dict[str, Any] | None:
        if not self.active_case:
            return None
        try:
            result = case_mod.add_payload(self.active_case, payload, label=label)
        except Exception as exc:
            self.statusMessage.emit(f"Could not add run to case: {exc}")
            return None
        self.refresh()
        self._load_details()
        self.statusMessage.emit(
            f"Case updated: +{result['added_records']} records, "
            f"+{result['added_profiles']} profiles, +{result['added_entities']} entities")
        return result

    def add_note(self) -> None:
        if not self.active_case:
            return
        text = self.note_input.text().strip()
        if not text:
            return
        try:
            case_mod.add_note(self.active_case, text)
        except Exception as exc:
            QMessageBox.warning(self, "Could not add note", str(exc))
            return
        self.note_input.clear()
        self.refresh()
        self._load_details()
        self.statusMessage.emit("Note added to case.")

    def export_report(self) -> None:
        if not self.active_case:
            QMessageBox.information(self, "No active case", "Create or select a case first.")
            return
        try:
            data = case_mod.load_case(self.active_case)
            merged = case_mod.build_report(data)
            out_dir = case_mod.case_path(self.active_case).parent / "exports"
            paths = report.write_all(merged, out_dir, ("json", "md", "html"))
            self.statusMessage.emit("Case report exported: " + ", ".join(
                Path(p).name for p in paths.values()))
        except Exception as exc:
            QMessageBox.warning(self, "Export failed", str(exc))

    def export_case_json(self) -> None:
        if not self.active_case:
            QMessageBox.information(self, "No active case", "Create or select a case first.")
            return
        try:
            import json as _json
            data = case_mod.load_case(self.active_case)
            payload = case_mod.case_report_payload(data)
            out = (case_mod.case_path(self.active_case).parent / "exports" /
                   (report.slug(str(data.get("name") or "case")) + ".case.json"))
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(_json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                           encoding="utf-8")
            self.statusMessage.emit(f"Case JSON exported: {out}")
        except Exception as exc:
            QMessageBox.warning(self, "Export failed", str(exc))

    def _bundle_dialog(self) -> None:
        if not self.active_case:
            QMessageBox.information(self, "No active case", "Create or select a case first.")
            return
        default = case_mod.case_path(self.active_case).parent / "exports" / (
            report.slug(Path(self.active_case).parent.name) + ".bundle.zip")
        path, _ = QFileDialog.getSaveFileName(
            self, "Bundle case", str(default), "Case bundle (*.zip)")
        if path:
            self.bundle_case(path)

    def bundle_case(self, out_path: str | Path) -> str | None:
        try:
            output = case_bundle.create_bundle(self.active_case, out_path)
            self.statusMessage.emit(f"Case bundle created: {output}")
            return str(output)
        except Exception as exc:
            QMessageBox.warning(self, "Bundle failed", str(exc))
            return None

    def _verify_bundle_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Verify case bundle", str(self.workspace), "Case bundle (*.zip)")
        if path:
            self.verify_bundle(path)

    def verify_bundle(self, bundle_path: str | Path) -> dict[str, Any] | None:
        try:
            result = case_bundle.verify_bundle(bundle_path)
        except Exception as exc:
            QMessageBox.warning(self, "Verification failed", str(exc))
            return None
        if result.get("ok"):
            self.statusMessage.emit(f"Bundle verified OK: {bundle_path}")
        else:
            self.statusMessage.emit("Bundle verification problems: " +
                                    "; ".join(result.get("problems") or [])[:300])
        return result

    def _open_case_folder(self) -> None:
        if not self.active_case:
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(
            str(case_mod.case_path(self.active_case).parent)))

    def _use_selected_pivot(self) -> None:
        self._use_pivot_item(self.pivots_list.currentItem())

    def _use_pivot_item(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        pivot = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(pivot, dict):
            return
        self.pivotRequested.emit(str(pivot.get("kind") or "search"),
                                 str(pivot.get("value") or ""))

    def reload_if_active(self, path: str | Path) -> None:
        if self.active_case and self._same_case(path, self.active_case):
            self._load_details()


def _text_prompt(parent: QWidget, title: str, label: str, default: str = "") -> tuple[str, bool]:
    from PySide6.QtWidgets import QInputDialog
    return QInputDialog.getText(parent, title, label, text=default)
