"""SVG icon loader and tinting utility for Nexus Workspace.

Resolves monochrome SVG assets from the project's ``assets/icons`` directory,
replaces ``currentColor`` with normal and active hex colors, and caches the
rendered high-DPI ``QIcon`` instances.
"""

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

_SVG_CACHE: dict[str, str] = {}
_ICON_CACHE: dict[tuple[str, str, str, int], QIcon] = {}


def _load_svg_source(name: str) -> str | None:
    """Read and cache raw SVG markup for ``name`` from ``ICONS_DIR``."""
    if name in _SVG_CACHE:
        return _SVG_CACHE[name]

    svg_path = ICONS_DIR / f"{name}.svg"
    if not svg_path.is_file():
        print(f"[icons] Missing SVG: {svg_path}")
        return None

    try:
        raw_svg = svg_path.read_text(encoding="utf-8")
    except OSError as error:
        print(f"[icons] Failed reading SVG {svg_path}: {error}")
        return None

    _SVG_CACHE[name] = raw_svg
    return raw_svg


def _render_pixmap(raw_svg: str, name: str, hex_color: str, size: int) -> QPixmap:
    """Render tinted SVG markup into a 2x device-pixel-ratio QPixmap."""
    tinted = raw_svg.replace("currentColor", hex_color)
    renderer = QSvgRenderer(QByteArray(tinted.encode("utf-8")))
    if not renderer.isValid():
        print(f"[icons] Invalid SVG: {ICONS_DIR / f'{name}.svg'}")
        return QPixmap()

    dpr = 2
    pixmap = QPixmap(size * dpr, size * dpr)
    pixmap.setDevicePixelRatio(dpr)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def get_icon(
    name: str,
    color: str = "#c8cbd8",
    active_color: str = "#ffffff",
    size: int = 18,
) -> QIcon:
    """Return a tinted, cached ``QIcon`` rendered from ``assets/icons/<name>.svg``.

    Args:
        name: SVG filename without the ``.svg`` extension.
        color: Hex color used for the normal/unchecked icon state.
        active_color: Hex color used for active/hover and checked states.
        size: Logical icon width and height in pixels (rendered at 2x DPR).

    Returns:
        A populated ``QIcon``, or an empty ``QIcon`` if the file is missing
        or cannot be read.
    """
    cache_key = (name, color, active_color, size)
    if cache_key in _ICON_CACHE:
        return _ICON_CACHE[cache_key]

    raw_svg = _load_svg_source(name)
    if raw_svg is None:
        return QIcon()

    normal_pm = _render_pixmap(raw_svg, name, color, size)
    active_pm = _render_pixmap(raw_svg, name, active_color, size)

    icon = QIcon()
    if not normal_pm.isNull():
        icon.addPixmap(normal_pm, QIcon.Normal, QIcon.Off)
    if not active_pm.isNull():
        icon.addPixmap(active_pm, QIcon.Active, QIcon.Off)
        icon.addPixmap(active_pm, QIcon.Normal, QIcon.On)
        icon.addPixmap(active_pm, QIcon.Active, QIcon.On)

    _ICON_CACHE[cache_key] = icon
    return icon
