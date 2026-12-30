"""Document bundle manager and explorer for InsightHub.

Create a verified ZIP bundle from the current documents folder, open an
existing bundle to inspect its manifest, checksums and entries, preview text
entries inside the archive, extract selected/all verified files, or import
them into the documents folder.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton,
    QSizePolicy, QSplitter, QTextBrowser, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from ominis_src import case as case_mod
from ominis_src import doc_bundle

from . import theme
from .docs_ui import _DOC_CSS, _human_size, open_file_externally, open_folder
from .widgets import SectionTitle


class BundlePanel(QWidget):
    """Bundle creation, inspection, verification and extraction."""

    statusMessage = Signal(str)
    documentsChanged = Signal()
    caseDocumentAttached = Signal(str)

    def __init__(self, source_folder: str | Path | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.source_folder = (Path(source_folder).expanduser()
                              if source_folder else Path.home())
        self._info: dict[str, Any] | None = None
        self._active_case = ""
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        top = QFrame()
        top.setObjectName("Card")
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(12, 10, 12, 10)
        top_layout.setSpacing(8)
        top_layout.addWidget(SectionTitle("DOCUMENT BUNDLES"))

        source_row = QHBoxLayout()
        source_row.setSpacing(8)
        source_row.addWidget(QLabel("Source folder"))
        self.source_label = QLabel("")
        self.source_label.setObjectName("Hint")
        self.source_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.source_label.setMinimumWidth(0)
        source_row.addWidget(self.source_label, 1)
        top_layout.addLayout(source_row)

        open_row = QHBoxLayout()
        open_row.setSpacing(8)
        open_row.addWidget(QLabel("Bundle"))
        self.bundle_path = QLineEdit()
        self.bundle_path.setPlaceholderText("Path to a .zip document bundle...")
        self.bundle_path.setClearButtonEnabled(True)
        open_row.addWidget(self.bundle_path, 1)
        self.browse_btn = QPushButton("Browse...")
        self.browse_btn.clicked.connect(self._browse_bundle_dialog)
        self.load_btn = QPushButton("Load")
        self.load_btn.setToolTip("Open and inspect the bundle in the path box")
        self.load_btn.clicked.connect(self._load_from_input)
        open_row.addWidget(self.browse_btn)
        open_row.addWidget(self.load_btn)
        top_layout.addLayout(open_row)

        actions = QGridLayout()
        actions.setHorizontalSpacing(6)
        actions.setVerticalSpacing(6)
        self.create_btn = QPushButton("Create bundle...")
        self.create_btn.setObjectName("Primary")
        self.create_btn.setToolTip(
            "Bundle every file in the source documents folder into a checksummed ZIP")
        self.create_btn.clicked.connect(lambda: self.create_bundle())
        self.verify_btn = QPushButton("Verify bundle")
        self.verify_btn.setToolTip("Re-read the bundle and verify every checksum")
        self.verify_btn.clicked.connect(lambda: self.verify_bundle())
        self.extract_sel_btn = QPushButton("Extract selected...")
        self.extract_sel_btn.setToolTip("Extract the selected verified entry to a folder")
        self.extract_sel_btn.clicked.connect(lambda: self.extract_selected())
        self.extract_all_btn = QPushButton("Extract all...")
        self.extract_all_btn.setToolTip("Extract every verified entry to a folder")
        self.extract_all_btn.clicked.connect(lambda: self.extract_all())
        self.import_btn = QPushButton("Import to documents")
        self.import_btn.setToolTip(
            "Copy verified bundle entries into the source documents folder (existing files are kept)")
        self.import_btn.clicked.connect(lambda: self.import_to_documents())
        self.open_ext_btn = QPushButton("Open externally")
        self.open_ext_btn.setToolTip(
            "Extract the selected entry to a temporary folder and open it")
        self.open_ext_btn.clicked.connect(self._open_external)
        self.copy_btn = QPushButton("Copy bundle path")
        self.copy_btn.clicked.connect(self._copy_path)
        self.folder_btn = QPushButton("Open bundle folder")
        self.folder_btn.clicked.connect(self._open_bundle_folder)
        self.close_btn = QPushButton("Close bundle")
        self.close_btn.clicked.connect(self.close_bundle)
        action_buttons = (
            self.create_btn, self.verify_btn, self.extract_sel_btn,
            self.extract_all_btn, self.import_btn, self.open_ext_btn,
            self.copy_btn, self.folder_btn,
        )
        for index, button in enumerate(action_buttons):
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setMinimumWidth(0)
            button.setMinimumHeight(32)
            button.setStyleSheet("QPushButton { padding: 7px 8px; }")
            actions.addWidget(button, index // 4, index % 4)
        self.attach_btn = QPushButton("Attach bundle to case")
        self.attach_btn.setObjectName("Primary")
        self.attach_btn.setToolTip(
            "Copy every verified bundle entry into the active case's documents/ folder and link it in case.json")
        self.attach_btn.setEnabled(False)
        self.attach_btn.clicked.connect(lambda: self.attach_to_case())
        self.close_btn.setToolTip("Close the current bundle view")
        for button in (self.attach_btn, self.close_btn):
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setMinimumWidth(0)
            button.setMinimumHeight(32)
            button.setStyleSheet("QPushButton { padding: 7px 8px; }")
            button.setEnabled(False)
        actions.addWidget(self.attach_btn, 2, 0, 1, 2)
        actions.addWidget(self.close_btn, 2, 2, 1, 2)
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
        left_layout.setContentsMargins(10, 10, 10, 10)
        left_layout.setSpacing(6)
        self.state_label = QLabel("NO BUNDLE LOADED")
        self.state_label.setObjectName("SectionLabel")
        left_layout.addWidget(self.state_label)
        self.summary_label = QLabel(
            "Create a bundle from the documents folder, or open an existing "
            "bundle to explore and verify its contents.")
        self.summary_label.setObjectName("Hint")
        self.summary_label.setWordWrap(True)
        self.summary_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left_layout.addWidget(self.summary_label)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["File", "Size", "SHA-256", "Status"])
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
        self.tree.itemSelectionChanged.connect(self._update_preview)
        self.tree.itemDoubleClicked.connect(lambda *_: self._update_preview())
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        left_layout.addWidget(self.tree, 1)
        split.addWidget(left)

        right = QFrame()
        right.setObjectName("Card")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(10, 10, 10, 10)
        right_layout.setSpacing(6)
        self.preview_title = QLabel("Preview")
        self.preview_title.setObjectName("SectionLabel")
        right_layout.addWidget(self.preview_title)
        self.preview_meta = QLabel(
            "Select an entry to preview it. Nothing is extracted unless you "
            "choose Extract or Import.")
        self.preview_meta.setObjectName("Hint")
        self.preview_meta.setWordWrap(True)
        right_layout.addWidget(self.preview_meta)
        self.preview = QTextBrowser()
        self.preview.setOpenExternalLinks(False)
        self.preview.document().setDefaultStyleSheet(_DOC_CSS)
        right_layout.addWidget(self.preview, 1)
        split.addWidget(right)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        split.setSizes([450, 400])
        root.addWidget(split, 1)
        self.set_source_folder(self.source_folder)
        self._set_loaded(False)

    # -- state ------------------------------------------------------------
    def set_source_folder(self, path: str | Path) -> None:
        self.source_folder = Path(path).expanduser()
        self.source_label.setText(str(self.source_folder))
        self.source_label.setToolTip(str(self.source_folder))

    def set_active_case(self, case_path: str | Path | None) -> None:
        self._active_case = str(case_path or "")
        exists = bool(self._active_case) and Path(self._active_case).exists()
        self.attach_btn.setEnabled(exists and self._info is not None)
        if exists:
            folder = Path(self._active_case).resolve().parent / "documents"
            self.attach_btn.setToolTip(
                f"Copy every verified bundle entry into the active case and link it:\n{folder}")
        else:
            self.attach_btn.setToolTip(
                "Attach verified bundle entries to the active case (open a case first)")

    def _set_loaded(self, loaded: bool) -> None:
        for button in (self.verify_btn, self.extract_sel_btn,
                       self.extract_all_btn, self.import_btn,
                       self.open_ext_btn, self.copy_btn, self.folder_btn,
                       self.close_btn):
            button.setEnabled(loaded)
        self.attach_btn.setEnabled(
            loaded and bool(self._active_case)
            and Path(self._active_case).exists())

    def _browse_bundle_dialog(self) -> None:
        start = str(self.source_folder.parent)
        path, _ = QFileDialog.getOpenFileName(
            self, "Open document bundle", start,
            "Document bundles (*.zip);;All files (*)")
        if path:
            self.load_bundle(path)

    def _load_from_input(self) -> None:
        raw = self.bundle_path.text().strip().strip('"')
        if not raw:
            self.statusMessage.emit("Enter or browse to a document bundle first.")
            return
        self.load_bundle(raw)

    # -- create / load ----------------------------------------------------
    def create_bundle(self, out_path: str | Path | None = None) -> dict[str, Any] | None:
        target = Path(out_path).expanduser() if out_path else None
        if target is None:
            suggested = self.source_folder.parent / (
                f"{self.source_folder.name or 'documents'}-bundle.zip")
            chosen, _ = QFileDialog.getSaveFileName(
                self, "Create document bundle", str(suggested),
                "Document bundles (*.zip)")
            if not chosen:
                return None
            target = Path(chosen)
        try:
            created = doc_bundle.create_documents_bundle(
                self.source_folder, target)
        except doc_bundle.BundleError as exc:
            QMessageBox.warning(self, "Bundle not created", str(exc))
            self.statusMessage.emit(f"Bundle not created: {exc}")
            return None
        self.load_bundle(target)
        message = (
            f"Created {created['name']}: {created['file_count']} file(s), "
            f"{_human_size(created['total_bytes'])} of content, "
            f"{_human_size(created['size'])} bundle")
        self.statusMessage.emit(message)
        return created

    def load_bundle(self, path: str | Path | None) -> bool:
        if path is None:
            raw = self.bundle_path.text().strip().strip('"')
            if not raw:
                self.statusMessage.emit("Choose a bundle to open first.")
                return False
            path = raw
        target = Path(path).expanduser()
        info = doc_bundle.inspect_bundle(target)
        self._info = info
        self.bundle_path.setText(str(target))
        loaded = bool(info.get("error") is None and (
            info["entries"] or info["manifest_ok"])) and not (
            info["errors"] and not info["entries"])
        self._populate(info)
        self._set_loaded(loaded)
        if info["errors"]:
            self.statusMessage.emit(
                "Bundle loaded with issues: " + "; ".join(info["errors"][:2]))
        else:
            self.statusMessage.emit(
                f"Loaded bundle {info['name']} ({info['file_count']} entry/entries, verified)")
        return loaded

    def _populate(self, info: dict[str, Any]) -> None:
        self.tree.clear()
        self.preview.clear()
        self.preview_title.setText("Preview")
        self.preview_meta.setText(
            "Select an entry to preview it. Nothing is extracted unless you "
            "choose Extract or Import.")
        if info["verified"]:
            self.state_label.setText("VERIFIED BUNDLE")
            self.state_label.setStyleSheet(f"color: {theme.GREEN};")
        elif info["entries"] or info["manifest_ok"]:
            self.state_label.setText("BUNDLE NEEDS ATTENTION")
            self.state_label.setStyleSheet(f"color: {theme.EMBER};")
        else:
            self.state_label.setText("BUNDLE COULD NOT BE OPENED")
            self.state_label.setStyleSheet(f"color: {theme.RED};")
        lines = [
            f"Bundle: {info['path']}",
            f"Created: {info['created_at'] or 'unknown'} · Source: {info['source'] or 'unknown'}",
            f"Files: {info['file_count']} · Content: {_human_size(info['total_bytes'])} · "
            f"Archive: {_human_size(info['size'])}",
        ]
        if info["bundle_sha256"]:
            lines.append(f"Archive SHA-256: {info['bundle_sha256']}")
        if info["unlisted"]:
            lines.append(
                f"Unlisted archive entries: {len(info['unlisted'])} "
                f"({', '.join(info['unlisted'][:3])})")
        if info["errors"]:
            lines.append("Issues: " + "; ".join(info["errors"][:4]))
        self.summary_label.setText("\n".join(lines))
        for row in info["entries"]:
            status = str(row["status"])
            item = QTreeWidgetItem([
                str(row["path"]),
                _human_size(int(row["size"])),
                str(row["sha256"])[:16] + "..." if row["sha256"] else "-",
                status,
            ])
            item.setData(0, Qt.ItemDataRole.UserRole, str(row["path"]))
            item.setToolTip(0, str(row["path"]))
            item.setToolTip(2, str(row.get("sha256") or ""))
            color = (theme.GREEN if status == "Verified"
                     else theme.RED if status in {"Mismatch", "Missing", "Error"}
                     else theme.MUTED)
            item.setForeground(3, QColor(color))
            self.tree.addTopLevelItem(item)
        if not info["entries"]:
            placeholder = QTreeWidgetItem([
                "No entries to show", "", "", ""])
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            self.tree.addTopLevelItem(placeholder)

    def _tree_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        if item is None or item.data(0, Qt.ItemDataRole.UserRole) is None:
            return
        self.tree.setCurrentItem(item)
        rel = self._selected_entry() or ""
        row = self._row_for(rel) or {}
        menu = QMenu(self)
        preview = menu.addAction("Preview entry")
        copy_sha = menu.addAction("Copy SHA-256")
        copy_sha.setEnabled(bool(row.get("sha256")))
        menu.addSeparator()
        extract = menu.addAction("Extract selected...")
        extract.setEnabled(bool(row.get("verified")))
        external = menu.addAction("Open externally")
        external.setEnabled(bool(row.get("verified")))
        attach = menu.addAction("Attach bundle to case")
        attach.setEnabled(bool(self._active_case)
                          and Path(self._active_case).exists()
                          and bool(self._all_verified()))
        chosen = menu.exec(self.tree.viewport().mapToGlobal(pos))
        if chosen is preview:
            self._update_preview()
        elif chosen is copy_sha and QApplication.clipboard() is not None:
            QApplication.clipboard().setText(str(row.get("sha256") or ""))
            self.statusMessage.emit("Copied entry SHA-256 to clipboard.")
        elif chosen is extract:
            self.extract_selected()
        elif chosen is external:
            self._open_external()
        elif chosen is attach:
            self.attach_to_case()

    # -- preview ----------------------------------------------------------
    def _selected_entry(self) -> str | None:
        items = self.tree.selectedItems()
        if not items:
            return None
        data = items[0].data(0, Qt.ItemDataRole.UserRole)
        return str(data) if data else None

    def _row_for(self, rel: str) -> dict[str, Any] | None:
        if not self._info:
            return None
        for row in self._info.get("entries") or []:
            if row.get("path") == rel:
                return row
        return None

    def _update_preview(self) -> None:
        rel = self._selected_entry()
        if not rel or not self._info:
            self.preview_title.setText("Preview")
            self.preview_meta.setText(
                "Select an entry to preview it. Nothing is extracted unless "
                "you choose Extract or Import.")
            self.preview.clear()
            return
        row = self._row_for(rel) or {}
        self.preview_title.setText(rel)
        self.preview_meta.setText(
            f"{_human_size(int(row.get('size') or 0))} · {row.get('status', '')} · "
            f"SHA-256 {(row.get('sha256') or '')[:16]}...")
        if not row.get("present"):
            self.preview.setPlainText(
                "This entry is missing from the archive or failed verification.")
            return
        text = doc_bundle.read_bundle_text(self._info["path"], rel)
        if text is None:
            self.preview.setPlainText(
                "Binary or unreadable entry - no text preview. Use Extract "
                "selected or Open externally to view it.")
            return
        suffix = Path(rel).suffix.lower()
        if suffix in (".md", ".markdown"):
            self.preview.setMarkdown(text)
        else:
            # HTML/source entries are previewed as plain text; untrusted
            # archive content is never rendered as active markup.
            self.preview.setPlainText(text)
        self.preview.verticalScrollBar().setValue(0)

    # -- actions ----------------------------------------------------------
    def verify_bundle(self, *, show_dialog: bool = True) -> bool:
        if not self._info:
            self.statusMessage.emit("Open or create a bundle first.")
            return False
        path = self._info["path"]
        ok = self.load_bundle(path)
        info = self._info or {}
        verified = bool(info.get("verified"))
        if verified:
            message = (
                f"Bundle verified: {info.get('file_count', 0)} file(s), every "
                "checksum matches.")
        else:
            message = (
                "Bundle needs attention: "
                + "; ".join((info.get("errors") or ["verification failed"])[:3]))
        self.statusMessage.emit(message)
        if show_dialog:
            (QMessageBox.information if verified else QMessageBox.warning)(
                self, "Bundle verification", message)
        return verified

    def _all_verified(self) -> list[str]:
        if not self._info:
            return []
        return [str(row["path"]) for row in self._info.get("entries") or []
                if row.get("verified")]

    def extract_entries(self, names: list[str], dest: str | Path | None = None, *,
                        ask: bool = True, overwrite: bool = False) -> list[str]:
        if not self._info:
            self.statusMessage.emit("Open or create a bundle first.")
            return []
        if dest is None:
            if not ask:
                return []
            start = str(self.source_folder.parent)
            chosen = QFileDialog.getExistingDirectory(
                self, "Extract bundle to folder", start)
            if not chosen:
                return []
            dest = chosen
        destination = Path(dest).expanduser()
        try:
            extracted = doc_bundle.extract_bundle(
                self._info["path"], destination, names, overwrite=overwrite)
        except doc_bundle.BundleError as exc:
            self.statusMessage.emit(f"Extraction failed: {exc}")
            if ask:
                QMessageBox.warning(self, "Extract failed", str(exc))
            return []
        if extracted:
            self.statusMessage.emit(
                f"Extracted {len(extracted)} file(s) to {destination}")
            self.documentsChanged.emit()
        else:
            self.statusMessage.emit(
                "Nothing extracted (entries already exist there or none were verified).")
        return extracted

    def extract_selected(self, dest: str | Path | None = None, *,
                         ask: bool = True) -> list[str]:
        rel = self._selected_entry()
        if not rel:
            self.statusMessage.emit("Select a bundle entry first.")
            return []
        row = self._row_for(rel) or {}
        if not row.get("verified"):
            self.statusMessage.emit(
                f"{rel} did not pass checksum verification and is not extracted.")
            return []
        return self.extract_entries([rel], dest, ask=ask)

    def extract_all(self, dest: str | Path | None = None, *,
                    ask: bool = True) -> list[str]:
        names = self._all_verified()
        if not names:
            self.statusMessage.emit("No verified entries are available to extract.")
            return []
        return self.extract_entries(names, dest, ask=ask)

    def import_to_documents(self, dest: str | Path | None = None, *,
                            ask: bool = True) -> list[str]:
        destination = Path(dest).expanduser() if dest else self.source_folder
        return self.extract_entries(
            self._all_verified(), destination, ask=ask, overwrite=False)

    def attach_to_case(self, case_path: str | Path | None = None, *,
                       ask: bool = True) -> list[dict[str, Any]]:
        """Extract verified entries to a temp folder and attach them to the case."""
        case = str(case_path or self._active_case or "")
        if not self._info:
            self.statusMessage.emit("Open or create a bundle first.")
            return []
        if not case or not Path(case).exists():
            self.statusMessage.emit("Open a case first to attach bundle entries.")
            return []
        names = self._all_verified()
        if not names:
            self.statusMessage.emit("No verified entries are available to attach.")
            return []
        temp = Path(tempfile.mkdtemp(prefix="insighthub-bundle-attach-"))
        attached: list[dict[str, Any]] = []
        try:
            extracted = doc_bundle.extract_bundle(
                self._info["path"], temp, names, overwrite=True)
            for rel in extracted:
                try:
                    result = case_mod.attach_document(
                        case, temp / rel, title=Path(rel).stem)
                except (OSError, ValueError) as exc:
                    self.statusMessage.emit(f"Could not attach {rel}: {exc}")
                    continue
                attached.append(result)
                self.caseDocumentAttached.emit(
                    str(result.get("document_path") or ""))
        except doc_bundle.BundleError as exc:
            self.statusMessage.emit(f"Could not attach bundle: {exc}")
            if ask:
                QMessageBox.warning(self, "Attach failed", str(exc))
            return attached
        finally:
            shutil.rmtree(temp, ignore_errors=True)
        if attached:
            self.statusMessage.emit(
                f"Attached {len(attached)} bundle document(s) to case "
                f"{Path(case).parent.name}")
        return attached

    def _open_external(self) -> None:
        rel = self._selected_entry()
        if not rel:
            self.statusMessage.emit("Select a bundle entry first.")
            return
        row = self._row_for(rel) or {}
        if not row.get("verified"):
            self.statusMessage.emit(
                f"{rel} did not pass checksum verification and was not opened.")
            return
        temp = Path(tempfile.mkdtemp(prefix="insighthub-bundle-"))
        extracted = self.extract_entries([rel], temp, ask=False)
        if extracted:
            target = temp / extracted[0]
            if open_file_externally(target):
                self.statusMessage.emit(f"Opened {rel} from a temporary extract")
            else:
                self.statusMessage.emit(f"Could not open {rel}")

    def _copy_path(self) -> None:
        if not self._info:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self._info["path"])
        self.statusMessage.emit(f"Copied bundle path: {self._info['path']}")

    def _open_bundle_folder(self) -> None:
        if not self._info:
            return
        folder = Path(self._info["path"]).parent
        if open_folder(folder):
            self.statusMessage.emit(f"Opened bundle folder: {folder}")
        else:
            self.statusMessage.emit(f"Could not open {folder}")

    def close_bundle(self) -> None:
        self._info = None
        self.bundle_path.clear()
        self.tree.clear()
        self.preview.clear()
        self.preview_title.setText("Preview")
        self.preview_meta.setText(
            "Select an entry to preview it. Nothing is extracted unless you "
            "choose Extract or Import.")
        self.summary_label.setText(
            "Create a bundle from the documents folder, or open an existing "
            "bundle to explore and verify its contents.")
        self.state_label.setText("NO BUNDLE LOADED")
        self.state_label.setStyleSheet("")
        self._set_loaded(False)
        self.statusMessage.emit("Bundle closed.")
