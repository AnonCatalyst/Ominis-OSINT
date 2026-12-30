"""Maltego-style case graph view for InsightHub.

Renders ``ominis_src.case.build_graph`` output as an interactive node/link
canvas: draggable nodes, pan, zoom, search/filter, PNG export and pivot
requests on double-click. No external graph library is required.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImage,
                           QLinearGradient, QPainter, QPainterPath, QPen)
from PySide6.QtWidgets import (QFrame, QGraphicsItem, QGraphicsPathItem,
                               QGraphicsScene, QGraphicsView, QMenu)

from . import theme

KIND_COLORS = {
    "handle": theme.GREEN,
    "domain": theme.GLOW,
    "email": theme.EMBER,
    "phone": "#ff9f6b",
    "url": "#89c7ff",
    "ip": "#6ee7d0",
    "wallet": "#f7c873",
    "user_id": "#a9bdf0",
    "other": "#9fb3d9",
    "profile": theme.VIOLET,
    "record": "#6f9ee8",
    "source": "#ffd479",
    "cluster": "#f78bd4",
}

KIND_LABELS = {
    "handle": "Handle",
    "domain": "Domain",
    "email": "Email",
    "phone": "Phone",
    "url": "URL",
    "ip": "IP address",
    "wallet": "Wallet",
    "user_id": "Account ID",
    "other": "Entity",
    "profile": "Profile",
    "record": "Result",
    "source": "Source query",
    "cluster": "Cluster",
}


def kind_color(kind: str) -> str:
    return KIND_COLORS.get(str(kind or "").lower(), KIND_COLORS["other"])


class GraphNodeItem(QGraphicsItem):
    """Rounded node pill with a type-colour accent and selectable state."""

    def __init__(self, node: dict[str, Any], scene: "CaseGraphScene") -> None:
        super().__init__()
        self.node = dict(node)
        self._scene = scene
        self.edges: list["GraphEdgeItem"] = []
        self.kind = str(node.get("kind") or "other").lower()
        self.label = str(node.get("label") or node.get("value") or node.get("id") or "node")
        self.short_label = (self.label if len(self.label) <= 30
                            else self.label[:28].rstrip() + "…")
        font = QFont("Segoe UI", 9)
        font.setWeight(QFont.Weight.DemiBold)
        fm = QFontMetricsF(font)
        self._font = font
        self._width = max(86.0, min(250.0, fm.horizontalAdvance(self.short_label) + 34.0))
        self._height = 34.0
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        self.setZValue(2)
        self.setToolTip(f"{KIND_LABELS.get(self.kind, self.kind)}: {self.label}")
        self._hover = False

    def boundingRect(self) -> QRectF:  # noqa: N802 - Qt API
        return QRectF(-self._width / 2 - 2, -self._height / 2 - 2,
                      self._width + 4, self._height + 4)

    def shape(self) -> QPainterPath:
        path = QPainterPath()
        path.addRoundedRect(QRectF(-self._width / 2, -self._height / 2,
                                   self._width, self._height), 10, 10)
        return path

    def paint(self, painter: QPainter, option, widget=None) -> None:  # noqa: D102
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(-self._width / 2, -self._height / 2,
                      self._width, self._height)
        accent = QColor(kind_color(self.kind))
        selected = bool(self.isSelected())
        hover = self._hover
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor("#142542" if not hover else "#1a3156"))
        grad.setColorAt(1.0, QColor("#0c1730" if not hover else "#12233f"))
        painter.setBrush(QBrush(grad))
        border = QColor(theme.GOLD) if selected else (
            accent.lighter(125) if hover else QColor("#3d5f93"))
        painter.setPen(QPen(border, 2.2 if selected else 1.3))
        painter.drawRoundedRect(rect, 10, 10)
        # Left type stripe.
        stripe = QRectF(-self._width / 2 + 1.5, -self._height / 2 + 4,
                        5.0, self._height - 8)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(accent))
        painter.drawRoundedRect(stripe, 2.5, 2.5)
        # Small type glyph dot.
        painter.setBrush(QBrush(accent))
        painter.drawEllipse(QPointF(-self._width / 2 + 18, 0), 3.5, 3.5)
        painter.setFont(self._font)
        painter.setPen(QPen(QColor(theme.INK)))
        text_rect = QRectF(-self._width / 2 + 26, -self._height / 2,
                           self._width - 34, self._height)
        painter.drawText(text_rect, int(Qt.AlignmentFlag.AlignVCenter |
                                        Qt.AlignmentFlag.AlignLeft),
                         self.short_label)

    def hoverEnterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().hoverLeaveEvent(event)

    def itemChange(self, change, value):  # noqa: N802
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            for edge in self.edges:
                edge.update_geometry()
        elif change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            self.update()
        return super().itemChange(change, value)


class GraphEdgeItem(QGraphicsPathItem):
    """Straight link between two nodes with a subtle relation colour."""

    def __init__(self, edge: dict[str, Any], source: GraphNodeItem,
                 target: GraphNodeItem) -> None:
        super().__init__()
        self.edge = dict(edge)
        self.source = source
        self.target = target
        self.source.edges.append(self)
        self.target.edges.append(self)
        self.setZValue(1)
        self.setToolTip(str(edge.get("relation") or "link"))
        self.update_geometry()

    def update_geometry(self) -> None:
        a, b = self.source.scenePos(), self.target.scenePos()
        path = QPainterPath(a)
        path.lineTo(b)
        self.setPath(path)
        relation = str(self.edge.get("relation") or "link")
        color = kind_color(self.source.kind)
        selected = self.source.isSelected() or self.target.isSelected()
        pen_color = QColor(theme.GOLD) if selected else QColor(color)
        pen_color.setAlpha(225 if selected else 105)
        pen = QPen(pen_color, 2.6 if selected else 1.7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        if relation in {"link", "reason"}:
            pen.setStyle(Qt.PenStyle.DashLine)
        self.setPen(pen)

    def paint(self, painter: QPainter, option, widget=None) -> None:  # noqa: D102
        self.update_geometry()
        super().paint(painter, option, widget)


class CaseGraphScene(QGraphicsScene):
    """Scene laying out a case graph deterministically (force-directed)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.graph: dict[str, Any] = {"nodes": [], "edges": []}
        self.node_items: dict[str, GraphNodeItem] = {}
        self.edge_items: list[GraphEdgeItem] = []
        self.setBackgroundBrush(QBrush(QColor(theme.BG)))

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: N802
        """Luxury midnight canvas with a faint sapphire vignette and dot grid."""
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor("#0a142b"))
        grad.setColorAt(0.55, QColor("#060c18"))
        grad.setColorAt(1.0, QColor("#0c0e1c"))
        painter.fillRect(rect, grad)
        step = 44
        left = int(math.floor(rect.left() / step) * step)
        top = int(math.floor(rect.top() / step) * step)
        dot = QColor(theme.GOLD)
        dot.setAlpha(22)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(dot))
        x = left
        while x < rect.right():
            y = top
            while y < rect.bottom():
                painter.drawEllipse(QPointF(x, y), 1.2, 1.2)
                y += step
            x += step

    def set_graph(self, graph: dict[str, Any], *, relayout: bool = True) -> None:
        self.clear()
        self.node_items = {}
        self.edge_items = []
        self.graph = graph if isinstance(graph, dict) else {"nodes": [], "edges": []}
        for node in self.graph.get("nodes", []) or []:
            if not isinstance(node, dict) or not node.get("id"):
                continue
            item = GraphNodeItem(node, self)
            self.addItem(item)
            self.node_items[str(node["id"])] = item
        for edge in self.graph.get("edges", []) or []:
            if not isinstance(edge, dict):
                continue
            src = self.node_items.get(str(edge.get("source") or ""))
            dst = self.node_items.get(str(edge.get("target") or ""))
            if src is None or dst is None:
                continue
            item = GraphEdgeItem(edge, src, dst)
            self.addItem(item)
            self.edge_items.append(item)
        if relayout:
            self.relayout()
        bounds = self.itemsBoundingRect()
        if not bounds.isNull():
            self.setSceneRect(bounds.adjusted(-220, -180, 220, 180))
        else:
            self.setSceneRect(-600, -400, 1200, 800)

    def relayout(self) -> None:
        nodes = list(self.node_items.values())
        n = len(nodes)
        if n == 0:
            return
        # Deterministic phyllotaxis seed followed by bounded repulsion/attraction.
        radius = max(180.0, min(640.0, 28.0 * math.sqrt(n)))
        positions: dict[str, list[float]] = {}
        for index, item in enumerate(nodes):
            angle = index * 2.399963229728653
            ring = radius * (0.35 + 0.65 * ((index % 9) / 8.0))
            positions[item.node["id"]] = [math.cos(angle) * ring,
                                          math.sin(angle) * ring * 0.72]
        edges = [(e.source.node["id"], e.target.node["id"]) for e in self.edge_items]
        k = radius * 0.95
        iterations = 90 if n <= 80 else (55 if n <= 160 else 35)
        for step in range(iterations):
            temp = 1.0 - step / max(1, iterations)
            disp = {node_id: [0.0, 0.0] for node_id in positions}
            ids = list(positions)
            for i in range(n):
                a = positions[ids[i]]
                da = disp[ids[i]]
                for j in range(i + 1, n):
                    b = positions[ids[j]]
                    dx = a[0] - b[0]
                    dy = a[1] - b[1]
                    dist = math.hypot(dx, dy) or 0.01
                    force = (k * k) / dist * 0.035
                    ux, uy = dx / dist, dy / dist
                    da[0] += ux * force
                    da[1] += uy * force
                    db = disp[ids[j]]
                    db[0] -= ux * force
                    db[1] -= uy * force
            for src, dst in edges:
                a, b = positions[src], positions[dst]
                dx, dy = b[0] - a[0], b[1] - a[1]
                dist = math.hypot(dx, dy) or 0.01
                force = (dist * dist) / k * 0.055
                ux, uy = dx / dist, dy / dist
                disp[src][0] += ux * force
                disp[src][1] += uy * force
                disp[dst][0] -= ux * force
                disp[dst][1] -= uy * force
            cooling = 0.85 * max(0.08, temp)
            for node_id, p in positions.items():
                # Gentle gravity keeps disconnected nodes near the cluster.
                disp[node_id][0] -= p[0] * 0.012
                disp[node_id][1] -= p[1] * 0.012
                length = math.hypot(*disp[node_id])
                if length > 0:
                    limit = min(length, cooling * 80.0)
                    p[0] += disp[node_id][0] / length * limit
                    p[1] += disp[node_id][1] / length * limit
        min_x = min(p[0] for p in positions.values())
        max_x = max(p[0] for p in positions.values())
        min_y = min(p[1] for p in positions.values())
        max_y = max(p[1] for p in positions.values())
        cx = (min_x + max_x) / 2
        cy = (min_y + max_y) / 2
        for node_id, item in self.node_items.items():
            p = positions[node_id]
            item.setPos(p[0] - cx, p[1] - cy)
        for edge in self.edge_items:
            edge.update_geometry()


class CaseGraphView(QGraphicsView):
    """Interactive graph canvas embedded in the InsightHub Graph tab."""

    nodeSelected = Signal(dict)
    pivotRequested = Signal(str, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = CaseGraphScene(self)
        self.setScene(self._scene)
        self.setRenderHints(QPainter.RenderHint.Antialiasing |
                            QPainter.RenderHint.TextAntialiasing |
                            QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.SmartViewportUpdate)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMinimumHeight(320)
        self.setStyleSheet(f"background: {theme.BG}; border: 1px solid {theme.GOLD_DIM};"
                           " border-radius: 12px;")
        self._panning = False
        self._pan_start = QPointF()
        self._pan_moved = False
        self._filter_query = ""
        self._filter_kind = ""
        self._scene.selectionChanged.connect(self._emit_selection)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context_menu)

    def set_graph(self, graph: dict[str, Any], *, relayout: bool = True,
                  fit: bool = True) -> None:
        self._scene.set_graph(graph, relayout=relayout)
        self.apply_filter(self._filter_query, self._filter_kind)
        if fit and self._scene.node_items:
            self.fit_graph()

    def fit_graph(self) -> None:
        if not self._scene.node_items:
            return
        rect = self._scene.itemsBoundingRect().adjusted(-70, -50, 70, 50)
        self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        if self.transform().m11() > 1.25:
            self.resetTransform()
            self.scale(1.25, 1.25)
            self.centerOn(rect.center())

    def zoom(self, factor: float) -> None:
        current = self.transform().m11()
        target = max(0.12, min(4.5, current * factor))
        self.scale(target / max(current, 0.0001), target / max(current, 0.0001))

    def apply_filter(self, query: str = "", kind: str = "") -> None:
        self._filter_query = str(query or "")
        self._filter_kind = str(kind or "")
        text = self._filter_query.strip().casefold()
        kind = self._filter_kind.strip().lower()
        visible: set[str] = set()
        for node_id, item in self._scene.node_items.items():
            node = item.node
            kind_ok = not kind or item.kind == kind
            hay = " ".join(str(node.get(k) or "") for k in
                           ("label", "value", "platform", "url", "engine")).casefold()
            text_ok = not text or text in hay
            item.setVisible(kind_ok)
            if kind_ok and text:
                item.setOpacity(1.0 if text_ok else 0.14)
            else:
                item.setOpacity(1.0)
            if kind_ok:
                visible.add(node_id)
        for edge in self._scene.edge_items:
            src_ok = edge.source.node["id"] in visible
            dst_ok = edge.target.node["id"] in visible
            edge.setVisible(src_ok and dst_ok)
            if text and src_ok and dst_ok:
                src_hay = " ".join(str(edge.source.node.get(k) or "") for k in
                                   ("label", "value", "platform", "url")).casefold()
                dst_hay = " ".join(str(edge.target.node.get(k) or "") for k in
                                   ("label", "value", "platform", "url")).casefold()
                edge.setOpacity(1.0 if (text in src_hay or text in dst_hay) else 0.16)
            else:
                edge.setOpacity(1.0)

    def _emit_selection(self) -> None:
        items = self._scene.selectedItems()
        for item in items:
            if isinstance(item, GraphNodeItem):
                self.nodeSelected.emit(dict(item.node))
                return

    def selected_node(self) -> dict[str, Any] | None:
        for item in self._scene.selectedItems():
            if isinstance(item, GraphNodeItem):
                return dict(item.node)
        return None

    def _node_at(self, view_pos) -> GraphNodeItem | None:
        for item in self.items(view_pos):
            if isinstance(item, GraphNodeItem):
                return item
        return None

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._node_at(event.position().toPoint()) is None:
            self._panning = True
            self._pan_start = event.position()
            self._pan_moved = False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._panning:
            delta = event.position() - self._pan_start
            self._pan_start = event.position()
            if abs(delta.x()) + abs(delta.y()) > 1:
                self._pan_moved = True
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - int(delta.x()))
            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - int(delta.y()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._panning:
            self._panning = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            if not self._pan_moved:
                self._scene.clearSelection()
                self.nodeSelected.emit({})
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        item = self._node_at(event.position().toPoint())
        if isinstance(item, GraphNodeItem):
            node = item.node
            kind = str(node.get("kind") or "")
            value = str(node.get("value") or node.get("handle") or node.get("url")
                        or node.get("platform") or node.get("label") or "")
            if kind == "handle":
                self.pivotRequested.emit("username", value)
                return
            if value:
                self.pivotRequested.emit("search", value)
                return
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802
        delta = event.angleDelta().y()
        if delta:
            self.zoom(1.13 if delta > 0 else 0.885)
            event.accept()
            return
        super().wheelEvent(event)

    def _context_menu(self, pos) -> None:
        item = self._node_at(pos)
        if not isinstance(item, GraphNodeItem):
            return
        node = item.node
        menu = QMenu(self)
        activate = menu.addAction("Use as next investigation target")
        copy_action = menu.addAction("Copy node value")
        chosen = menu.exec(self.mapToGlobal(pos))
        if chosen is activate:
            kind = str(node.get("kind") or "")
            value = str(node.get("value") or node.get("handle")
                        or node.get("url") or node.get("label") or "")
            self.pivotRequested.emit("username" if kind == "handle" else "search", value)
        elif chosen is copy_action:
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText(str(
                node.get("value") or node.get("url") or node.get("label") or ""))

    def export_png(self, path: str | Path, width: int = 1800, height: int = 1100) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        scene_rect = self._scene.itemsBoundingRect()
        if scene_rect.isNull():
            scene_rect = QRectF(-500, -350, 1000, 700)
        scene_rect = scene_rect.adjusted(-80, -60, 80, 60)
        image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QColor(theme.BG))
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        self._scene.render(painter, QRectF(0, 0, width, height), scene_rect,
                           Qt.AspectRatioMode.KeepAspectRatio)
        painter.end()
        image.save(str(target))
        return target
