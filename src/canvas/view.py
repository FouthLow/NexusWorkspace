import math
import uuid
from pathlib import Path

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QInputDialog,
    QMenu,
)

from canvas.items import (
    ConnectionItem,
    FrameItem,
    NodeItem,
    _create_group_from_nodes,
    _notify_scene_changed,
)


class CanvasView(QGraphicsView):
    connect_click = Signal(object)
    files_dropped = Signal(list, object)  # (list[Path], QPointF scene_pos)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._main_window = parent

        scene = QGraphicsScene(self)
        scene.setSceneRect(-5000, -5000, 10000, 10000)
        self.setScene(scene)

        self.setRenderHint(QPainter.Antialiasing, True)
        self.setRenderHint(QPainter.TextAntialiasing, True)
        self.setRenderHint(QPainter.SmoothPixmapTransform, True)

        self.setViewportUpdateMode(QGraphicsView.SmartViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)

        self.setBackgroundBrush(QBrush(QColor("#0b0b0e")))

        # Grid options (siap disambungkan ke menu Settings nanti)
        self.grid_style = "dots"  # "dots" | "lines" | "none"
        self.grid_size = 28

        self._panning = False
        self._last_mouse = None
        self._space_down = False
        self.connect_mode = False

        self.setFocusPolicy(Qt.StrongFocus)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setAcceptDrops(True)

    # ==================================================
    # DRAG & DROP FILE DARI FOLDER / EXPLORER KE CANVAS
    # ==================================================

    def _extract_local_files(self, mime_data):
        if not mime_data.hasUrls():
            return []
        return [
            Path(url.toLocalFile())
            for url in mime_data.urls()
            if url.isLocalFile() and Path(url.toLocalFile()).is_file()
        ]

    def dragEnterEvent(self, event):
        if self._extract_local_files(event.mimeData()):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if self._extract_local_files(event.mimeData()):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        files = self._extract_local_files(event.mimeData())
        if files:
            scene_pos = self.mapToScene(event.position().toPoint())
            self.files_dropped.emit(files, QPointF(scene_pos))
            event.acceptProposedAction()
            return
        super().dropEvent(event)

    # ==================================================
    # BACKGROUND GRID
    # ==================================================

    def drawBackground(self, painter, rect):
        painter.fillRect(rect, QColor("#0b0b0e"))

        if self.grid_style == "none":
            return

        scale = max(0.01, self.transform().m11())
        if scale < 0.35:
            return

        step = self.grid_size
        while step * scale < 16:
            step *= 2

        left = int(math.floor(rect.left() / step)) * step
        top = int(math.floor(rect.top() / step)) * step
        right = int(math.ceil(rect.right()))
        bottom = int(math.ceil(rect.bottom()))

        painter.save()
        if self.grid_style == "lines":
            minor_pen = QPen(QColor("#171922"), 1.0 / scale)
            major_pen = QPen(QColor("#232634"), 1.2 / scale)
            major_step = step * 4

            for x in range(left, right + step, step):
                painter.setPen(major_pen if (x % major_step == 0) else minor_pen)
                painter.drawLine(x, top, x, bottom)
            for y in range(top, bottom + step, step):
                painter.setPen(major_pen if (y % major_step == 0) else minor_pen)
                painter.drawLine(left, y, right, y)
        else:
            minor_pen = QPen(QColor("#20222d"), 1.6 / scale if scale < 1.0 else 1.8)
            major_pen = QPen(QColor("#313445"), 2.3 / scale if scale < 1.0 else 2.5)
            major_step = step * 4

            for x in range(left, right + step, step):
                is_major_x = (x % major_step) == 0
                for y in range(top, bottom + step, step):
                    is_major = is_major_x and ((y % major_step) == 0)
                    painter.setPen(major_pen if is_major else minor_pen)
                    painter.drawPoint(x, y)
        painter.restore()

    # ==================================================
    # HELPERS
    # ==================================================

    def _owner(self):
        return self._main_window or self.window()

    def center_on_items(self):
        if self.scene() is None:
            return
        items_rect = self.scene().itemsBoundingRect()
        if not items_rect.isNull() and items_rect.isValid():
            self.centerOn(items_rect.center())

    def is_editing_text(self):
        if self.scene() is None:
            return False

        focus_item = self.scene().focusItem()
        while focus_item is not None:
            if isinstance(focus_item, QGraphicsTextItem):
                has_editor_flag = bool(
                    focus_item.textInteractionFlags() & Qt.TextEditorInteraction
                )
                if has_editor_flag and focus_item.hasFocus():
                    return True
            focus_item = focus_item.parentItem()

        return False

    def reset_pan_state(self):
        self._space_down = False
        self._panning = False
        self._last_mouse = None
        if not self.connect_mode:
            self.setDragMode(QGraphicsView.RubberBandDrag)
            self.viewport().unsetCursor()
        else:
            self.viewport().setCursor(Qt.CrossCursor)

    def _spawn_node_at(self, kind, scene_pos):
        owner = self._owner()
        if owner is not None and hasattr(owner, "_new_node"):
            if getattr(owner, "document_path", None) is None:
                return
            if hasattr(owner, "_record_undo_before_mutation"):
                owner._record_undo_before_mutation()
            owner._new_node(kind, pos=(scene_pos.x() - 135, scene_pos.y() - 90))
            if hasattr(owner, "_sync_snapshot_baseline"):
                owner._sync_snapshot_baseline()
        elif self.scene() is not None:
            node = NodeItem(uuid.uuid4().hex[:10], kind=kind)
            node.setPos(scene_pos.x() - 135, scene_pos.y() - 90)
            self.scene().addItem(node)

    def _duplicate_selected_nodes(self):
        scene = self.scene()
        if scene is None:
            return
        selected_nodes = [
            item for item in scene.selectedItems() if isinstance(item, NodeItem)
        ]
        if not selected_nodes:
            return

        owner = self._owner()
        if owner is not None and hasattr(owner, "_record_undo_before_mutation"):
            owner._record_undo_before_mutation()

        scene.clearSelection()
        for node in selected_nodes:
            pos = (node.x() + 34, node.y() + 34)
            if owner is not None and hasattr(owner, "_new_node"):
                clone = owner._new_node(
                    kind=node.kind,
                    title=f"{node.title_item.toPlainText()} (copy)",
                    body=node.body_item.toPlainText(),
                    image_path=node.image_path,
                    pos=pos,
                )
                clone.set_tags(list(node.tags))
                clone.set_accent_color(node.accent_color)
            else:
                clone = NodeItem(
                    uuid.uuid4().hex[:10],
                    kind=node.kind,
                    title=f"{node.title_item.toPlainText()} (copy)",
                    body=node.body_item.toPlainText(),
                    image_path=node.image_path,
                    tags=list(node.tags),
                    accent_color=node.accent_color,
                )
                clone.setPos(pos[0], pos[1])
                scene.addItem(clone)
            clone.setSelected(True)

        if owner is not None and hasattr(owner, "_sync_snapshot_baseline"):
            owner._sync_snapshot_baseline()
        _notify_scene_changed(selected_nodes[0])

    # ==================================================
    # CONTEXT MENU (EMPTY CANVAS)
    # ==================================================

    def contextMenuEvent(self, event):
        hit_item = self.itemAt(event.pos())
        if hit_item is not None:
            super().contextMenuEvent(event)
            return

        scene_pos = self.mapToScene(event.pos())
        owner = self._owner()

        menu = QMenu(self)
        add_note_act = menu.addAction("Add Note Here")
        add_code_act = menu.addAction("Add Code Here")
        add_img_act = menu.addAction("Import Image...")
        menu.addSeparator()
        select_all_act = menu.addAction("Select All Nodes (Ctrl+A)")
        fit_act = menu.addAction("Fit View")
        reset_zoom_act = menu.addAction("Reset Zoom (100%)")

        chosen = menu.exec(event.globalPos())
        if chosen is None:
            return
        if chosen == add_note_act:
            self._spawn_node_at("note", scene_pos)
        elif chosen == add_code_act:
            self._spawn_node_at("code", scene_pos)
        elif chosen == add_img_act:
            if owner is not None and hasattr(owner, "add_image"):
                owner.add_image()
        elif chosen == select_all_act and self.scene() is not None:
            for item in self.scene().items():
                if isinstance(item, NodeItem) and item.isVisible():
                    item.setSelected(True)
        elif chosen == fit_act:
            if owner is not None and hasattr(owner, "fit_canvas_view"):
                owner.fit_canvas_view()
            else:
                self.center_on_items()
        elif chosen == reset_zoom_act:
            if owner is not None and hasattr(owner, "_reset_zoom"):
                owner._reset_zoom()
            else:
                self.resetTransform()

    # ==================================================
    # MOUSE & KEYBOARD EVENTS
    # ==================================================

    def focusOutEvent(self, event):
        self.reset_pan_state()
        super().focusOutEvent(event)

    def wheelEvent(self, event):
        current = self.transform().m11()
        factor = 1.12 if event.angleDelta().y() > 0 else 1 / 1.12
        new_zoom = current * factor

        if 0.25 <= new_zoom <= 3.0:
            self.scale(factor, factor)
            owner = self._owner()
            if owner is not None and hasattr(owner, "_sync_zoom_label"):
                owner._sync_zoom_label()

        event.accept()

    def keyPressEvent(self, event):
        key = event.key()
        mods = event.modifiers()

        if key == Qt.Key_Space:
            if self.is_editing_text():
                self.reset_pan_state()
                super().keyPressEvent(event)
                return

            if not event.isAutoRepeat():
                self._space_down = True
                self.setDragMode(QGraphicsView.NoDrag)
                self.viewport().setCursor(Qt.OpenHandCursor)

            event.accept()
            return

        if not self.is_editing_text() and self.scene() is not None:
            # Delete / Backspace
            if key in (Qt.Key_Delete, Qt.Key_Backspace):
                owner = self._owner()
                if owner is not None and hasattr(owner, "delete_selected"):
                    owner.delete_selected()
                for item in list(self.scene().selectedItems()):
                    if isinstance(item, ConnectionItem):
                        item.cut_and_remove()
                    elif isinstance(item, FrameItem):
                        item.ungroup()
                event.accept()
                return

            # Ctrl+G -> Group selected nodes into FrameItem
            if (
                key == Qt.Key_G
                and (mods & Qt.ControlModifier)
                and not (mods & Qt.ShiftModifier)
            ):
                nodes = [
                    i for i in self.scene().selectedItems() if isinstance(i, NodeItem)
                ]
                if nodes:
                    title, ok = QInputDialog.getText(
                        self, "New Group", "Group name:", text="Group"
                    )
                    if ok:
                        _create_group_from_nodes(
                            self.scene(), nodes, title.strip() or "Group"
                        )
                event.accept()
                return

            # Ctrl+Shift+G -> Ungroup selected FrameItem(s)
            if (
                key == Qt.Key_G
                and (mods & Qt.ControlModifier)
                and (mods & Qt.ShiftModifier)
            ):
                frames = [
                    i for i in self.scene().selectedItems() if isinstance(i, FrameItem)
                ]
                for frame in frames:
                    frame.ungroup()
                event.accept()
                return

            # Ctrl+D -> Duplicate selected node(s)
            if key == Qt.Key_D and (mods & Qt.ControlModifier):
                self._duplicate_selected_nodes()
                event.accept()
                return

            # Ctrl+A -> Select all visible nodes
            if key == Qt.Key_A and (mods & Qt.ControlModifier):
                for item in self.scene().items():
                    if isinstance(item, NodeItem) and item.isVisible():
                        item.setSelected(True)
                event.accept()
                return

        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key_Space:
            if self.is_editing_text():
                self.reset_pan_state()
                super().keyReleaseEvent(event)
                return

            if not event.isAutoRepeat():
                self.reset_pan_state()
            event.accept()
            return

        super().keyReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if (
            event.button() == Qt.LeftButton
            and not self.connect_mode
            and self.itemAt(event.position().toPoint()) is None
        ):
            scene_pos = self.mapToScene(event.position().toPoint())
            self._spawn_node_at("note", scene_pos)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if self.connect_mode and event.button() == Qt.LeftButton:
            item = self.itemAt(event.position().toPoint())
            while item is not None and not hasattr(item, "node_id"):
                item = item.parentItem()

            self.connect_click.emit(item)
            event.accept()
            return

        if event.button() == Qt.MiddleButton or (
            self._space_down
            and event.button() == Qt.LeftButton
            and not self.is_editing_text()
        ):
            self._panning = True
            self._last_mouse = event.position().toPoint()
            self.viewport().setCursor(Qt.ClosedHandCursor)
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._panning and self._last_mouse is not None:
            pos = event.position().toPoint()
            delta = pos - self._last_mouse
            self._last_mouse = pos

            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - delta.x()
            )
            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - delta.y()
            )
            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._panning:
            self._panning = False
            self._last_mouse = None
            self.viewport().setCursor(
                Qt.OpenHandCursor
                if self._space_down
                else (Qt.CrossCursor if self.connect_mode else Qt.ArrowCursor)
            )
            event.accept()
            return

        super().mouseReleaseEvent(event)
