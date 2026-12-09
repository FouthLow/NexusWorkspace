from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import (
    QColor,
    QBrush,
    QPen,
    QFont,
    QPainterPath,
    QPixmap,
    QTextOption,
)
from PySide6.QtWidgets import QGraphicsItem, QGraphicsTextItem, QGraphicsPathItem


MIN_NODE_W = 270
MAX_NODE_W = 560
MIN_NODE_H = 190
MAX_NODE_H = 720
BODY_MIN_H = 120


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

        # Cache untuk performa zoom & pan pada node gambar
        self._source_pixmap = None
        self._scaled_pixmap = None
        self._scaled_size = (0, 0)

        # Guard agar update_geometry tidak memicu loop sinyal tak terbatas
        self._updating_geometry = False

        defaults = {
            "note": "New Note",
            "code": "Code Snippet",
            "image": "Image Reference",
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

        # Hindari device-coordinate cache yang mahal saat zoom
        self.setCacheMode(QGraphicsItem.NoCache)

        wrap_option = QTextOption()
        wrap_option.setWrapMode(
            QTextOption.WrapAtWordBoundaryOrAnywhere
        )

        self.title_item = QGraphicsTextItem(self.title, self)
        self.title_item.setDefaultTextColor(QColor("#f3f4f8"))

        title_font = QFont("Segoe UI", 10)
        title_font.setBold(True)
        self.title_item.setFont(title_font)
        self.title_item.setPos(13, 8)
        self.title_item.setTextInteractionFlags(Qt.TextEditorInteraction)
        self.title_item.document().setDefaultTextOption(wrap_option)

        self.body_item = QGraphicsTextItem(self)
        self.body_item.setDefaultTextColor(QColor("#d0d3dc"))

        body_font = QFont(
            "Consolas" if kind == "code" else "Segoe UI",
            9,
        )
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

        self.title_item.document().contentsChanged.connect(
            self.update_geometry
        )
        self.body_item.document().contentsChanged.connect(
            self.update_geometry
        )

        self.update_geometry()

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
                Qt.FastTransformation,
            )
            self._scaled_size = (w, h)

        return self._scaled_pixmap

    def boundingRect(self):
        # Beri ruang untuk outline seleksi agar tidak terpotong
        # dan seluruh area yang digambar ikut diperhitungkan Qt.
        return QRectF(
            -4,
            -4,
            self.node_width + 8,
            self.node_height + 8,
        )

    def update_geometry(self):
        if self._updating_geometry:
            return

        self._updating_geometry = True
        try:
            self.prepareGeometryChange()

            # 1. Hitung lebar ideal dari judul dan isi body
            self.title_item.setTextWidth(-1)
            title_ideal_w = self.title_item.document().idealWidth()

            if self.kind != "image":
                self.body_item.setTextWidth(-1)
                body_ideal_w = self.body_item.document().idealWidth()
            else:
                body_ideal_w = 0

            desired_w = max(title_ideal_w, body_ideal_w) + 26
            self.node_width = max(MIN_NODE_W, min(MAX_NODE_W, desired_w))

            inner_w = self.node_width - 26

            # 2. Terapkan lebar ke judul & hitung posisi body
            self.title_item.setTextWidth(inner_w)
            title_height = self.title_item.boundingRect().height()

            self.body_y = max(55, 15 + title_height + 12)
            self.body_item.setPos(13, self.body_y)
            self.body_item.setTextWidth(inner_w)

            # 3. Hitung tinggi node berdasarkan konten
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

            # Reset cache scaled pixmap jika ukuran area gambar berubah
            self._scaled_pixmap = None
            self._scaled_size = (0, 0)

            self.update()

            for edge in self.edges:
                edge.update_path()
        finally:
            self._updating_geometry = False

    def paint(self, painter, option, widget=None):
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
        painter.drawRoundedRect(self.boundingRect(), 11, 11)

        painter.setPen(QPen(QColor("#414754"), 1))
        painter.drawLine(
            12,
            self.body_y - 9,
            self.node_width - 12,
            self.body_y - 9,
        )

        if self.kind == "image" and self._source_pixmap is not None:
            target = QRectF(
                13,
                self.body_y,
                self.node_width - 26,
                max(20, self.node_height - self.body_y - 13),
            )
            scaled = self._get_scaled_pixmap(target.width(), target.height())
            if scaled is not None and not scaled.isNull():
                x = target.x() + (target.width() - scaled.width()) / 2
                y = target.y() + (target.height() - scaled.height()) / 2
                painter.drawPixmap(QPointF(x, y), scaled)

        if self.isSelected():
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor("#8d9aff"), 2, Qt.DashLine))
            painter.drawRoundedRect(
                self.boundingRect().adjusted(-3, -3, 3, 3),
                13,
                13,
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
            "image_path": self.image_path,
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
                Qt.RoundCap,
            )
        )

        source.edges.append(self)
        target.edges.append(self)

        self.update_path()

    def update_path(self):
        start = self.source.sceneBoundingRect().center()
        end = self.target.sceneBoundingRect().center()

        distance = max(55, abs(end.x() - start.x()) * 0.45)

        path = QPainterPath(start)
        path.cubicTo(
            QPointF(start.x() + distance, start.y()),
            QPointF(end.x() - distance, end.y()),
            end,
        )

        self.setPath(path)

    def to_dict(self):
        return {
            "source": self.source.node_id,
            "target": self.target.node_id,
        }