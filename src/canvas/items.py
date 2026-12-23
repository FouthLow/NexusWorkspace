from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPainterPath,
    QPen,
    QPixmap,
    QTextOption,
)
from PySide6.QtWidgets import QGraphicsItem, QGraphicsPathItem, QGraphicsTextItem

MIN_NODE_W = 270
MAX_NODE_W = 560
MIN_NODE_H = 180
MAX_NODE_H = 720
BODY_MIN_H = 110
HEADER_PAD_X = 14
CARD_RADIUS = 10


class NodeItem(QGraphicsItem):
    def __init__(
        self,
        node_id,
        kind="note",
        title=None,
        body="",
        image_path=None,
    ):
        super().__init__()

        self.node_id = node_id
        self.kind = kind
        self.image_path = None
        self.edges = []

        self._source_pixmap = None
        self._scaled_pixmap = None
        self._scaled_size = (0, 0)
        self._updating_geometry = False

        defaults = {
            "note": "New Note",
            "code": "Code Snippet",
            "image": "Image Reference",
        }
        self.title = title or defaults.get(kind, "Node")

        self.node_width = MIN_NODE_W
        self.node_height = MIN_NODE_H
        self.body_y = 50

        self.setFlags(
            QGraphicsItem.ItemIsMovable
            | QGraphicsItem.ItemIsSelectable
            | QGraphicsItem.ItemSendsGeometryChanges
        )
        self.setCacheMode(QGraphicsItem.NoCache)

        wrap_option = QTextOption()
        wrap_option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)

        # Title
        self.title_item = QGraphicsTextItem(self.title, self)
        self.title_item.setDefaultTextColor(QColor("#f2f2f7"))
        title_font = QFont("Segoe UI", 10)
        title_font.setBold(True)
        self.title_item.setFont(title_font)
        self.title_item.setPos(HEADER_PAD_X, 9)
        self.title_item.setTextInteractionFlags(Qt.TextEditorInteraction)
        self.title_item.document().setDefaultTextOption(wrap_option)

        # Body
        self.body_item = QGraphicsTextItem(self)
        self.body_item.setDefaultTextColor(
            QColor("#c8c8d4") if kind != "code" else QColor("#d8d8e2")
        )
        body_font = QFont("Consolas" if kind == "code" else "Segoe UI", 9)
        self.body_item.setFont(body_font)
        self.body_item.document().setDefaultTextOption(wrap_option)

        if kind == "image":
            self.body_item.setPlainText(body)
            self.body_item.setTextInteractionFlags(Qt.NoTextInteraction)
        else:
            default_body = (
                "# Write your code here..."
                if kind == "code"
                else "Type your thoughts here..."
            )
            self.body_item.setPlainText(body or default_body)
            self.body_item.setTextInteractionFlags(Qt.TextEditorInteraction)

        if image_path:
            self.set_image_path(image_path, update_geom=False)

        self.title_item.document().contentsChanged.connect(self.update_geometry)
        self.body_item.document().contentsChanged.connect(self.update_geometry)

        self.update_geometry()

    def card_rect(self):
        return QRectF(0, 0, self.node_width, self.node_height)

    def set_image_path(self, image_path, update_geom=True):
        self.image_path = image_path
        self._scaled_pixmap = None
        self._scaled_size = (0, 0)

        if image_path:
            pm = QPixmap(image_path)
            self._source_pixmap = pm if not pm.isNull() else None
        else:
            self._source_pixmap = None

        if update_geom:
            self.update_geometry()

    def _get_scaled_pixmap(self, target_w, target_h):
        if self._source_pixmap is None or self._source_pixmap.isNull():
            return None

        w = max(1, int(target_w))
        h = max(1, int(target_h))

        if self._scaled_pixmap is None or self._scaled_size != (w, h):
            self._scaled_pixmap = self._source_pixmap.scaled(
                w,
                h,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            self._scaled_size = (w, h)

        return self._scaled_pixmap

    def boundingRect(self):
        # Margin 8px agar outline seleksi tetap di dalam area gambar Qt
        return self.card_rect().adjusted(-8, -8, 8, 8)

    def update_geometry(self):
        if self._updating_geometry:
            return

        self._updating_geometry = True
        try:
            self.prepareGeometryChange()

            # Beri ruang untuk badge tipe di pojok kanan atas
            self.title_item.setTextWidth(-1)
            title_ideal_w = self.title_item.document().idealWidth() + 58

            if self.kind != "image":
                self.body_item.setTextWidth(-1)
                body_ideal_w = self.body_item.document().idealWidth()
            else:
                body_ideal_w = 0

            desired_w = max(title_ideal_w, body_ideal_w) + (HEADER_PAD_X * 2)
            self.node_width = max(MIN_NODE_W, min(MAX_NODE_W, desired_w))

            inner_w = self.node_width - (HEADER_PAD_X * 2)

            self.title_item.setTextWidth(max(80, inner_w - 50))
            title_height = self.title_item.boundingRect().height()

            self.body_y = max(46, 12 + title_height + 10)
            self.body_item.setPos(HEADER_PAD_X, self.body_y)
            self.body_item.setTextWidth(inner_w)

            if self.kind == "image":
                img_h = 210
                if self._source_pixmap and not self._source_pixmap.isNull():
                    aspect = (
                        self._source_pixmap.height()
                        / max(1, self._source_pixmap.width())
                    )
                    img_h = max(140, min(460, inner_w * aspect))
                desired_h = self.body_y + img_h + 14
            else:
                body_h = self.body_item.boundingRect().height()
                content_h = max(BODY_MIN_H, body_h + 16)
                desired_h = self.body_y + content_h + 12

            self.node_height = max(MIN_NODE_H, min(MAX_NODE_H, desired_h))

            self._scaled_pixmap = None
            self._scaled_size = (0, 0)

            self.update()
            for edge in self.edges:
                edge.update_path()
        finally:
            self._updating_geometry = False

    def paint(self, painter, option, widget=None):
        rect = self.card_rect()
        header_h = self.body_y - 6

        if self.kind == "note":
            fill = QColor("#16161a")
            header_fill = QColor("#1c1c22")
            badge_text = "NOTE"
            accent = QColor("#b8b8c4")
        elif self.kind == "code":
            fill = QColor("#14161a")
            header_fill = QColor("#1a1e24")
            badge_text = "CODE"
            accent = QColor("#8f9cb5")
        else:
            fill = QColor("#161519")
            header_fill = QColor("#1e1c22")
            badge_text = "IMG"
            accent = QColor("#a8a2b8")

        border_color = QColor("#d8d8e0") if self.isSelected() else QColor("#2a2a33")
        border_width = 1.6 if self.isSelected() else 1.0

        # Card body (clip rounded corners for header bar)
        clip_path = QPainterPath()
        clip_path.addRoundedRect(rect, CARD_RADIUS, CARD_RADIUS)

        painter.save()
        painter.setClipPath(clip_path)
        painter.fillRect(rect, fill)
        painter.fillRect(QRectF(0, 0, self.node_width, header_h), header_fill)

        # Hairline divider under header
        painter.setPen(QPen(QColor("#26262e"), 1))
        painter.drawLine(0, int(header_h), int(self.node_width), int(header_h))
        painter.restore()

        # Type badge (top-right)
        badge_font = QFont("Segoe UI", 7)
        badge_font.setBold(True)
        badge_font.setLetterSpacing(QFont.AbsoluteSpacing, 0.8)
        painter.setFont(badge_font)
        painter.setPen(QPen(accent))
        badge_rect = QRectF(self.node_width - 54, 11, 42, 16)
        painter.drawText(badge_rect, Qt.AlignRight | Qt.AlignVCenter, badge_text)

        # Image preview
        if self.kind == "image" and self._source_pixmap is not None:
            target = QRectF(
                HEADER_PAD_X,
                self.body_y,
                self.node_width - (HEADER_PAD_X * 2),
                max(20, self.node_height - self.body_y - 14),
            )
            scaled = self._get_scaled_pixmap(target.width(), target.height())
            if scaled is not None and not scaled.isNull():
                x = target.x() + (target.width() - scaled.width()) / 2
                y = target.y() + (target.height() - scaled.height()) / 2
                painter.drawPixmap(QPointF(x, y), scaled)

        # Outer border
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(border_color, border_width))
        painter.drawRoundedRect(rect, CARD_RADIUS, CARD_RADIUS)

        # Soft outer selection ring (aman di dalam boundingRect -8..+8)
        if self.isSelected():
            painter.setPen(QPen(QColor(220, 220, 230, 60), 3.0))
            painter.drawRoundedRect(rect.adjusted(-3, -3, 3, 3), CARD_RADIUS + 3, CARD_RADIUS + 3)

    def itemChange(self, change, value):
        result = super().itemChange(change, value)

        if change in (
            QGraphicsItem.ItemPositionHasChanged,
            QGraphicsItem.ItemSelectedHasChanged,
        ):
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
            "image_path": self.image_path,
        }


class ConnectionItem(QGraphicsPathItem):
    def __init__(self, source, target):
        super().__init__()

        self.source = source
        self.target = target
        self.setZValue(-1)

        source.edges.append(self)
        target.edges.append(self)

        self.update_path()

    def update_path(self):
        start = self.source.sceneBoundingRect().center()
        end = self.target.sceneBoundingRect().center()

        distance = max(60, abs(end.x() - start.x()) * 0.45)

        path = QPainterPath(start)
        path.cubicTo(
            QPointF(start.x() + distance, start.y()),
            QPointF(end.x() - distance, end.y()),
            end,
        )
        self.setPath(path)

        highlighted = self.source.isSelected() or self.target.isSelected()
        color = QColor("#b8b8c8") if highlighted else QColor("#454552")
        width = 2.2 if highlighted else 1.6

        self.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap))

    def to_dict(self):
        return {
            "source": self.source.node_id,
            "target": self.target.node_id,
        }
