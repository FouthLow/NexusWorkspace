"""Theme presets, custom font loader, and QSS stylesheet generator for Nexus Workspace."""

from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase

THEME_PRESETS = {
    "Obsidian": {
        "bg": "#0b0b0e",
        "surface": "#121318",
        "surface_alt": "#181a22",
        "border": "#262834",
        "text": "#eceef5",
        "text_muted": "#8c91a6",
        "canvas_bg": "#0b0b0e",
        "grid_minor": "#20222d",
        "grid_major": "#313445",
    },
    "Charcoal": {
        "bg": "#141518",
        "surface": "#1c1e24",
        "surface_alt": "#242730",
        "border": "#313542",
        "text": "#f0f2f7",
        "text_muted": "#9aa0b4",
        "canvas_bg": "#141518",
        "grid_minor": "#282b34",
        "grid_major": "#3a3f4d",
    },
    "Slate": {
        "bg": "#0f1219",
        "surface": "#161b26",
        "surface_alt": "#1f2636",
        "border": "#2c364c",
        "text": "#eaf0fc",
        "text_muted": "#8b98b5",
        "canvas_bg": "#0f1219",
        "grid_minor": "#202838",
        "grid_major": "#313e56",
    },
    "Paper": {
        "bg": "#f3f4f6",
        "surface": "#ffffff",
        "surface_alt": "#e9ecf1",
        "border": "#d0d5df",
        "text": "#181a20",
        "text_muted": "#5d6475",
        "canvas_bg": "#f3f4f6",
        "grid_minor": "#d4d9e2",
        "grid_major": "#b5bcc9",
    },
}

ACCENT_OPTIONS = {
    "Monochrome": "#c8cbd8",
    "Blue": "#6ea8ff",
    "Purple": "#be96f0",
    "Green": "#6ee7a8",
    "Amber": "#f5b942",
    "Rose": "#f47f94",
}

DEFAULT_SETTINGS = {
    "theme": "Obsidian",
    "accent": "#6ea8ff",
    "ui_font_family": "Segoe UI",
    "ui_font_path": "",
    "ui_font_size": 12,
    "code_font_family": "Consolas",
    "code_font_path": "",
    "code_font_size": 10,
    "grid_style": "dots",       # "dots" | "lines" | "none"
    "grid_size": 28,
    "snap_to_grid": False,
    "autosave_enabled": True,
    "autosave_interval": 1500,  # milliseconds
    "restore_last_project": True,
}

_LOADED_FONTS: dict[str, str] = {}


def load_custom_font(font_path: str, fallback: str) -> str:
    """Load a .ttf/.otf font file once and return its registered family name.

    Falls back to ``fallback`` if the path is empty, missing, or fails to load.
    """
    if not font_path:
        return fallback

    path = Path(font_path)
    if not path.is_file():
        return fallback

    key = str(path.resolve())
    if key in _LOADED_FONTS:
        return _LOADED_FONTS[key]

    font_id = QFontDatabase.addApplicationFont(key)
    if font_id == -1:
        return fallback

    families = QFontDatabase.applicationFontFamilies(font_id)
    if not families:
        return fallback

    _LOADED_FONTS[key] = families[0]
    return families[0]


def get_theme_palette(theme_name: str) -> dict[str, str]:
    """Return the color palette dictionary for the given theme preset name."""
    return THEME_PRESETS.get(theme_name, THEME_PRESETS["Obsidian"])


def _safe_accent_color(accent_hex: str) -> QColor:
    """Parse ``accent_hex`` into a valid QColor, defaulting to theme blue."""
    color = QColor(accent_hex)
    if not color.isValid():
        return QColor(DEFAULT_SETTINGS["accent"])
    return color


def build_stylesheet(
    theme_name: str, accent_hex: str, ui_font: str, ui_size: int
) -> str:
    """Build the complete application QSS stylesheet for a theme and accent."""
    t = get_theme_palette(theme_name)
    accent = _safe_accent_color(accent_hex)
    accent_name = accent.name()
    accent_hover = accent.lighter(115).name()
    accent_soft = f"rgba({accent.red()}, {accent.green()}, {accent.blue()}, 0.16)"
    ui_size = max(9, int(ui_size))
    muted_size = max(9, ui_size - 1)
    title_size = ui_size + 4

    return f"""
    /* ---- Base ---- */
    QWidget {{
        background-color: {t["bg"]};
        color: {t["text"]};
        font-family: "{ui_font}";
        font-size: {ui_size}px;
    }}
    QMainWindow, QDialog {{
        background-color: {t["bg"]};
    }}
    QFrame#panel, QWidget#panel {{
        background-color: {t["surface"]};
        border: 1px solid {t["border"]};
        border-radius: 10px;
    }}

    /* ---- Topbar ---- */
    QWidget#topbar {{
        background-color: {t["surface"]};
        border-bottom: 1px solid {t["border"]};
    }}
    QLabel#brandLabel {{
        background: transparent;
        font-weight: 700;
        color: {t["text"]};
    }}
    QLabel#breadcrumbLabel {{
        background: transparent;
        color: {t["text_muted"]};
        font-size: {muted_size}px;
    }}
    QFrame#topbarSeparator {{
        background-color: {t["border"]};
        border: none;
    }}
    QFrame#statusDot {{
        min-width: 7px;
        max-width: 7px;
        min-height: 7px;
        max-height: 7px;
        border-radius: 3px;
        background-color: #6ee7a8;
    }}
    QFrame#statusDot[state="unsaved"] {{
        background-color: #f5b942;
    }}
    QFrame#statusDot[state="error"] {{
        background-color: #f47f94;
    }}
    QLabel#statusText {{
        background: transparent;
        color: {t["text_muted"]};
        font-size: {muted_size}px;
    }}
    QPushButton#topbarIconBtn {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 0px;
    }}
    QPushButton#topbarIconBtn:hover {{
        background-color: {t["surface_alt"]};
        border-color: {t["border"]};
    }}
    QPushButton#topbarIconBtn:checked {{
        background-color: {accent_soft};
    }}
    QPushButton#ghostButton {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 5px 10px;
        color: {t["text_muted"]};
    }}
    QPushButton#ghostButton:hover {{
        background-color: {t["surface_alt"]};
        color: {t["text"]};
    }}
    QPushButton#exportButton {{
        background-color: {t["surface_alt"]};
        border: 1px solid {t["border"]};
        border-radius: 6px;
        padding: 5px 12px;
        font-weight: 600;
    }}
    QPushButton#exportButton:hover {{
        border-color: {accent_name};
    }}

    /* ---- Sidebar & Explorer ---- */
    QWidget#sidebar {{
        background-color: {t["surface"]};
        border-right: 1px solid {t["border"]};
    }}
    QWidget#sidebarHeader {{
        background-color: {t["surface"]};
        border-bottom: 1px solid {t["border"]};
    }}
    QLabel#sidebarTitle {{
        background: transparent;
        color: {t["text_muted"]};
        font-size: {muted_size}px;
        font-weight: 700;
        letter-spacing: 0.8px;
    }}
    QPushButton#sidebarPlusBtn {{
        background: transparent;
        border: none;
        border-radius: 5px;
        padding: 0px;
    }}
    QPushButton#sidebarPlusBtn:hover {{
        background-color: {t["surface_alt"]};
    }}
    QTreeView#explorerTree {{
        background-color: {t["surface"]};
        border: none;
        outline: none;
        padding: 4px;
    }}
    QTreeView#explorerTree::item {{
        padding: 4px 6px;
        border-radius: 5px;
    }}
    QTreeView#explorerTree::item:hover {{
        background-color: {t["surface_alt"]};
    }}
    QTreeView#explorerTree::item:selected {{
        background-color: {accent_soft};
        color: {t["text"]};
    }}
    QSplitter::handle {{
        background-color: {t["border"]};
    }}

    /* ---- Floating Canvas Overlays ---- */
    QFrame#floatingDock, QFrame#zoomPill {{
        background-color: {t["surface"]};
        border: 1px solid {t["border"]};
        border-radius: 10px;
    }}
    QFrame#dockSeparator {{
        background-color: {t["border"]};
        border: none;
    }}
    QPushButton#dockButton, QPushButton#dockDangerButton {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 7px;
        padding: 5px 10px;
    }}
    QPushButton#dockButton:hover {{
        background-color: {t["surface_alt"]};
    }}
    QPushButton#dockButton:checked {{
        background-color: {accent_soft};
        border-color: {accent_name};
    }}
    QPushButton#dockDangerButton:hover {{
        background-color: rgba(244, 127, 148, 0.16);
    }}
    QPushButton#zoomPercentBtn, QPushButton#zoomBtn {{
        background: transparent;
        border: none;
        border-radius: 5px;
        padding: 2px 6px;
        color: {t["text_muted"]};
    }}
    QPushButton#zoomPercentBtn:hover, QPushButton#zoomBtn:hover {{
        background-color: {t["surface_alt"]};
        color: {t["text"]};
    }}
    QLabel#selectionBadge {{
        background-color: {t["surface"]};
        color: {t["text"]};
        border: 1px solid {t["border"]};
        border-radius: 8px;
        padding: 4px 10px;
        font-size: {muted_size}px;
    }}

    /* ---- Command Palette ---- */
    QDialog#commandPalette {{
        background-color: {t["surface"]};
        border: 1px solid {t["border"]};
        border-radius: 12px;
    }}
    QLineEdit#paletteInput {{
        background-color: transparent;
        border: none;
        padding: 4px;
        font-size: {ui_size + 1}px;
    }}
    QListWidget#paletteList {{
        border: none;
        background-color: transparent;
    }}
    QLabel#paletteHint {{
        background: transparent;
        color: {t["text_muted"]};
        font-size: {muted_size}px;
        padding-left: 4px;
    }}

    /* ---- Lists, Buttons & Inputs ---- */
    QListWidget {{
        background-color: {t["surface"]};
        border: 1px solid {t["border"]};
        border-radius: 8px;
        padding: 4px;
        outline: none;
    }}
    QListWidget::item {{
        padding: 8px 12px;
        border-radius: 6px;
        margin: 1px 0;
        color: {t["text_muted"]};
    }}
    QListWidget::item:hover {{
        background-color: {t["surface_alt"]};
        color: {t["text"]};
    }}
    QListWidget::item:selected {{
        background-color: {accent_soft};
        color: {t["text"]};
        font-weight: 600;
    }}
    QPushButton {{
        background-color: {t["surface_alt"]};
        color: {t["text"]};
        border: 1px solid {t["border"]};
        border-radius: 7px;
        padding: 6px 14px;
    }}
    QPushButton:hover {{
        border-color: {accent_name};
    }}
    QPushButton#primary {{
        background-color: {accent_name};
        color: #0b0b0e;
        border: none;
        font-weight: 600;
    }}
    QPushButton#primary:hover {{
        background-color: {accent_hover};
    }}
    QComboBox, QSpinBox, QLineEdit, QFontComboBox {{
        background-color: {t["surface"]};
        color: {t["text"]};
        border: 1px solid {t["border"]};
        border-radius: 6px;
        padding: 5px 8px;
        min-height: 22px;
    }}
    QComboBox:hover, QSpinBox:hover, QLineEdit:focus, QFontComboBox:hover {{
        border-color: {accent_name};
    }}
    QComboBox QAbstractItemView {{
        background-color: {t["surface"]};
        color: {t["text"]};
        border: 1px solid {t["border"]};
        selection-background-color: {accent_soft};
    }}
    QGroupBox {{
        background-color: {t["surface"]};
        border: 1px solid {t["border"]};
        border-radius: 10px;
        margin-top: 12px;
        padding: 14px 12px 12px 12px;
        font-weight: 600;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 12px;
        padding: 0 6px;
        color: {t["text_muted"]};
    }}
    QCheckBox {{
        spacing: 8px;
    }}

    /* ---- Menus & Tables ---- */
    QMenu {{
        background-color: {t["surface"]};
        color: {t["text"]};
        border: 1px solid {t["border"]};
        border-radius: 8px;
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 18px;
        border-radius: 5px;
    }}
    QMenu::item:selected {{
        background-color: {accent_soft};
        color: {t["text"]};
    }}
    QMenu::separator {{
        height: 1px;
        background: {t["border"]};
        margin: 4px 8px;
    }}
    QTableWidget {{
        background-color: {t["surface"]};
        border: 1px solid {t["border"]};
        border-radius: 8px;
        gridline-color: {t["border"]};
    }}
    QHeaderView::section {{
        background-color: {t["surface_alt"]};
        color: {t["text_muted"]};
        border: none;
        border-bottom: 1px solid {t["border"]};
        padding: 6px 8px;
        font-weight: 600;
    }}
    QLabel#muted {{
        color: {t["text_muted"]};
        font-size: {muted_size}px;
    }}
    QLabel#section_title {{
        font-size: {title_size}px;
        font-weight: 700;
        padding-bottom: 4px;
    }}

    /* ---- Scrollbars ---- */
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 4px 2px 4px 0px;
    }}
    QScrollBar::handle:vertical {{
        background: rgba(150, 155, 175, 0.28);
        min-height: 28px;
        border-radius: 3px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: rgba(150, 155, 175, 0.48);
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        height: 0px;
        background: transparent;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 0px 4px 2px 4px;
    }}
    QScrollBar::handle:horizontal {{
        background: rgba(150, 155, 175, 0.28);
        min-width: 28px;
        border-radius: 3px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: rgba(150, 155, 175, 0.48);
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        width: 0px;
        background: transparent;
    }}
    """


def apply_theme(app, cfg: dict) -> None:
    """Apply the configured theme preset, accent color, and UI font to ``app``."""
    ui_family = load_custom_font(
        cfg.get("ui_font_path", ""),
        cfg.get("ui_font_family", "Segoe UI"),
    )
    ui_size = max(9, int(cfg.get("ui_font_size", 12)))

    font = QFont(ui_family)
    font.setPixelSize(ui_size)
    app.setFont(font)

    qss = build_stylesheet(
        cfg.get("theme", "Obsidian"),
        cfg.get("accent", DEFAULT_SETTINGS["accent"]),
        ui_family,
        ui_size,
    )
    app.setStyleSheet(qss)
