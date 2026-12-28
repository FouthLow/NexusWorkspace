from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_BASE = Path(__file__).resolve()
_CANDIDATES = [
    _BASE.parents[2] / "assets" / "icons",  # NexusWorkspace/assets/icons
    _BASE.parents[1] / "assets" / "icons",  # NexusWorkspace/src/assets/icons
]
ICONS_DIR = next((p for p in _CANDIDATES if p.is_dir()), _CANDIDATES[0])


def get_icon(
    name: str,
    color: str = "#c8cbd8",
    active_color: str = "#ffffff",
    size: int = 18,
) -> QIcon:
    svg_path = ICONS_DIR / f"{name}.svg"
    if not svg_path.is_file():
        print(f"[icons] Missing SVG: {svg_path}")
        return QIcon()

    raw_svg = svg_path.read_text(encoding="utf-8")
    icon = QIcon()

    def _render(hex_color: str) -> QPixmap:
        tinted = raw_svg.replace("currentColor", hex_color)
        renderer = QSvgRenderer(QByteArray(tinted.encode("utf-8")))
        if not renderer.isValid():
            print(f"[icons] Invalid SVG: {svg_path}")
        dpr = 2
        pixmap = QPixmap(size * dpr, size * dpr)
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing, True)
        renderer.render(painter, QRectF(0, 0, size, size))
        painter.end()
        return pixmap

    normal_pm = _render(color)
    active_pm = _render(active_color)

    icon.addPixmap(normal_pm, QIcon.Normal, QIcon.Off)
    icon.addPixmap(active_pm, QIcon.Active, QIcon.Off)
    icon.addPixmap(active_pm, QIcon.Normal, QIcon.On)
    icon.addPixmap(active_pm, QIcon.Active, QIcon.On)
    return icon
