import math
import sys
import uuid
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QRegularExpression, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPixmap,
    QRadialGradient,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextOption,
)
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QInputDialog,
    QLabel,
    QMenu,
)

MIN_NODE_W = 270
MAX_NODE_W = 560
MIN_NODE_H = 180
MAX_NODE_H = 720
BODY_MIN_H = 104
HEADER_PAD_X = 14
CARD_RADIUS = 12
TAG_ROW_H = 26
IMG_META_H = 26

PORT_HIT_RADIUS = 15.0
PORT_MARGIN = 30.0
SNAP_PORT_DIST = 56.0
SNAP_CARD_PAD = 22.0

FRAME_HEADER_H = 34
FRAME_PAD = 26
FRAME_RADIUS = 14

ACCENTS = {
    "note": QColor("#c5c5d4"),
    "code": QColor("#6ea8ff"),
    "image": QColor("#be96f0"),
    "frame": QColor("#7c8299"),
}

ACCENT_PRESETS = [
    ("Default", None),
    ("Slate", "#8c92a8"),
    ("Blue", "#6ea8ff"),
    ("Purple", "#be96f0"),
    ("Green", "#6ee7a8"),
    ("Amber", "#f5b942"),
    ("Rose", "#f47f94"),
]


def _lerp_color(c1, c2, t, alpha=255):
    t = max(0.0, min(1.0, t))
    return QColor(
        int(c1.red() + (c2.red() - c1.red()) * t),
        int(c1.green() + (c2.green() - c1.green()) * t),
        int(c1.blue() + (c2.blue() - c1.blue()) * t),
        int(alpha),
    )


def _port_dir(side):
    return -1.0 if side == "left" else 1.0


def _auto_ports(source, target):
    sc = source.mapToScene(source.card_rect().center())
    tc = target.mapToScene(target.card_rect().center())
    if tc.x() >= sc.x():
        return "right", "left"
    return "left", "right"


class _CodeHighlighter(QSyntaxHighlighter):
    """Syntax highlighting ringan untuk card tipe code."""

    def __init__(self, document):
        super().__init__(document)
        self._rules = []

        def _fmt(hex_col, bold=False, italic=False):
            f = QTextCharFormat()
            f.setForeground(QColor(hex_col))
            if bold:
                f.setFontWeight(QFont.Bold)
            if italic:
                f.setFontItalic(True)
            return f

        kw_fmt = _fmt("#c792ea", bold=True)
        keywords = [
            "def", "class", "return", "if", "elif", "else", "for", "while",
            "try", "except", "finally", "import", "from", "as", "with", "pass",
            "break", "continue", "and", "or", "not", "in", "is", "lambda",
            "yield", "async", "await", "True", "False", "None", "self",
            "func", "var", "let", "const", "fn", "pub", "mut", "struct",
            "enum", "match", "use", "impl", "true", "false", "null", "new",
        ]
        for kw in keywords:
            self._rules.append((QRegularExpression(rf"\b{kw}\b"), kw_fmt))

        fn_fmt = _fmt("#82aaff")
        self._rules.append(
            (QRegularExpression(r"\b[A-Za-z_][A-Za-z0-9_]*(?=\s*\()"), fn_fmt)
        )

        num_fmt = _fmt("#f78c6c")
        self._rules.append(
            (QRegularExpression(r"\b\d+(\.\d+)?\b"), num_fmt)
        )

        str_fmt = _fmt("#a8e09b")
        self._rules.append((QRegularExpression(r'"[^"\\]*(\\.[^"\\]*)*"'), str_fmt))
        self._rules.append((QRegularExpression(r"'[^'\\]*(\\.[^'\\]*)*'"), str_fmt))

        cmt_fmt = _fmt("#646a82", italic=True)
        self._rules.append((QRegularExpression(r"#[^\n]*"), cmt_fmt))
        self._rules.append((QRegularExpression(r"//[^\n]*"), cmt_fmt))

    def highlightBlock(self, text):
        for pattern, fmt in self._rules:
            it = pattern.globalMatch(text)
            while it.hasNext():
                m = it.next()
                self.setFormat(m.capturedStart(), m.capturedLength(), fmt)


class _AnimTicker:
    """Satu timer global ~60 FPS agar animasi halus dan otomatis berhenti saat kosong."""

    _timer = None
    _items = []

    @classmethod
    def add(cls, item):
        if item not in cls._items:
            cls._items.append(item)
        if cls._timer is None:
            cls._timer = QTimer()
            cls._timer.setInterval(16)
            cls._timer.timeout.connect(cls._tick)
        if not cls._timer.isActive():
            cls._timer.start()

    @classmethod
    def remove(cls, item):
        if item in cls._items:
            cls._items.remove(item)
        if not cls._items and cls._timer is not None:
            cls._timer.stop()

    @classmethod
    def _tick(cls):
        for item in list(cls._items):
            try:
                item._anim_tick(0.016)
            except RuntimeError:
                cls.remove(item)


class LiveDragWire(QGraphicsPathItem):
    """Benang sementara yang ikut tertarik saat drag dari port kartu."""

    def __init__(self, source_node, source_port, initial_scene_pos):
        super().__init__()
        self.source = source_node
        self.source_port = source_port
        self.snap_node = None
        self.snap_port = None

        self._start = source_node.port_scene_pos(source_port)
        self._tip_target = QPointF(initial_scene_pos)
        self._tip_pos = QPointF(initial_scene_pos)
        self._tip_vel = QPointF(0.0, 0.0)
        self._mid_offset = QPointF(0.0, 0.0)

        self._flow_offset = 0.0
        self._pulse_phase = 0.0
        self._snap_flash = 0.0
        self._canceling = False
        self._cancel_progress = 0.0
        self._current_path = QPainterPath()

        self.setZValue(10)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self._rebuild_path()

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemSceneHasChanged:
            if value is None:
                _AnimTicker.remove(self)
            else:
                _AnimTicker.add(self)
        return super().itemChange(change, value)

    def set_target(self, cursor_scene_pos, snap_node=None, snap_port=None):
        was_snapped = (self.snap_node, self.snap_port)
        self.snap_node = snap_node
        self.snap_port = snap_port

        if snap_node is not None and snap_port is not None:
            self._tip_target = snap_node.port_scene_pos(snap_port)
            if was_snapped != (snap_node, snap_port):
                self._snap_flash = 1.0
        else:
            self._tip_target = QPointF(cursor_scene_pos)

    def start_cancel_recoil(self):
        self._canceling = True
        self._cancel_progress = 0.0
        self.snap_node = None
        self.snap_port = None
        self._tip_target = QPointF(self._start)

    def _anim_tick(self, dt):
        self._start = self.source.port_scene_pos(self.source_port)
        self._flow_offset = (self._flow_offset + dt * 95.0) % 1000.0
        self._pulse_phase += dt * 7.5
        self._snap_flash = max(0.0, self._snap_flash - dt * 3.8)

        if self._canceling:
            self._cancel_progress += dt / 0.20
            self._tip_target = QPointF(self._start)
            if self._cancel_progress >= 1.0:
                _AnimTicker.remove(self)
                if self.scene() is not None:
                    self.scene().removeItem(self)
                return

        stiffness = 380.0 if self._canceling else (330.0 if self.snap_node else 260.0)
        damping = 26.0 if self._canceling else 20.0

        dx = self._tip_pos.x() - self._tip_target.x()
        dy = self._tip_pos.y() - self._tip_target.y()
        ax = -stiffness * dx - damping * self._tip_vel.x()
        ay = -stiffness * dy - damping * self._tip_vel.y()

        self._tip_vel = QPointF(
            self._tip_vel.x() + ax * dt,
            self._tip_vel.y() + ay * dt,
        )
        self._tip_pos = QPointF(
            self._tip_pos.x() + self._tip_vel.x() * dt,
            self._tip_pos.y() + self._tip_vel.y() * dt,
        )

        target_mid_x = max(-60.0, min(60.0, -self._tip_vel.x() * 0.025))
        target_mid_y = max(-60.0, min(60.0, -self._tip_vel.y() * 0.025))
        blend = min(1.0, dt * 10.0)
        self._mid_offset = QPointF(
            self._mid_offset.x() + (target_mid_x - self._mid_offset.x()) * blend,
            self._mid_offset.y() + (target_mid_y - self._mid_offset.y()) * blend,
        )

        self._rebuild_path()
        self.update()

    def _rebuild_path(self):
        self.prepareGeometryChange()
        s = self._start
        e = self._tip_pos
        dx = e.x() - s.x()
        dy = e.y() - s.y()
        dist = math.hypot(dx, dy)

        src_dir = _port_dir(self.source_port)
        handle = max(55.0, min(230.0, dist * 0.42))
        sag = min(34.0, dist * 0.065)

        if self.snap_node is not None and self.snap_port is not None:
            tgt_dir = _port_dir(self.snap_port)
            c2 = QPointF(
                e.x() + tgt_dir * handle + self._mid_offset.x() * 0.7,
                e.y() + sag + self._mid_offset.y() * 0.7,
            )
        else:
            if dist > 1.0:
                c2 = QPointF(
                    e.x() - (dx / dist) * (handle * 0.55) + self._mid_offset.x(),
                    e.y() - (dy / dist) * (handle * 0.55) + sag + self._mid_offset.y(),
                )
            else:
                c2 = QPointF(e)

        c1 = QPointF(
            s.x() + src_dir * handle + self._mid_offset.x(),
            s.y() + sag + self._mid_offset.y(),
        )

        path = QPainterPath(s)
        path.cubicTo(c1, c2, e)
        self._current_path = path

    def boundingRect(self):
        return self._current_path.boundingRect().adjusted(-40, -40, 40, 40)

    def paint(self, painter, option, widget=None):
        if self._current_path.isEmpty():
            return

        snapped = self.snap_node is not None
        opacity = max(0.0, 1.0 - self._cancel_progress) if self._canceling else 1.0
        c_start = self.source.accent_qcolor()
        c_end = (
            self.snap_node.accent_qcolor()
            if snapped
            else _lerp_color(c_start, QColor("#ffffff"), 0.45)
        )

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setOpacity(opacity)

        glow_grad = QLinearGradient(self._start, self._tip_pos)
        g_alpha = 115 if snapped else 72
        g_alpha = int(min(180, g_alpha + self._snap_flash * 65))
        gs = QColor(c_start)
        ge = QColor(c_end)
        gs.setAlpha(g_alpha)
        ge.setAlpha(g_alpha)
        glow_grad.setColorAt(0.0, gs)
        glow_grad.setColorAt(1.0, ge)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(
            QPen(QBrush(glow_grad), 11.0 if snapped else 8.0, Qt.SolidLine, Qt.RoundCap)
        )
        painter.drawPath(self._current_path)

        painter.setPen(QPen(QColor(10, 11, 16, 175), 4.6, Qt.SolidLine, Qt.RoundCap))
        painter.drawPath(self._current_path)

        core_grad = QLinearGradient(self._start, self._tip_pos)
        cs = _lerp_color(c_start, QColor("#ffffff"), 0.25 if snapped else 0.1, 240)
        ce = _lerp_color(c_end, QColor("#ffffff"), 0.35 if snapped else 0.2, 245)
        core_grad.setColorAt(0.0, cs)
        core_grad.setColorAt(1.0, ce)

        if snapped:
            core_pen = QPen(QBrush(core_grad), 2.8, Qt.SolidLine, Qt.RoundCap)
        else:
            core_pen = QPen(QBrush(core_grad), 2.4, Qt.DashLine, Qt.RoundCap)
            core_pen.setDashPattern([9.0, 6.0])
            core_pen.setDashOffset(-self._flow_offset * 0.22)
        painter.setPen(core_pen)
        painter.drawPath(self._current_path)

        tip_r = 12.0 if snapped else 9.0
        tip_r += math.sin(self._pulse_phase) * 1.5
        radial = QRadialGradient(self._tip_pos, tip_r)
        core_tip = QColor("#ffffff")
        core_tip.setAlpha(245)
        mid_tip = QColor(c_end)
        mid_tip.setAlpha(190 if snapped else 135)
        edge_tip = QColor(c_end)
        edge_tip.setAlpha(0)
        radial.setColorAt(0.0, core_tip)
        radial.setColorAt(0.35, mid_tip)
        radial.setColorAt(1.0, edge_tip)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(radial))
        painter.drawEllipse(self._tip_pos, tip_r, tip_r)

        painter.restore()


def _notify_scene_changed(item):
    """Beri tahu MainWindow untuk jadwalkan autosave bila ada."""
    scene = item.scene() if item is not None else None
    if scene is None:
        return
    for view in scene.views():
        win = view.window()
        if hasattr(win, "_schedule_save"):
            win._schedule_save()
            break


def _create_group_from_nodes(scene, nodes, title="Group"):
    if not nodes or scene is None:
        return None
    frame = FrameItem(title=title, members=nodes)
    scene.addItem(frame)
    frame.fit_to_members()
    scene.clearSelection()
    frame.setSelected(True)
    _notify_scene_changed(frame)
    return frame


def _align_nodes(nodes, mode):
    if len(nodes) < 2:
        return
    rects = [n.mapToScene(n.card_rect()).boundingRect() for n in nodes]
    if mode == "left":
        target = min(r.left() for r in rects)
        for n, r in zip(nodes, rects):
            n.setX(n.x() + (target - r.left()))
    elif mode == "right":
        target = max(r.right() for r in rects)
        for n, r in zip(nodes, rects):
            n.setX(n.x() + (target - r.right()))
    elif mode == "hcenter":
        target = sum(r.center().x() for r in rects) / len(rects)
        for n, r in zip(nodes, rects):
            n.setX(n.x() + (target - r.center().x()))
    elif mode == "top":
        target = min(r.top() for r in rects)
        for n, r in zip(nodes, rects):
            n.setY(n.y() + (target - r.top()))
    elif mode == "bottom":
        target = max(r.bottom() for r in rects)
        for n, r in zip(nodes, rects):
            n.setY(n.y() + (target - r.bottom()))
    elif mode == "vcenter":
        target = sum(r.center().y() for r in rects) / len(rects)
        for n, r in zip(nodes, rects):
            n.setY(n.y() + (target - r.center().y()))
    _notify_scene_changed(nodes[0])


def _distribute_nodes(nodes, axis="h"):
    if len(nodes) < 3:
        return
    if axis == "h":
        ordered = sorted(nodes, key=lambda n: n.x())
        first_x = ordered[0].x()
        last_x = ordered[-1].x()
        step = (last_x - first_x) / (len(ordered) - 1)
        for i, n in enumerate(ordered):
            n.setX(first_x + i * step)
    else:
        ordered = sorted(nodes, key=lambda n: n.y())
        first_y = ordered[0].y()
        last_y = ordered[-1].y()
        step = (last_y - first_y) / (len(ordered) - 1)
        for i, n in enumerate(ordered):
            n.setY(first_y + i * step)
    _notify_scene_changed(nodes[0])


def _arrange_grid(nodes, gap=36):
    if not nodes:
        return
    cols = max(2, math.ceil(math.sqrt(len(nodes))))
    ordered = sorted(nodes, key=lambda n: (n.y(), n.x()))
    start_x = min(n.x() for n in ordered)
    start_y = min(n.y() for n in ordered)

    col_x = start_x
    row_y = start_y
    row_max_h = 0

    for idx, node in enumerate(ordered):
        if idx > 0 and idx % cols == 0:
            col_x = start_x
            row_y += row_max_h + gap
            row_max_h = 0
        node.setPos(col_x, row_y)
        col_x += node.node_width + gap
        row_max_h = max(row_max_h, node.node_height)
    _notify_scene_changed(nodes[0])


def _connect_chain(scene, nodes):
    if len(nodes) < 2 or scene is None:
        return
    ordered = sorted(nodes, key=lambda n: (n.x(), n.y()))
    for a, b in zip(ordered, ordered[1:]):
        exists = any(
            (not e._cutting)
            and (
                (e.source is a and e.target is b)
                or (e.source is b and e.target is a)
            )
            for e in a.edges
        )
        if not exists:
            sp, tp = _auto_ports(a, b)
            edge = ConnectionItem(a, b, source_port=sp, target_port=tp)
            scene.addItem(edge)
            edge.trigger_connect_animation()
    _notify_scene_changed(ordered[0])


class FrameItem(QGraphicsItem):
    """Frame / Group container yang membungkus beberapa node dan bisa di-drag bersama."""

    def __init__(self, frame_id=None, title="Group", members=None, accent_color=None):
        super().__init__()
        self.frame_id = frame_id or uuid.uuid4().hex[:10]
        self.title = title
        self.accent_color = accent_color
        self.members = list(members or [])
        self.collapsed = False

        self.frame_width = 360.0
        self.frame_height = 240.0
        self._last_pos = QPointF()
        self._moving_members = False

        self.setFlags(
            QGraphicsItem.ItemIsMovable
            | QGraphicsItem.ItemIsSelectable
            | QGraphicsItem.ItemSendsGeometryChanges
        )
        self.setZValue(-5)
        self.setAcceptHoverEvents(True)

        if self.members:
            self.fit_to_members()

    def accent_qcolor(self):
        if self.accent_color:
            return QColor(self.accent_color)
        return QColor(ACCENTS["frame"])

    def boundingRect(self):
        return QRectF(0, 0, self.frame_width, self.frame_height).adjusted(-4, -4, 4, 4)

    def shape(self):
        path = QPainterPath()
        if self.collapsed:
            path.addRoundedRect(
                QRectF(0, 0, self.frame_width, FRAME_HEADER_H),
                FRAME_RADIUS,
                FRAME_RADIUS,
            )
        else:
            # Hanya header dan border tipis yang bisa di-grab agar isi di tengah mudah diseleksi
            path.addRoundedRect(
                QRectF(0, 0, self.frame_width, FRAME_HEADER_H + 4),
                FRAME_RADIUS,
                FRAME_RADIUS,
            )
            outer = QPainterPath()
            outer.addRoundedRect(
                QRectF(0, 0, self.frame_width, self.frame_height),
                FRAME_RADIUS,
                FRAME_RADIUS,
            )
            inner = QPainterPath()
            inner.addRoundedRect(
                QRectF(10, FRAME_HEADER_H + 4, max(10, self.frame_width - 20), max(10, self.frame_height - FRAME_HEADER_H - 14)),
                8,
                8,
            )
            path = path.united(outer.subtracted(inner))
        return path

    def fit_to_members(self):
        valid = [m for m in self.members if m.scene() is not None or self.scene() is None]
        self.members = valid
        if not valid:
            return
        self.prepareGeometryChange()
        min_x = min(m.pos().x() for m in valid) - FRAME_PAD
        min_y = min(m.pos().y() for m in valid) - FRAME_PAD - FRAME_HEADER_H
        max_x = max(m.pos().x() + m.node_width for m in valid) + FRAME_PAD
        max_y = max(m.pos().y() + m.node_height for m in valid) + FRAME_PAD

        self._moving_members = True
        self.setPos(min_x, min_y)
        self._last_pos = QPointF(min_x, min_y)
        self._moving_members = False

        self.frame_width = max(240.0, max_x - min_x)
        self.frame_height = FRAME_HEADER_H if self.collapsed else max(160.0, max_y - min_y)
        self.update()

    def toggle_collapse(self):
        self.collapsed = not self.collapsed
        for m in self.members:
            try:
                m.setVisible(not self.collapsed)
                for edge in m.edges:
                    if self.collapsed:
                        edge.setVisible(False)
                    else:
                        edge.setVisible(edge.source.isVisible() and edge.target.isVisible())
            except RuntimeError:
                pass
        self.prepareGeometryChange()
        if self.collapsed:
            self._expanded_h = self.frame_height
            self.frame_height = FRAME_HEADER_H
        else:
            self.frame_height = getattr(self, "_expanded_h", 260.0)
            self.fit_to_members()
        self.update()

    def ungroup(self):
        if self.collapsed:
            self.toggle_collapse()
        if self.scene() is not None:
            self.scene().removeItem(self)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange and not self._moving_members:
            self._last_pos = QPointF(self.pos())
        elif change == QGraphicsItem.ItemPositionHasChanged and not self._moving_members:
            delta = value - self._last_pos
            self._last_pos = QPointF(value)
            self._moving_members = True
            for m in list(self.members):
                try:
                    m.setPos(m.pos() + delta)
                except RuntimeError:
                    self.members.remove(m)
            self._moving_members = False
        return super().itemChange(change, value)

    def mouseDoubleClickEvent(self, event):
        if event.pos().y() <= FRAME_HEADER_H:
            name, ok = QInputDialog.getText(
                None, "Rename Group", "Group name:", text=self.title
            )
            if ok and name.strip():
                self.title = name.strip()
                self.update()
                _notify_scene_changed(self)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu()
        rename_act = menu.addAction("Rename Group")
        fit_act = menu.addAction("Fit to Contents")
        collapse_act = menu.addAction("Expand Group" if self.collapsed else "Collapse Group")

        color_menu = menu.addMenu("Group Color")
        color_actions = {}
        for label, hex_col in ACCENT_PRESETS:
            act = color_menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(self.accent_color == hex_col)
            color_actions[act] = hex_col

        menu.addSeparator()
        ungroup_act = menu.addAction("Ungroup")
        delete_all_act = menu.addAction("Delete Group & Contents")

        chosen = menu.exec(event.screenPos())
        if chosen is None:
            return
        if chosen == rename_act:
            name, ok = QInputDialog.getText(
                None, "Rename Group", "Group name:", text=self.title
            )
            if ok and name.strip():
                self.title = name.strip()
                self.update()
                _notify_scene_changed(self)
        elif chosen == fit_act:
            self.fit_to_members()
            _notify_scene_changed(self)
        elif chosen == collapse_act:
            self.toggle_collapse()
        elif chosen in color_actions:
            self.accent_color = color_actions[chosen]
            self.update()
            _notify_scene_changed(self)
        elif chosen == ungroup_act:
            self.ungroup()
        elif chosen == delete_all_act:
            scene = self.scene()
            if scene is not None:
                for m in list(self.members):
                    for edge in list(m.edges):
                        edge.cleanup()
                        if edge.scene() is not None:
                            scene.removeItem(edge)
                    if m.scene() is not None:
                        scene.removeItem(m)
                scene.removeItem(self)

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.Antialiasing, True)
        accent = self.accent_qcolor()
        rect = QRectF(0, 0, self.frame_width, self.frame_height)

        bg = QColor(accent)
        bg.setAlpha(18 if not self.isSelected() else 28)
        border = QColor(accent)
        border.setAlpha(140 if self.isSelected() else 85)

        painter.setBrush(QBrush(bg))
        painter.setPen(
            QPen(
                border,
                1.6 if self.isSelected() else 1.1,
                Qt.SolidLine if self.collapsed else Qt.DashLine,
            )
        )
        painter.drawRoundedRect(rect, FRAME_RADIUS, FRAME_RADIUS)

        # Header strip
        header_rect = QRectF(0, 0, self.frame_width, FRAME_HEADER_H)
        hdr_bg = QColor(accent)
        hdr_bg.setAlpha(34)
        clip = QPainterPath()
        clip.addRoundedRect(rect, FRAME_RADIUS, FRAME_RADIUS)
        painter.save()
        painter.setClipPath(clip)
        painter.fillRect(header_rect, hdr_bg)
        painter.restore()

        # Dot indicator + title + count badge
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(accent))
        painter.drawEllipse(QPointF(16, FRAME_HEADER_H / 2), 4.0, 4.0)

        title_font = QFont("Segoe UI", 9)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QPen(QColor("#e8eaf2")))
        painter.drawText(
            QRectF(28, 0, max(60, self.frame_width - 96), FRAME_HEADER_H),
            Qt.AlignLeft | Qt.AlignVCenter,
            self.title,
        )

        meta_font = QFont("Segoe UI", 8)
        painter.setFont(meta_font)
        painter.setPen(QPen(QColor("#9298ad")))
        status_txt = f"{len(self.members)}  {'▸' if self.collapsed else '▾'}"
        painter.drawText(
            QRectF(self.frame_width - 66, 0, 54, FRAME_HEADER_H),
            Qt.AlignRight | Qt.AlignVCenter,
            status_txt,
        )

    def to_dict(self):
        return {
            "id": self.frame_id,
            "title": self.title,
            "accent_color": self.accent_color,
            "collapsed": self.collapsed,
            "members": [m.node_id for m in self.members if hasattr(m, "node_id")],
        }


class NodeItem(QGraphicsItem):
    def __init__(
        self,
        node_id,
        kind="note",
        title=None,
        body="",
        image_path=None,
        tags=None,
        accent_color=None,
        locked=False,
    ):
        super().__init__()

        self.node_id = node_id
        self.kind = kind
        self.image_path = None
        self.edges = []
        self.tags = list(tags or [])
        self.accent_color = accent_color
        self.locked = locked

        self._source_pixmap = None
        self._updating_geometry = False
        self._highlighter = None

        # State interaksi port & animasi snap
        self._hovered_port = None
        self._snap_port = None
        self._snap_pulse = 0.0
        self._port_flash = {"left": 0.0, "right": 0.0}
        self._drag_wire = None

        defaults = {
            "note": "New Note",
            "code": "Code Snippet",
            "image": "Image Reference",
        }
        self.title = title or defaults.get(kind, "Node")

        self.node_width = MIN_NODE_W
        self.node_height = MIN_NODE_H
        self.body_y = 50

        flags = QGraphicsItem.ItemIsSelectable | QGraphicsItem.ItemSendsGeometryChanges
        if not self.locked:
            flags |= QGraphicsItem.ItemIsMovable
        self.setFlags(flags)
        self.setAcceptHoverEvents(True)
        self.setCacheMode(QGraphicsItem.NoCache)

        wrap_option = QTextOption()
        wrap_option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)

        # Title
        self.title_item = QGraphicsTextItem(self.title, self)
        self.title_item.setDefaultTextColor(QColor("#f2f2f7"))
        title_font = QFont("Segoe UI", 10)
        title_font.setBold(True)
        self.title_item.setFont(title_font)
        self.title_item.setPos(HEADER_PAD_X + 12, 9)
        self.title_item.setTextInteractionFlags(Qt.TextEditorInteraction)
        self.title_item.document().setDefaultTextOption(wrap_option)

        # Body
        self.body_item = QGraphicsTextItem(self)
        self._setup_body_style(kind, body, wrap_option)

        if image_path:
            self.set_image_path(image_path, update_geom=False)

        self.title_item.document().contentsChanged.connect(self.update_geometry)
        self.body_item.document().contentsChanged.connect(self.update_geometry)

        self.update_geometry()

    def _setup_body_style(self, kind, body, wrap_option=None):
        if wrap_option is None:
            wrap_option = QTextOption()
            wrap_option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)

        self.body_item.setDefaultTextColor(
            QColor("#c8c8d4") if kind != "code" else QColor("#dbe1f0")
        )
        body_font = QFont("Consolas" if kind == "code" else "Segoe UI", 9)
        self.body_item.setFont(body_font)
        self.body_item.document().setDefaultTextOption(wrap_option)

        if self._highlighter is not None:
            self._highlighter.setDocument(None)
            self._highlighter = None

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
            if kind == "code":
                self._highlighter = _CodeHighlighter(self.body_item.document())

    def accent_qcolor(self):
        if self.accent_color:
            return QColor(self.accent_color)
        return QColor(ACCENTS.get(self.kind, QColor("#c5c5d4")))

    def set_locked(self, locked):
        self.locked = bool(locked)
        self.setFlag(QGraphicsItem.ItemIsMovable, not self.locked)
        self.update()
        _notify_scene_changed(self)

    def set_accent_color(self, hex_color):
        self.accent_color = hex_color
        self.update()
        for edge in list(self.edges):
            edge.update()
        _notify_scene_changed(self)

    def set_tags(self, tags):
        self.tags = [t.strip().lstrip("#") for t in tags if t.strip()]
        self.update_geometry()
        _notify_scene_changed(self)

    def convert_kind(self, new_kind):
        if new_kind == self.kind or new_kind not in ("note", "code"):
            return
        self.kind = new_kind
        current_body = self.body_item.toPlainText()
        self._setup_body_style(new_kind, current_body)
        self.update_geometry()
        for edge in list(self.edges):
            edge.update()
        _notify_scene_changed(self)

    def card_rect(self):
        return QRectF(0, 0, self.node_width, self.node_height)

    def port_local_pos(self, side):
        y = self.node_height / 2.0
        return QPointF(0.0 if side == "left" else self.node_width, y)

    def port_scene_pos(self, side):
        return self.mapToScene(self.port_local_pos(side))

    def has_port_connection(self, side):
        for edge in self.edges:
            if edge._cutting:
                continue
            if (edge.source is self and edge.source_port == side) or (
                edge.target is self and edge.target_port == side
            ):
                return True
        return False

    def set_snap_highlight(self, port_side):
        if self._snap_port == port_side:
            return
        self._snap_port = port_side
        if port_side is not None:
            _AnimTicker.add(self)
        self.update()

    def trigger_port_flash(self, port_side):
        self._port_flash[port_side] = 1.0
        _AnimTicker.add(self)
        self.update()

    def _anim_tick(self, dt):
        active = False
        if self._snap_port is not None:
            self._snap_pulse += dt * 8.0
            active = True
        for side in ("left", "right"):
            if self._port_flash[side] > 0.0:
                self._port_flash[side] = max(0.0, self._port_flash[side] - dt * 2.8)
                active = True
        self.update()
        if not active:
            _AnimTicker.remove(self)

    def _port_at(self, local_pos):
        for side in ("left", "right"):
            p = self.port_local_pos(side)
            if math.hypot(local_pos.x() - p.x(), local_pos.y() - p.y()) <= PORT_HIT_RADIUS:
                return side
        return None

    def _find_snap_target(self, scene_pos):
        scene = self.scene()
        if scene is None:
            return None, None

        best_node = None
        best_port = None
        best_dist = SNAP_PORT_DIST

        for item in scene.items():
            if not isinstance(item, NodeItem) or item is self or not item.isVisible():
                continue
            for side in ("left", "right"):
                p = item.port_scene_pos(side)
                d = math.hypot(scene_pos.x() - p.x(), scene_pos.y() - p.y())
                if d < best_dist:
                    best_dist = d
                    best_node = item
                    best_port = side

        if best_node is not None:
            return best_node, best_port

        for item in scene.items():
            if not isinstance(item, NodeItem) or item is self or not item.isVisible():
                continue
            card_zone = item.mapToScene(
                item.card_rect().adjusted(
                    -SNAP_CARD_PAD, -SNAP_CARD_PAD, SNAP_CARD_PAD, SNAP_CARD_PAD
                )
            ).boundingRect()
            if card_zone.contains(scene_pos):
                lp = item.port_scene_pos("left")
                rp = item.port_scene_pos("right")
                dl = math.hypot(scene_pos.x() - lp.x(), scene_pos.y() - lp.y())
                dr = math.hypot(scene_pos.x() - rp.x(), scene_pos.y() - rp.y())
                return item, ("left" if dl <= dr else "right")

        return None, None

    def hoverMoveEvent(self, event):
        port = self._port_at(event.pos())
        if port != self._hovered_port:
            self._hovered_port = port
            if port is not None:
                self.setCursor(Qt.CrossCursor)
            else:
                self.unsetCursor()
            self.update()
        super().hoverMoveEvent(event)

    def hoverLeaveEvent(self, event):
        if self._hovered_port is not None:
            self._hovered_port = None
            self.unsetCursor()
            self.update()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            hit_port = self._port_at(event.pos())
            if hit_port is not None and self.scene() is not None:
                self._drag_wire = LiveDragWire(self, hit_port, event.scenePos())
                self.scene().addItem(self._drag_wire)
                self.setCursor(Qt.CrossCursor)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_wire is not None:
            prev_snap = self._drag_wire.snap_node
            snap_node, snap_port = self._find_snap_target(event.scenePos())

            if prev_snap is not None and prev_snap is not snap_node:
                prev_snap.set_snap_highlight(None)
            if snap_node is not None:
                snap_node.set_snap_highlight(snap_port)

            self._drag_wire.set_target(event.scenePos(), snap_node, snap_port)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_wire is not None and event.button() == Qt.LeftButton:
            wire = self._drag_wire
            self._drag_wire = None
            self.unsetCursor()

            src_port = wire.source_port
            snap_node = wire.snap_node
            snap_port = wire.snap_port
            release_tip = QPointF(wire._tip_pos)

            if snap_node is not None:
                snap_node.set_snap_highlight(None)

                exists = any(
                    (not e._cutting)
                    and (
                        (
                            e.source is self
                            and e.target is snap_node
                            and e.source_port == src_port
                            and e.target_port == snap_port
                        )
                        or (
                            e.source is snap_node
                            and e.target is self
                            and e.source_port == snap_port
                            and e.target_port == src_port
                        )
                    )
                    for e in self.edges
                )

                if self.scene() is not None:
                    self.scene().removeItem(wire)

                if not exists and self.scene() is not None:
                    edge = ConnectionItem(
                        self,
                        snap_node,
                        source_port=src_port,
                        target_port=snap_port,
                    )
                    self.scene().addItem(edge)
                    edge.trigger_connect_animation(release_tip)
                    self.trigger_port_flash(src_port)
                    snap_node.trigger_port_flash(snap_port)

                    for view in self.scene().views():
                        win = view.window()
                        if hasattr(win, "connections") and edge not in win.connections:
                            win.connections.append(edge)
                            break
                    _notify_scene_changed(self)
            else:
                # Dilepas di ruang kosong -> tampilkan menu tambah node baru
                self._spawn_connected_node_menu(
                    wire, event.scenePos(), event.screenPos()
                )

            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _spawn_connected_node_menu(self, wire, scene_pos, screen_pos):
        scene = self.scene()
        if scene is None:
            wire.start_cancel_recoil()
            return

        menu = QMenu()
        add_note_act = menu.addAction("Add Note Here")
        add_code_act = menu.addAction("Add Code Here")
        add_img_act = menu.addAction("Add Image Here...")
        menu.addSeparator()
        cancel_act = menu.addAction("Cancel")

        chosen = menu.exec(screen_pos)
        if chosen is None or chosen == cancel_act:
            wire.start_cancel_recoil()
            return

        kind = (
            "note"
            if chosen == add_note_act
            else ("code" if chosen == add_code_act else "image")
        )

        # Cari MainWindow (jika dijalankan dari aplikasi utama)
        owner = None
        for view in scene.views():
            win = view.window()
            if hasattr(win, "_new_node"):
                owner = win
                break

        src_port = wire.source_port
        target_port = "left" if src_port == "right" else "right"
        release_tip = QPointF(wire._tip_pos)

        # Posisikan port tujuan node baru tepat di titik lepas cursor
        spawn_x = (
            scene_pos.x()
            if target_port == "left"
            else scene_pos.x() - MIN_NODE_W
        )
        spawn_y = scene_pos.y() - 90.0

        new_node = None
        if kind == "image":
            from PySide6.QtWidgets import QFileDialog
            import shutil

            path, _ = QFileDialog.getOpenFileName(
                owner,
                "Import Image",
                "",
                "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)",
            )
            if not path:
                wire.start_cancel_recoil()
                return

            source = Path(path)
            image_path = str(source.resolve())
            if owner is not None and getattr(owner, "project_root", None) is not None:
                asset_dir = owner.project_root / ".nexus" / "assets"
                try:
                    asset_dir.mkdir(parents=True, exist_ok=True)
                    dest = asset_dir / f"{uuid.uuid4().hex[:8]}_{source.name}"
                    shutil.copy2(source, dest)
                    image_path = str(dest.resolve())
                except OSError:
                    pass

            if owner is not None:
                owner._record_undo_before_mutation()
                new_node = owner._new_node(
                    "image",
                    title=source.stem,
                    image_path=image_path,
                    pos=(spawn_x, spawn_y),
                )
            else:
                new_node = NodeItem(
                    uuid.uuid4().hex[:10],
                    kind="image",
                    title=source.stem,
                    image_path=image_path,
                )
                new_node.setPos(spawn_x, spawn_y)
                scene.addItem(new_node)
        else:
            if owner is not None:
                if getattr(owner, "document_path", None) is None:
                    wire.start_cancel_recoil()
                    return
                owner._record_undo_before_mutation()
                new_node = owner._new_node(kind, pos=(spawn_x, spawn_y))
            else:
                new_node = NodeItem(uuid.uuid4().hex[:10], kind=kind)
                new_node.setPos(spawn_x, spawn_y)
                scene.addItem(new_node)

        # Hapus wire sementara lalu pasang koneksi permanen dengan animasi snap
        scene.removeItem(wire)
        edge = ConnectionItem(
            self,
            new_node,
            source_port=src_port,
            target_port=target_port,
        )
        scene.addItem(edge)
        edge.trigger_connect_animation(release_tip)
        self.trigger_port_flash(src_port)
        new_node.trigger_port_flash(target_port)

        if owner is not None and hasattr(owner, "connections"):
            owner.connections.append(edge)
            if hasattr(owner, "_sync_snapshot_baseline"):
                owner._sync_snapshot_baseline()

        scene.clearSelection()
        new_node.setSelected(True)
        _notify_scene_changed(new_node)


    def contextMenuEvent(self, event):
        scene = self.scene()
        if scene is None:
            return

        if not self.isSelected():
            scene.clearSelection()
            self.setSelected(True)

        selected_nodes = [
            i for i in scene.selectedItems() if isinstance(i, NodeItem)
        ]

        menu = QMenu()

        if len(selected_nodes) > 1:
            # ---- MULTI-SELECT CONTEXT MENU ----
            group_act = menu.addAction(f"Group {len(selected_nodes)} Nodes into Frame")
            menu.addSeparator()

            align_menu = menu.addMenu("Align")
            align_actions = {
                align_menu.addAction("Align Left"): "left",
                align_menu.addAction("Align Center (H)"): "hcenter",
                align_menu.addAction("Align Right"): "right",
                align_menu.addAction("Align Top"): "top",
                align_menu.addAction("Align Middle (V)"): "vcenter",
                align_menu.addAction("Align Bottom"): "bottom",
            }

            dist_menu = menu.addMenu("Distribute / Arrange")
            dist_h_act = dist_menu.addAction("Distribute Horizontally")
            dist_v_act = dist_menu.addAction("Distribute Vertically")
            grid_act = dist_menu.addAction("Auto-Arrange Grid")

            chain_act = menu.addAction("Connect in Chain")

            color_menu = menu.addMenu("Set Accent Color")
            color_actions = {}
            for label, hex_col in ACCENT_PRESETS:
                color_actions[color_menu.addAction(label)] = hex_col

            menu.addSeparator()
            delete_act = menu.addAction(f"Delete {len(selected_nodes)} Nodes")

            chosen = menu.exec(event.screenPos())
            if chosen is None:
                return
            if chosen == group_act:
                title, ok = QInputDialog.getText(
                    None, "New Group", "Group name:", text="Group"
                )
                if ok:
                    _create_group_from_nodes(
                        scene, selected_nodes, title.strip() or "Group"
                    )
            elif chosen in align_actions:
                _align_nodes(selected_nodes, align_actions[chosen])
            elif chosen == dist_h_act:
                _distribute_nodes(selected_nodes, "h")
            elif chosen == dist_v_act:
                _distribute_nodes(selected_nodes, "v")
            elif chosen == grid_act:
                _arrange_grid(selected_nodes)
            elif chosen == chain_act:
                _connect_chain(scene, selected_nodes)
            elif chosen in color_actions:
                for n in selected_nodes:
                    n.set_accent_color(color_actions[chosen])
            elif chosen == delete_act:
                for n in selected_nodes:
                    for edge in list(n.edges):
                        edge.cleanup()
                        if edge.scene() is not None:
                            scene.removeItem(edge)
                    if n.scene() is not None:
                        scene.removeItem(n)
                _notify_scene_changed(self)
            return

        # ---- SINGLE NODE CONTEXT MENU ----
        dup_act = menu.addAction("Duplicate")
        tag_act = menu.addAction("Edit Tags...")
        lock_act = menu.addAction("Unlock Position" if self.locked else "Lock Position")

        color_menu = menu.addMenu("Accent Color")
        color_actions = {}
        for label, hex_col in ACCENT_PRESETS:
            act = color_menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(self.accent_color == hex_col)
            color_actions[act] = hex_col

        layer_menu = menu.addMenu("Layer Order")
        front_act = layer_menu.addAction("Bring to Front")
        back_act = layer_menu.addAction("Send to Back")

        menu.addSeparator()
        copy_act = None
        convert_act = None
        if self.kind == "note":
            copy_act = menu.addAction("Copy Text")
            convert_act = menu.addAction("Convert to Code Node")
        elif self.kind == "code":
            copy_act = menu.addAction("Copy Code")
            convert_act = menu.addAction("Convert to Note Node")
        elif self.kind == "image" and self._source_pixmap is not None:
            copy_act = menu.addAction("Copy Image")

        group_single_act = menu.addAction("Wrap in Group Frame")
        menu.addSeparator()
        delete_act = menu.addAction("Delete")

        chosen = menu.exec(event.screenPos())
        if chosen is None:
            return
        if chosen == dup_act:
            clone = NodeItem(
                uuid.uuid4().hex[:10],
                kind=self.kind,
                title=f"{self.title_item.toPlainText()} (copy)",
                body=self.body_item.toPlainText(),
                image_path=self.image_path,
                tags=list(self.tags),
                accent_color=self.accent_color,
                locked=False,
            )
            clone.setPos(self.x() + 34, self.y() + 34)
            scene.addItem(clone)
            scene.clearSelection()
            clone.setSelected(True)
            _notify_scene_changed(self)
        elif chosen == tag_act:
            current = ", ".join(self.tags)
            text, ok = QInputDialog.getText(
                None,
                "Edit Tags",
                "Comma-separated tags (e.g. ui, idea, wip):",
                text=current,
            )
            if ok:
                self.set_tags(text.split(","))
        elif chosen == lock_act:
            self.set_locked(not self.locked)
        elif chosen in color_actions:
            self.set_accent_color(color_actions[chosen])
        elif chosen == front_act:
            max_z = max(
                (i.zValue() for i in scene.items() if isinstance(i, NodeItem)),
                default=0,
            )
            self.setZValue(max_z + 1)
        elif chosen == back_act:
            self.setZValue(0)
        elif chosen == copy_act:
            cb = QApplication.clipboard()
            if self.kind == "image" and self._source_pixmap is not None:
                cb.setPixmap(self._source_pixmap)
            else:
                cb.setText(self.body_item.toPlainText())
        elif chosen == convert_act:
            self.convert_kind("code" if self.kind == "note" else "note")
        elif chosen == group_single_act:
            title, ok = QInputDialog.getText(
                None, "New Group", "Group name:", text="Group"
            )
            if ok:
                _create_group_from_nodes(scene, [self], title.strip() or "Group")
        elif chosen == delete_act:
            for edge in list(self.edges):
                edge.cleanup()
                if edge.scene() is not None:
                    scene.removeItem(edge)
            scene.removeItem(self)
            _notify_scene_changed(self)

    def set_image_path(self, image_path, update_geom=True):
        self.image_path = image_path
        if image_path:
            pm = QPixmap(image_path)
            self._source_pixmap = pm if not pm.isNull() else None
        else:
            self._source_pixmap = None

        if update_geom:
            self.update_geometry()

    def boundingRect(self):
        return self.card_rect().adjusted(-PORT_MARGIN, -14, PORT_MARGIN, 14)

    def shape(self):
        path = QPainterPath()
        path.addRoundedRect(self.card_rect(), CARD_RADIUS, CARD_RADIUS)
        for side in ("left", "right"):
            p = self.port_local_pos(side)
            path.addEllipse(p, PORT_HIT_RADIUS, PORT_HIT_RADIUS)
        return path

    def update_geometry(self):
        if self._updating_geometry:
            return

        self._updating_geometry = True
        try:
            self.prepareGeometryChange()

            self.title_item.setTextWidth(-1)
            title_ideal_w = self.title_item.document().idealWidth() + 78

            if self.kind != "image":
                self.body_item.setTextWidth(-1)
                body_ideal_w = self.body_item.document().idealWidth()
            else:
                body_ideal_w = 0

            desired_w = max(title_ideal_w, body_ideal_w) + (HEADER_PAD_X * 2)
            self.node_width = max(MIN_NODE_W, min(MAX_NODE_W, desired_w))

            inner_w = self.node_width - (HEADER_PAD_X * 2)

            self.title_item.setTextWidth(max(80, inner_w - 68))
            title_height = self.title_item.boundingRect().height()

            self.body_y = max(46, 12 + title_height + 10)
            self.body_item.setPos(HEADER_PAD_X, self.body_y)
            self.body_item.setTextWidth(inner_w)

            tag_space = TAG_ROW_H if self.tags else 0

            if self.kind == "image":
                img_h = 200
                if self._source_pixmap and not self._source_pixmap.isNull():
                    aspect = self._source_pixmap.height() / max(
                        1, self._source_pixmap.width()
                    )
                    img_h = max(130, min(440, inner_w * aspect))
                desired_h = self.body_y + img_h + IMG_META_H + tag_space + 12
            else:
                body_h = self.body_item.boundingRect().height()
                content_h = max(BODY_MIN_H, body_h + 16)
                desired_h = self.body_y + content_h + tag_space + 12

            self.node_height = max(MIN_NODE_H, min(MAX_NODE_H, desired_h))

            self.update()
            for edge in list(self.edges):
                edge.update_path()
        finally:
            self._updating_geometry = False

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = self.card_rect()
        header_h = self.body_y - 6

        if self.kind == "note":
            fill = QColor("#15161c")
            header_fill = QColor("#1b1c24")
            badge_text = "NOTE"
        elif self.kind == "code":
            fill = QColor("#111319")
            header_fill = QColor("#181c26")
            badge_text = "CODE"
        else:
            fill = QColor("#16141c")
            header_fill = QColor("#1f1b26")
            badge_text = "IMG"

        accent = self.accent_qcolor()

        is_snap_target = self._snap_port is not None
        if is_snap_target:
            border_color = _lerp_color(accent, QColor("#ffffff"), 0.35)
            border_width = 1.9
        elif self.isSelected():
            border_color = _lerp_color(QColor("#e2e2ec"), accent, 0.28)
            border_width = 1.6
        else:
            border_color = QColor("#292b36")
            border_width = 1.0

        # Card body & header
        clip_path = QPainterPath()
        clip_path.addRoundedRect(rect, CARD_RADIUS, CARD_RADIUS)

        painter.save()
        painter.setClipPath(clip_path)
        painter.fillRect(rect, fill)
        painter.fillRect(QRectF(0, 0, self.node_width, header_h), header_fill)

        # Hairline divider under header
        painter.setPen(QPen(QColor("#242632"), 1))
        painter.drawLine(0, int(header_h), int(self.node_width), int(header_h))
        painter.restore()

        # Accent status dot (header left)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(accent))
        painter.drawEllipse(QPointF(HEADER_PAD_X + 2, header_h / 2.0), 3.2, 3.2)

        # Type badge pill (header right)
        badge_font = QFont("Segoe UI", 7)
        badge_font.setBold(True)
        badge_font.setLetterSpacing(QFont.AbsoluteSpacing, 0.7)
        painter.setFont(badge_font)

        pill_text = f"LOCK · {badge_text}" if self.locked else badge_text
        pill_w = 68 if self.locked else 42
        pill_rect = QRectF(
            self.node_width - pill_w - 10,
            (header_h - 17) / 2.0,
            pill_w,
            17,
        )
        pill_bg = QColor(accent)
        pill_bg.setAlpha(28)
        painter.setBrush(QBrush(pill_bg))
        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 80), 0.8))
        painter.drawRoundedRect(pill_rect, 5, 5)
        painter.setPen(QPen(_lerp_color(accent, QColor("#ffffff"), 0.2)))
        painter.drawText(pill_rect, Qt.AlignCenter, pill_text)

        # Image preview + metadata bar
        if self.kind == "image":
            tag_space = TAG_ROW_H if self.tags else 0
            target_h = max(
                20, self.node_height - self.body_y - IMG_META_H - tag_space - 10
            )
            target = QRectF(
                HEADER_PAD_X,
                self.body_y,
                self.node_width - (HEADER_PAD_X * 2),
                target_h,
            )
            if self._source_pixmap is not None and not self._source_pixmap.isNull():
                pm = self._source_pixmap
                src_w, src_h = pm.width(), pm.height()
                scale = min(
                    target.width() / max(1, src_w),
                    target.height() / max(1, src_h),
                )
                draw_w = src_w * scale
                draw_h = src_h * scale
                draw_x = target.x() + (target.width() - draw_w) / 2
                draw_y = target.y() + (target.height() - draw_h) / 2
                draw_rect = QRectF(draw_x, draw_y, draw_w, draw_h)

                painter.save()
                painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
                img_clip = QPainterPath()
                img_clip.addRoundedRect(draw_rect, 7, 7)
                painter.setClipPath(img_clip)
                painter.drawPixmap(draw_rect, pm, QRectF(0, 0, src_w, src_h))
                painter.restore()

                # Metadata bar
                meta_font = QFont("Segoe UI", 8)
                painter.setFont(meta_font)
                painter.setPen(QPen(QColor("#7e839a")))
                fname = Path(self.image_path).name if self.image_path else "image"
                meta_y = target.bottom() + 4
                painter.drawText(
                    QRectF(HEADER_PAD_X, meta_y, target.width() - 80, 18),
                    Qt.AlignLeft | Qt.AlignVCenter,
                    fname,
                )
                painter.drawText(
                    QRectF(self.node_width - HEADER_PAD_X - 78, meta_y, 78, 18),
                    Qt.AlignRight | Qt.AlignVCenter,
                    f"{src_w}×{src_h}",
                )

        # Tag pills (bottom row)
        if self.tags:
            tag_font = QFont("Segoe UI", 7)
            tag_font.setBold(True)
            painter.setFont(tag_font)
            fm = painter.fontMetrics()
            tx = HEADER_PAD_X
            ty = self.node_height - TAG_ROW_H + 2
            for tag in self.tags:
                label = f"#{tag}"
                tw = fm.horizontalAdvance(label) + 14
                if tx + tw > self.node_width - HEADER_PAD_X:
                    break
                t_rect = QRectF(tx, ty, tw, 18)
                t_bg = QColor(accent)
                t_bg.setAlpha(24)
                painter.setBrush(QBrush(t_bg))
                painter.setPen(
                    QPen(QColor(accent.red(), accent.green(), accent.blue(), 70), 0.8)
                )
                painter.drawRoundedRect(t_rect, 9, 9)
                painter.setPen(QPen(_lerp_color(accent, QColor("#ffffff"), 0.3)))
                painter.drawText(t_rect, Qt.AlignCenter, label)
                tx += tw + 6

        # Outer border
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(border_color, border_width))
        painter.drawRoundedRect(rect, CARD_RADIUS, CARD_RADIUS)

        # Soft outer glow saat selected atau jadi target snap
        if is_snap_target:
            glow_col = QColor(accent)
            glow_col.setAlpha(95)
            painter.setPen(QPen(glow_col, 5.0))
            painter.drawRoundedRect(
                rect.adjusted(-3, -3, 3, 3),
                CARD_RADIUS + 3,
                CARD_RADIUS + 3,
            )
        elif self.isSelected():
            painter.setPen(QPen(QColor(220, 220, 235, 52), 3.0))
            painter.drawRoundedRect(
                rect.adjusted(-3, -3, 3, 3),
                CARD_RADIUS + 3,
                CARD_RADIUS + 3,
            )

        # Port socket handles
        for side in ("left", "right"):
            p = self.port_local_pos(side)
            hovered = self._hovered_port == side
            snapped = self._snap_port == side
            connected = self.has_port_connection(side)
            flash = self._port_flash[side]

            if flash > 0.0:
                prog = 1.0 - flash
                ring_r = 7.0 + prog * 19.0
                ring_col = _lerp_color(accent, QColor("#ffffff"), 0.4, int(flash * 210))
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(ring_col, 2.2 * flash + 0.6))
                painter.drawEllipse(p, ring_r, ring_r)

            if snapped:
                pulse_r = 12.0 + math.sin(self._snap_pulse) * 2.5
                halo = QColor(accent)
                halo.setAlpha(110)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(halo))
                painter.drawEllipse(p, pulse_r, pulse_r)
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(_lerp_color(accent, QColor("#ffffff"), 0.5, 220), 1.6))
                painter.drawEllipse(p, pulse_r + 3.0, pulse_r + 3.0)
            elif hovered:
                halo = QColor(accent)
                halo.setAlpha(75)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(halo))
                painter.drawEllipse(p, 11.5, 11.5)

            r = 6.2 if (hovered or snapped) else (5.2 if connected else 4.6)
            ring_color = _lerp_color(
                accent, QColor("#ffffff"), 0.35 if (hovered or snapped) else 0.0
            )
            painter.setPen(
                QPen(ring_color, 1.8 if (hovered or snapped or connected) else 1.4)
            )
            painter.setBrush(QBrush(QColor("#111218")))
            painter.drawEllipse(p, r, r)

            if connected or hovered or snapped:
                inner_r = r * 0.52
                inner_col = _lerp_color(
                    accent, QColor("#ffffff"), 0.4 if snapped else 0.15
                )
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(inner_col))
                painter.drawEllipse(p, inner_r, inner_r)

    def itemChange(self, change, value):
        result = super().itemChange(change, value)
        if change in (
            QGraphicsItem.ItemPositionHasChanged,
            QGraphicsItem.ItemSelectedHasChanged,
        ):
            for edge in list(self.edges):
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
            "tags": list(self.tags),
            "accent_color": self.accent_color,
            "locked": self.locked,
        }


class ConnectionItem(QGraphicsPathItem):
    """Kabel koneksi hidup dengan efek pegas, tarik-petik, inertia, dan animasi snap."""

    def __init__(self, source, target, source_port=None, target_port=None):
        super().__init__()

        self.source = source
        self.target = target
        self._auto_ports = source_port is None or target_port is None
        if self._auto_ports:
            self.source_port, self.target_port = _auto_ports(source, target)
        else:
            self.source_port = source_port
            self.target_port = target_port

        self._cutting = False
        self._cut_progress = 0.0
        self._cut_point = QPointF()

        self._hovered = False
        self._dragging = False
        self._grab_t = 0.5
        self._grab_scene_pos = QPointF()

        self._spring_pos = QPointF(0.0, 0.0)
        self._spring_vel = QPointF(0.0, 0.0)

        self._pulse_t = 0.0
        self._connect_ripple = 1.0
        self._surge_t = 1.0
        self._flash = 0.0

        self._start = source.port_scene_pos(self.source_port)
        self._end = target.port_scene_pos(self.target_port)
        self._prev_start = QPointF(self._start)
        self._prev_end = QPointF(self._end)

        self._base_path = QPainterPath()
        self._current_path = QPainterPath()

        self.setZValue(-1)
        self.setAcceptHoverEvents(True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)

        source.edges.append(self)
        target.edges.append(self)
        source.update()
        target.update()

        self._rebuild_paths()

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemSceneHasChanged:
            if value is None:
                _AnimTicker.remove(self)
            else:
                _AnimTicker.add(self)
        return super().itemChange(change, value)

    def _is_active(self):
        return (
            self._hovered
            or self._dragging
            or self.isSelected()
            or self.source.isSelected()
            or self.target.isSelected()
        )

    def _accent_for(self, node):
        return node.accent_qcolor()

    def trigger_connect_animation(self, release_tip=None):
        self._connect_ripple = 0.0
        self._surge_t = 0.0
        self._flash = 1.0

        dx = self._end.x() - self._start.x()
        dy = self._end.y() - self._start.y()
        dist = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / dist, dx / dist

        kick = 260.0
        self._spring_vel = QPointF(nx * kick, ny * kick)
        if release_tip is not None:
            diff_x = release_tip.x() - self._end.x()
            diff_y = release_tip.y() - self._end.y()
            self._spring_pos = QPointF(
                max(-80.0, min(80.0, diff_x * 0.7)),
                max(-80.0, min(80.0, diff_y * 0.7)),
            )
        self.update()

    def cut_and_remove(self, cut_scene_pos=None):
        if self._cutting:
            return
        self._cutting = True
        self._cut_progress = 0.0
        self._dragging = False
        self.setAcceptHoverEvents(False)
        self.setFlag(QGraphicsItem.ItemIsSelectable, False)
        self.unsetCursor()

        if cut_scene_pos is not None:
            self._cut_point = QPointF(cut_scene_pos)
        elif not self._current_path.isEmpty():
            self._cut_point = self._current_path.pointAtPercent(0.5)
        else:
            self._cut_point = QPointF(
                (self._start.x() + self._end.x()) / 2.0,
                (self._start.y() + self._end.y()) / 2.0,
            )

        self._detach_from_nodes()
        _AnimTicker.add(self)

    def _detach_from_nodes(self):
        if self in self.source.edges:
            self.source.edges.remove(self)
        if self in self.target.edges:
            self.target.edges.remove(self)
        self.source.update()
        self.target.update()

    def cleanup(self):
        _AnimTicker.remove(self)
        self._detach_from_nodes()

    def update_path(self):
        if self._cutting:
            return
        if self._auto_ports:
            self.source_port, self.target_port = _auto_ports(self.source, self.target)
        new_start = self.source.port_scene_pos(self.source_port)
        new_end = self.target.port_scene_pos(self.target_port)

        dsx = new_start.x() - self._prev_start.x()
        dsy = new_start.y() - self._prev_start.y()
        dex = new_end.x() - self._prev_end.x()
        dey = new_end.y() - self._prev_end.y()

        if abs(dsx) + abs(dsy) + abs(dex) + abs(dey) > 0.05:
            avg_dx = (dsx + dex) * 0.5
            avg_dy = (dsy + dey) * 0.5
            sx = max(-170.0, min(170.0, self._spring_pos.x() - avg_dx * 0.42))
            sy = max(-170.0, min(170.0, self._spring_pos.y() - avg_dy * 0.42))
            self._spring_pos = QPointF(sx, sy)
            self._spring_vel = QPointF(
                max(-900.0, min(900.0, self._spring_vel.x() - avg_dx * 4.5)),
                max(-900.0, min(900.0, self._spring_vel.y() - avg_dy * 4.5)),
            )

        self._start = new_start
        self._end = new_end
        self._prev_start = QPointF(new_start)
        self._prev_end = QPointF(new_end)
        self._rebuild_paths()
        self.update()

    def _rebuild_paths(self):
        self.prepareGeometryChange()
        s = self._start
        e = self._end
        dx = e.x() - s.x()
        dy = e.y() - s.y()
        dist = math.hypot(dx, dy)

        src_dir = _port_dir(self.source_port)
        tgt_dir = _port_dir(self.target_port)
        handle = max(65.0, min(260.0, abs(dx) * 0.46 + abs(dy) * 0.16))
        sag = min(42.0, dist * 0.075)

        bc1 = QPointF(s.x() + src_dir * handle, s.y() + sag)
        bc2 = QPointF(e.x() + tgt_dir * handle, e.y() + sag)
        base = QPainterPath(s)
        base.cubicTo(bc1, bc2, e)
        self._base_path = base

        t = max(0.15, min(0.85, self._grab_t))
        denom = max(0.42, 3.0 * (1.0 - t) * t)
        scale = min(1.85, 1.0 / denom)
        w1 = scale * (1.0 + (0.5 - t) * 0.65)
        w2 = scale * (1.0 - (0.5 - t) * 0.65)

        ox = self._spring_pos.x()
        oy = self._spring_pos.y()

        c1 = QPointF(bc1.x() + ox * w1, bc1.y() + oy * w1)
        c2 = QPointF(bc2.x() + ox * w2, bc2.y() + oy * w2)

        cur = QPainterPath(s)
        cur.cubicTo(c1, c2, e)
        self._current_path = cur

    def _anim_tick(self, dt):
        if self._cutting:
            self._cut_progress += dt / 0.24
            if self._cut_progress >= 1.0:
                _AnimTicker.remove(self)
                if self.scene() is not None:
                    self.scene().removeItem(self)
                return
            self.update()
            return

        tension = min(1.0, math.hypot(self._spring_pos.x(), self._spring_pos.y()) / 150.0)
        speed = 0.22 + (0.42 if self._is_active() else 0.0) + tension * 0.65
        self._pulse_t = (self._pulse_t + dt * speed) % 1.0

        if self._connect_ripple < 1.0:
            self._connect_ripple = min(1.0, self._connect_ripple + dt / 0.48)
        if self._surge_t < 1.0:
            self._surge_t = min(1.0, self._surge_t + dt / 0.34)
        if self._flash > 0.0:
            self._flash = max(0.0, self._flash - dt * 2.6)

        geom_dirty = False
        if not self._dragging:
            ox, oy = self._spring_pos.x(), self._spring_pos.y()
            vx, vy = self._spring_vel.x(), self._spring_vel.y()

            if abs(ox) > 0.06 or abs(oy) > 0.06 or abs(vx) > 0.2 or abs(vy) > 0.2:
                k = 190.0
                c = 9.5
                ax = -k * ox - c * vx
                ay = -k * oy - c * vy
                vx += ax * dt
                vy += ay * dt
                ox += vx * dt
                oy += vy * dt
                self._spring_vel = QPointF(vx, vy)
                self._spring_pos = QPointF(ox, oy)
                geom_dirty = True
            elif ox != 0.0 or oy != 0.0:
                self._spring_pos = QPointF(0.0, 0.0)
                self._spring_vel = QPointF(0.0, 0.0)
                geom_dirty = True

        if geom_dirty:
            self._rebuild_paths()
        self.update()

    def _closest_t(self, scene_pos, path):
        best_t = 0.5
        best_d = float("inf")
        steps = 20
        for i in range(1, steps):
            t = i / steps
            p = path.pointAtPercent(t)
            d = math.hypot(scene_pos.x() - p.x(), scene_pos.y() - p.y())
            if d < best_d:
                best_d = d
                best_t = t
        return max(0.15, min(0.85, best_t))

    def hoverEnterEvent(self, event):
        if self._cutting:
            return
        self._hovered = True
        self.setCursor(Qt.OpenHandCursor)

        if not self._dragging and not self._current_path.isEmpty():
            t = self._closest_t(event.scenePos(), self._current_path)
            p = self._current_path.pointAtPercent(t)
            dx = p.x() - event.scenePos().x()
            dy = p.y() - event.scenePos().y()
            d = max(1.0, math.hypot(dx, dy))
            self._spring_vel = QPointF(
                self._spring_vel.x() + (dx / d) * 65.0,
                self._spring_vel.y() + (dy / d) * 65.0,
            )
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self._hovered = False
        if not self._dragging:
            self.unsetCursor()
        self.update()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event):
        if self._cutting:
            return
        if event.button() == Qt.RightButton:
            self.cut_and_remove(event.scenePos())
            event.accept()
            return
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self.setZValue(5)
            self.setCursor(Qt.ClosedHandCursor)
            self._grab_t = self._closest_t(event.scenePos(), self._base_path)
            self._grab_scene_pos = QPointF(event.scenePos())
            self._spring_vel = QPointF(0.0, 0.0)
            self._apply_pull(event.scenePos())
            self.setSelected(True)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._apply_pull(event.scenePos())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging and event.button() == Qt.LeftButton:
            self._dragging = False
            self.setZValue(-1)
            if self._hovered:
                self.setCursor(Qt.OpenHandCursor)
            else:
                self.unsetCursor()
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _apply_pull(self, cursor_scene_pos):
        anchor = self._base_path.pointAtPercent(self._grab_t)
        raw_dx = cursor_scene_pos.x() - anchor.x()
        raw_dy = cursor_scene_pos.y() - anchor.y()
        dist = math.hypot(raw_dx, raw_dy)

        if dist > 1e-4:
            max_stretch = 240.0
            eff = max_stretch * math.tanh(dist / max_stretch)
            scale = eff / dist
            self._spring_pos = QPointF(raw_dx * scale, raw_dy * scale)
        else:
            self._spring_pos = QPointF(0.0, 0.0)

        self._grab_scene_pos = QPointF(cursor_scene_pos)
        self._rebuild_paths()
        self.update()

    def shape(self):
        if self._cutting or self._current_path.isEmpty():
            return QPainterPath()
        stroker = QPainterPathStroker()
        stroker.setWidth(20.0)
        stroker.setCapStyle(Qt.RoundCap)
        return stroker.createStroke(self._current_path)

    def boundingRect(self):
        rect = self._current_path.boundingRect().united(self._base_path.boundingRect())
        if self._cutting:
            rect = rect.united(
                QRectF(self._cut_point.x() - 40, self._cut_point.y() - 40, 80, 80)
            )
        return rect.adjusted(-44, -44, 44, 44)

    def _draw_comet(self, painter, path, head_t, color, intensity=1.0, tail_len=0.14, steps=7):
        if head_t <= 0.001:
            return
        for i in range(steps, 0, -1):
            t0 = max(0.0, head_t - (i / steps) * tail_len)
            t1 = max(0.0, head_t - ((i - 1) / steps) * tail_len)
            if t1 <= t0:
                continue
            fade = (1.0 - (i - 1) / steps) ** 1.7
            seg_col = _lerp_color(
                color, QColor("#ffffff"), fade * 0.45, int(fade * 175 * intensity)
            )
            pen = QPen(
                seg_col,
                (1.4 + fade * 2.2) * max(0.85, intensity * 0.85),
                Qt.SolidLine,
                Qt.RoundCap,
            )
            painter.setPen(pen)
            painter.drawLine(path.pointAtPercent(t0), path.pointAtPercent(t1))

        head_pos = path.pointAtPercent(max(0.0, min(1.0, head_t)))
        r = 7.5 + 3.5 * intensity
        radial = QRadialGradient(head_pos, r)
        core = QColor("#ffffff")
        core.setAlpha(int(min(255, 225 * intensity)))
        mid = QColor(color)
        mid.setAlpha(int(min(255, 185 * intensity)))
        edge = QColor(color)
        edge.setAlpha(0)
        radial.setColorAt(0.0, core)
        radial.setColorAt(0.35, mid)
        radial.setColorAt(1.0, edge)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(radial))
        painter.drawEllipse(head_pos, r, r)

    def paint(self, painter, option, widget=None):
        path = self._current_path
        if path.isEmpty():
            return

        c_start = self._accent_for(self.source)
        c_end = self._accent_for(self.target)

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)

        if self._cutting:
            fade = max(0.0, 1.0 - self._cut_progress)
            painter.setOpacity(fade)

            grad = QLinearGradient(self._start, self._end)
            grad.setColorAt(0.0, _lerp_color(c_start, QColor("#ffffff"), 0.5, 220))
            grad.setColorAt(1.0, _lerp_color(c_end, QColor("#ffffff"), 0.5, 220))
            painter.setBrush(Qt.NoBrush)
            painter.setPen(
                QPen(QBrush(grad), 2.4 * fade + 0.5, Qt.DashLine, Qt.RoundCap)
            )
            painter.drawPath(path)

            spark_r = 6.0 + self._cut_progress * 30.0
            painter.setPen(QPen(QColor(255, 235, 200, int(fade * 240)), 2.2 * fade))
            painter.drawEllipse(self._cut_point, spark_r, spark_r)
            painter.restore()
            return

        active = self._is_active()
        tension = min(1.0, math.hypot(self._spring_pos.x(), self._spring_pos.y()) / 150.0)
        hot = max(tension, self._flash)

        glow_grad = QLinearGradient(self._start, self._end)
        g_alpha = int(min(185, (32 if not active else 82) + hot * 85))
        gs = _lerp_color(c_start, QColor("#ffffff"), hot * 0.25, g_alpha)
        ge = _lerp_color(c_end, QColor("#ffffff"), hot * 0.25, g_alpha)
        glow_grad.setColorAt(0.0, gs)
        glow_grad.setColorAt(1.0, ge)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(
            QPen(
                QBrush(glow_grad),
                (5.5 if not active else 9.0) + hot * 5.0,
                Qt.SolidLine,
                Qt.RoundCap,
            )
        )
        painter.drawPath(path)

        painter.setPen(
            QPen(
                QColor(10, 10, 15, 195),
                (3.8 if not active else 4.8) + hot * 1.2,
                Qt.SolidLine,
                Qt.RoundCap,
            )
        )
        painter.drawPath(path)

        line_grad = QLinearGradient(self._start, self._end)
        l_alpha = int(min(255, (148 if not active else 232) + hot * 25))
        ls = _lerp_color(c_start, QColor("#ffffff"), hot * 0.48, l_alpha)
        le = _lerp_color(c_end, QColor("#ffffff"), hot * 0.48, l_alpha)
        line_grad.setColorAt(0.0, ls)
        line_grad.setColorAt(1.0, le)

        painter.setPen(
            QPen(
                QBrush(line_grad),
                (1.8 if not active else 2.5) + hot * 0.9,
                Qt.SolidLine,
                Qt.RoundCap,
            )
        )
        painter.drawPath(path)

        for offset in (0.0, 0.5):
            t = (self._pulse_t + offset) % 1.0
            col = _lerp_color(c_start, c_end, t)
            strength = 0.58 + (0.42 if active else 0.0) + tension * 0.4
            self._draw_comet(painter, path, t, col, intensity=strength, tail_len=0.14, steps=6)

        if self._surge_t < 1.0:
            col = _lerp_color(c_start, c_end, self._surge_t)
            self._draw_comet(
                painter, path, self._surge_t, col, intensity=1.7, tail_len=0.28, steps=10
            )

        if self._dragging:
            grab_pt = path.pointAtPercent(self._grab_t)
            ring_col = _lerp_color(c_start, c_end, self._grab_t)
            painter.setPen(QPen(_lerp_color(ring_col, QColor("#ffffff"), 0.5, 240), 2.0))
            painter.setBrush(QBrush(QColor(15, 16, 22, 220)))
            painter.drawEllipse(grab_pt, 6.5, 6.5)

        if self._connect_ripple < 1.0:
            fade = 1.0 - self._connect_ripple
            r = 8.0 + self._connect_ripple * 34.0
            ripple_col = _lerp_color(c_end, QColor("#ffffff"), 0.4, int(fade * 215))
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(ripple_col, 2.6 * fade + 0.4))
            painter.drawEllipse(self._end, r, r)

        painter.restore()

    def to_dict(self):
        return {
            "source": self.source.node_id,
            "target": self.target.node_id,
            "source_port": self.source_port,
            "target_port": self.target_port,
        }


class NodeView(QGraphicsView):
    """Canvas dark dot-grid ala Blender untuk testing standalone items.py."""

    def __init__(self, scene):
        super().__init__(scene)
        self.setRenderHint(QPainter.Antialiasing, True)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setViewportUpdateMode(QGraphicsView.SmartViewportUpdate)
        self.setBackgroundBrush(QColor("#0d0e12"))

        self._panning = False
        self._pan_start = QPointF()

        self._hint = QLabel(
            "Klik kanan kartu untuk menu (Group / Align / Tag / Color)  •  "
            "Tarik titik samping untuk konek  •  Klik kanan benang untuk putus",
            self,
        )
        self._hint.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._hint.setStyleSheet(
            "background: rgba(18, 19, 26, 200); color: #9ea2b5; "
            "border: 1px solid #2a2c38; border-radius: 7px; padding: 6px 12px; "
            "font-family: 'Segoe UI'; font-size: 11px;"
        )
        self._hint.adjustSize()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._hint.adjustSize()
        self._hint.move(
            max(12, (self.width() - self._hint.width()) // 2),
            max(12, self.height() - self._hint.height() - 16),
        )

    def drawBackground(self, painter, rect):
        painter.fillRect(rect, QColor("#0d0e12"))

        scale = max(0.01, self.transform().m11())
        step = 28
        while step * scale < 16:
            step *= 2

        left = int(math.floor(rect.left() / step)) * step
        top = int(math.floor(rect.top() / step)) * step
        right = int(math.ceil(rect.right()))
        bottom = int(math.ceil(rect.bottom()))

        minor_pen = QPen(QColor("#232530"), 1.6 / scale if scale < 1.0 else 1.8)
        major_pen = QPen(QColor("#343747"), 2.4 / scale if scale < 1.0 else 2.6)
        major_step = step * 4

        painter.save()
        for x in range(left, right + step, step):
            is_major_x = (x % major_step) == 0
            for y in range(top, bottom + step, step):
                is_major = is_major_x and ((y % major_step) == 0)
                painter.setPen(major_pen if is_major else minor_pen)
                painter.drawPoint(x, y)
        painter.restore()

    def wheelEvent(self, event):
        zoom_in = 1.12
        zoom_out = 1.0 / zoom_in
        factor = zoom_in if event.angleDelta().y() > 0 else zoom_out
        new_scale = self.transform().m11() * factor
        if 0.35 <= new_scale <= 2.5:
            self.scale(factor, factor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self._panning = True
            self._pan_start = event.position()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._panning:
            delta = event.position() - self._pan_start
            self._pan_start = event.position()
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - int(delta.x())
            )
            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - int(delta.y())
            )
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._panning and event.button() == Qt.MiddleButton:
            self._panning = False
            self.unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        focused = self.scene().focusItem() if self.scene() else None
        if isinstance(focused, QGraphicsTextItem):
            super().keyPressEvent(event)
            return
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.scene():
            for item in list(self.scene().selectedItems()):
                if isinstance(item, ConnectionItem):
                    item.cut_and_remove()
            event.accept()
            return
        super().keyPressEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)

    scene = QGraphicsScene()
    scene.setSceneRect(-1200, -800, 2400, 1600)

    n1 = NodeItem(
        "n1",
        kind="note",
        title="Ide Awal",
        body="Blok beberapa kartu lalu klik kanan untuk Group, Align, atau Arrange Grid.",
        tags=["architecture", "wip"],
    )
    n2 = NodeItem(
        "n2",
        kind="code",
        title="engine.py",
        body="def connect(a, b):\n    # spring snap\n    return snap_with_spring(a, b)",
        tags=["python"],
    )
    n3 = NodeItem("n3", kind="image", title="Referensi")

    n1.setPos(-280, -30)
    n2.setPos(130, -140)
    n3.setPos(130, 120)

    for node in (n1, n2, n3):
        scene.addItem(node)

    e1 = ConnectionItem(n1, n2, source_port="right", target_port="left")
    e2 = ConnectionItem(n1, n3, source_port="right", target_port="left")
    scene.addItem(e1)
    scene.addItem(e2)

    view = NodeView(scene)
    view.setWindowTitle("Nexus Node Canvas")
    view.resize(1100, 700)
    view.centerOn(50, 20)
    view.show()

    sys.exit(app.exec())
