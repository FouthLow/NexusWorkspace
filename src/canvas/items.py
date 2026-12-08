
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QColor, QBrush, QPen, QFont, QPainterPath, QPixmap
from PySide6.QtWidgets import QGraphicsItem, QGraphicsTextItem, QGraphicsPathItem


MIN_NODE_W = 270
MAX_NODE_W = 560
MIN_NODE_H = 190


class NodeItem(QGraphicsItem):
    def __init__(
        self,
        node_id,
        kind="note",
        title=None,
        body="",
        image_path=None
    ):
        super().__init__()

        self.node_id = node_id
        self.kind = kind
        self.image_path = image_path
        self.edges = []

        defaults = {
            "note": "New Note",
            "code": "Code Snippet",
            "image": "Image Reference"
        }

        self.title = title or defaults.get(kind, "Node")

        self.node_width = MIN_NODE_W
        self.node_height = MIN_NODE_H
        self.body_y = 55

        self.setFlags(
            QGraphicsItem.ItemIsMovable
            | QGraphicsItem.ItemIsSelectable
            | QGraphicsItem.ItemSendsGeometryChanges
        )

        # Avoid expensive device-coordinate caching during zoom.
        self.setCacheMode(QGraphicsItem.NoCache)

        self.title_item = QGraphicsTextItem(self.title, self)
        self.title_item.setDefaultTextColor(QColor("#f3f4f8"))

        title_font = QFont("Segoe UI", 10)
        title_font.setBold(True)
        self.title_item.setFont(title_font)
        self.title_item.setPos(13, 8)
        self.title_item.setTextInteractionFlags(
            Qt.TextEditorInteraction
        )

        self.body_item = QGraphicsTextItem(self)
        self.body_item.setDefaultTextColor(QColor("#d0d3dc"))

        body_font = QFont(
            "Consolas" if kind == "code" else "Segoe UI",
            9
        )
        self.body_item.setFont(body_font)

        if kind == "image":
            self.body_item.setPlainText(body)
            self.body_item.setTextInteractionFlags(
                Qt.NoTextInteraction
            )
        else:
            default_body = (
                "# Write your code here..."
                if kind == "code"
                else "Type your thoughts here..."
            )

            self.body_item.setPlainText(body or default_body)
            self.body_item.setTextInteractionFlags(
                Qt.TextEditorInteraction
            )

        self.title_item.document().contentsChanged.connect(
            self.update_geometry
        )

        self.update_geometry()

    def boundingRect(self):
        return QRectF(
            0,
            0,
            self.node_width,
            self.node_height
        )

    def update_geometry(self):
        self.prepareGeometryChange()

        # Measure the title before deciding the node width.
        self.title_item.setTextWidth(-1)

        ideal_width = self.title_item.document().idealWidth()

        self.node_width = max(
            MIN_NODE_W,
            min(MAX_NODE_W, ideal_width + 26)
        )

        # Long titles wrap inside the expanded node.
        self.title_item.setTextWidth(
            self.node_width - 26
        )

        title_height = self.title_item.boundingRect().height()

        self.body_y = max(
            55,
            15 + title_height + 12
        )

        self.body_item.setPos(13, self.body_y)
        self.body_item.setTextWidth(
            self.node_width - 26
        )

        self.node_height = max(
            MIN_NODE_H,
            self.body_y + 125
        )

        self.update()

        for edge in self.edges:
            edge.update_path()

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(
            painter.RenderHint.Antialiasing,
            True
        )

        if self.kind == "note":
            fill = QColor("#252a35")
            accent = QColor("#e6b85c")

        elif self.kind == "code":
            fill = QColor("#222b31")
            accent = QColor("#69c6a5")

        else:
            fill = QColor("#2a2633")
            accent = QColor("#ad91e8")

        painter.setPen(QPen(accent, 1.5))
        painter.setBrush(QBrush(fill))

        painter.drawRoundedRect(
            self.boundingRect(),
            11,
            11
        )

        painter.setPen(QPen(QColor("#414754"), 1))

        painter.drawLine(
            12,
            self.body_y - 9,
            self.node_width - 12,
            self.body_y - 9
        )

        if self.kind == "image" and self.image_path:
            pixmap = QPixmap(self.image_path)

            if not pixmap.isNull():
                target = QRectF(
                    13,
                    self.body_y,
                    self.node_width - 26,
                    self.node_height - self.body_y - 13
                )

                scaled = pixmap.scaled(
                    int(target.width()),
                    int(target.height()),
                    Qt.KeepAspectRatio,
                    Qt.FastTransformation
                )

                x = target.x() + (
                    target.width() - scaled.width()
                ) / 2

                y = target.y() + (
                    target.height() - scaled.height()
                ) / 2

                painter.drawPixmap(
                    QPointF(x, y),
                    scaled
                )

        if self.isSelected():
            painter.setBrush(Qt.NoBrush)
            painter.setPen(
                QPen(
                    QColor("#8d9aff"),
                    2,
                    Qt.DashLine
                )
            )

            painter.drawRoundedRect(
                self.boundingRect().adjusted(-3, -3, 3, 3),
                13,
                13
            )

    def itemChange(self, change, value):
        result = super().itemChange(change, value)

        if change == QGraphicsItem.ItemPositionHasChanged:
            for edge in self.edges:
                edge.update_path()

        return result

    def to_dict(self):
        return {
            "id": self.node_id,
            "kind": self.kind,
            "title": self.title_item.toPlainText(),
            "body": self.body_item.toPlainText(),
            "x": self.pos().x(),
            "y": self.pos().y(),
            "image_path": self.image_path
        }


class ConnectionItem(QGraphicsPathItem):
    def __init__(self, source, target):
        super().__init__()

        self.source = source
        self.target = target

        self.setZValue(-1)

        self.setPen(
            QPen(
                QColor("#75809a"),
                2.2,
                Qt.SolidLine,
                Qt.RoundCap
            )
        )

        source.edges.append(self)
        target.edges.append(self)

        self.update_path()

    def update_path(self):
        start = self.source.sceneBoundingRect().center()
        end = self.target.sceneBoundingRect().center()

        distance = max(
            55,
            abs(end.x() - start.x()) * 0.45
        )

        path = QPainterPath(start)

        path.cubicTo(
            QPointF(start.x() + distance, start.y()),
            QPointF(end.x() - distance, end.y()),
            end
        )

        self.setPath(path)

    def to_dict(self):
        return {
            "source": self.source.node_id,
            "target": self.target.node_id
        }
