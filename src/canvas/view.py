from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter
from PySide6.QtWidgets import (
    QGraphicsView,
    QGraphicsScene,
    QGraphicsTextItem,
)


class CanvasView(QGraphicsView):
    connect_click = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)

        scene = QGraphicsScene(self)
        scene.setSceneRect(-5000, -5000, 10000, 10000)
        self.setScene(scene)

        self.setRenderHint(QPainter.Antialiasing, False)
        self.setRenderHint(QPainter.TextAntialiasing, False)

        self.setOptimizationFlag(
            QGraphicsView.DontSavePainterState,
            False,
        )

        self.setOptimizationFlag(
            QGraphicsView.DontAdjustForAntialiasing,
            False,
        )

        self.setViewportUpdateMode(
            QGraphicsView.FullViewportUpdate
        )

        self.setTransformationAnchor(
            QGraphicsView.AnchorUnderMouse,
        )
        self.setResizeAnchor(
            QGraphicsView.AnchorUnderMouse,
        )

        self.setBackgroundBrush(
            QBrush(QColor("#17191f")),
        )

        self._panning = False
        self._last_mouse = None
        self._space_down = False
        self.connect_mode = False

        self.setFocusPolicy(Qt.StrongFocus)
        self.setDragMode(QGraphicsView.RubberBandDrag)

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
                    focus_item.textInteractionFlags()
                    & Qt.TextEditorInteraction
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

    def focusOutEvent(self, event):
        self.reset_pan_state()
        super().focusOutEvent(event)

    def wheelEvent(self, event):
        current = self.transform().m11()

        factor = (
            1.12
            if event.angleDelta().y() > 0
            else 1 / 1.12
        )

        minimum_zoom = 0.35
        maximum_zoom = 2.5

        new_zoom = current * factor

        if minimum_zoom <= new_zoom <= maximum_zoom:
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
                if self.parent() is not None and hasattr(
                    self.parent(), "delete_selected"
                ):
                    self.parent().delete_selected()

                event.accept()
                return

        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key_Space:
            if self.is_editing_text():
                self.reset_pan_state()
                super().keyReleaseEvent(event)
                return

            if event.isAutoRepeat():
                event.accept()
                return

            self.reset_pan_state()
            event.accept()
            return

        super().keyReleaseEvent(event)

    def mousePressEvent(self, event):
        if (
            self.connect_mode
            and event.button() == Qt.LeftButton
        ):
            item = self.itemAt(
                event.position().toPoint(),
            )

            while (
                item is not None
                and not hasattr(item, "node_id")
            ):
                item = item.parentItem()

            self.connect_click.emit(item)
            event.accept()
            return

        if (
            event.button() == Qt.MiddleButton
            or (
                self._space_down
                and event.button() == Qt.LeftButton
                and not self.is_editing_text()
            )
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
                self.horizontalScrollBar().value() - delta.x(),
            )

            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - delta.y(),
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
                else Qt.ArrowCursor,
            )

            event.accept()
            return

        super().mouseReleaseEvent(event)