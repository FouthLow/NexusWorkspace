import math

from pathlib import Path
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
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

        self.setBackgroundBrush(QBrush(QColor("#0d0d0f")))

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


    def drawBackground(self, painter, rect):
        super().drawBackground(painter, rect)

        # Skip grid dots when zoomed far out to keep panning smooth
        if self.transform().m11() < 0.45:
            return

        grid_size = 28
        left = int(math.floor(rect.left() / grid_size)) * grid_size
        top = int(math.floor(rect.top() / grid_size)) * grid_size

        painter.setPen(QPen(QColor("#23232a"), 1.6))

        x = left
        while x <= rect.right():
            y = top
            while y <= rect.bottom():
                painter.drawPoint(x, y)
                y += grid_size
            x += grid_size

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

    def focusOutEvent(self, event):
        self.reset_pan_state()
        super().focusOutEvent(event)

    def wheelEvent(self, event):
        current = self.transform().m11()
        factor = 1.12 if event.angleDelta().y() > 0 else 1 / 1.12
        new_zoom = current * factor

        if 0.35 <= new_zoom <= 2.5:
            self.scale(factor, factor)

        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space:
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

        if event.key() == Qt.Key_Delete:
            if not self.is_editing_text():
                owner = self._main_window or self.window()
                if owner is not None and hasattr(owner, "delete_selected"):
                    owner.delete_selected()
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
