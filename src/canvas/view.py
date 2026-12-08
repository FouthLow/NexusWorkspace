
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter
from PySide6.QtWidgets import (
    QGraphicsView,
    QGraphicsScene,
    QGraphicsTextItem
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

        self.setViewportUpdateMode(
            QGraphicsView.MinimalViewportUpdate
        )

        self.setOptimizationFlag(
            QGraphicsView.DontSavePainterState,
            True
        )

        self.setOptimizationFlag(
            QGraphicsView.DontAdjustForAntialiasing,
            True
        )

        self.setTransformationAnchor(
            QGraphicsView.AnchorUnderMouse
        )

        self.setResizeAnchor(
            QGraphicsView.AnchorUnderMouse
        )

        self.setViewportUpdateMode(
            QGraphicsView.BoundingRectViewportUpdate
        )

        self.setBackgroundBrush(
            QBrush(QColor("#17191f"))
        )

        self._panning = False
        self._last_mouse = None
        self._space_down = False
        self.connect_mode = False

        self.setFocusPolicy(Qt.StrongFocus)

    def is_editing_text(self):
        focus_item = self.scene().focusItem()

        while focus_item is not None:
            if isinstance(focus_item, QGraphicsTextItem):
                return bool(
                    focus_item.textInteractionFlags()
                    & Qt.TextEditorInteraction
                )

            focus_item = focus_item.parentItem()

        return False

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
        # Space must remain a normal character while editing.
        if event.key() == Qt.Key_Space:
            if self.is_editing_text():
                super().keyPressEvent(event)
                return

            self._space_down = True
            self.setDragMode(QGraphicsView.NoDrag)
            self.viewport().setCursor(Qt.OpenHandCursor)
            event.accept()
            return

        if event.key() == Qt.Key_Delete:
            if not self.is_editing_text():
                if self.parent() is not None:
                    self.parent().delete_selected()

                event.accept()
                return

        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key_Space:
            if self.is_editing_text():
                super().keyReleaseEvent(event)
                return

            self._space_down = False
            self._panning = False

            self.setDragMode(
                QGraphicsView.RubberBandDrag
            )

            self.viewport().unsetCursor()
            event.accept()
            return

        super().keyReleaseEvent(event)

    def mousePressEvent(self, event):
        if (
            self.connect_mode
            and event.button() == Qt.LeftButton
        ):
            item = self.itemAt(
                event.position().toPoint()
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

            self.viewport().setCursor(
                Qt.OpenHandCursor
                if self._space_down
                else Qt.ArrowCursor
            )

            event.accept()
            return

        super().mouseReleaseEvent(event)
