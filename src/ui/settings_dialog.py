from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFontComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ui.theme import (
    ACCENT_OPTIONS,
    DEFAULT_SETTINGS,
    THEME_PRESETS,
    get_theme_palette,
    load_custom_font,
)


def _scroll_area(content: QWidget) -> QScrollArea:
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setWidget(content)
    return scroll


def _make_card() -> tuple[QFrame, QVBoxLayout]:
    card = QFrame()
    card.setObjectName("settings_card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    return card, lay


def _make_divider() -> QFrame:
    line = QFrame()
    line.setObjectName("settings_divider")
    line.setFixedHeight(1)
    return line


def _make_row(
    title: str,
    subtitle: str,
    control: QWidget | QHBoxLayout,
    first: bool = False,
) -> QWidget:
    wrap = QWidget()
    outer = QVBoxLayout(wrap)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)

    if not first:
        outer.addWidget(_make_divider())

    row = QHBoxLayout()
    row.setContentsMargins(16, 12, 16, 12)
    row.setSpacing(16)

    text_col = QVBoxLayout()
    text_col.setContentsMargins(0, 0, 0, 0)
    text_col.setSpacing(2)

    lbl_title = QLabel(title)
    lbl_title.setObjectName("row_title")
    text_col.addWidget(lbl_title)

    if subtitle:
        lbl_sub = QLabel(subtitle)
        lbl_sub.setObjectName("row_sub")
        lbl_sub.setWordWrap(True)
        text_col.addWidget(lbl_sub)

    row.addLayout(text_col, 1)

    if isinstance(control, QHBoxLayout):
        row.addLayout(control)
    else:
        row.addWidget(control)

    outer.addLayout(row)
    return wrap


class SettingsDialog(QDialog):
    settings_changed = Signal(dict)

    def __init__(self, current_settings: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumSize(700, 480)
        self.resize(820, 560)

        self._cfg = dict(DEFAULT_SETTINGS)
        self._cfg.update(current_settings or {})

        self._build_ui()
        self._apply_local_style()
        self._load_into_widgets()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- BODY: Sidebar + Content ----
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        # Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("settings_sidebar")
        sidebar.setFixedWidth(190)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(12, 18, 12, 14)
        sb_lay.setSpacing(10)

        sb_title = QLabel("Settings")
        sb_title.setObjectName("sidebar_title")
        sb_lay.addWidget(sb_title)

        self.nav = QListWidget()
        self.nav.setObjectName("settings_nav")
        self.nav.setFocusPolicy(Qt.NoFocus)
        self.nav.addItems(["Appearance", "Canvas", "Editor & Save", "Shortcuts"])
        self.nav.setCurrentRow(0)
        sb_lay.addWidget(self.nav, 1)

        hint_lbl = QLabel("Shortcut: Ctrl + ,")
        hint_lbl.setObjectName("row_sub")
        hint_lbl.setAlignment(Qt.AlignCenter)
        sb_lay.addWidget(hint_lbl)

        body.addWidget(sidebar)

        # Right Pages
        self.pages = QStackedWidget()
        self.pages.setObjectName("settings_pages")
        self.pages.addWidget(self._make_appearance_page())
        self.pages.addWidget(self._make_canvas_page())
        self.pages.addWidget(self._make_editor_page())
        self.pages.addWidget(self._make_shortcuts_page())
        body.addWidget(self.pages, 1)

        root.addLayout(body, 1)

        # ---- FOOTER ----
        footer = QFrame()
        footer.setObjectName("settings_footer")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(16, 12, 16, 12)
        f_lay.setSpacing(8)

        self.reset_btn = QPushButton("Reset Defaults")
        self.reset_btn.clicked.connect(self._reset_defaults)
        f_lay.addWidget(self.reset_btn)

        f_lay.addStretch()

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.reject)
        f_lay.addWidget(self.cancel_btn)

        self.apply_btn = QPushButton("Apply")
        self.apply_btn.clicked.connect(self._emit_settings)
        f_lay.addWidget(self.apply_btn)

        self.ok_btn = QPushButton("Save & Close")
        self.ok_btn.setObjectName("primary_btn")
        self.ok_btn.clicked.connect(self._save_and_close)
        f_lay.addWidget(self.ok_btn)

        root.addWidget(footer)

        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)

    def _page_shell(self, heading: str, subheading: str) -> tuple[QWidget, QVBoxLayout]:
        container = QWidget()
        container.setObjectName("page_container")
        lay = QVBoxLayout(container)
        lay.setContentsMargins(24, 20, 20, 20)
        lay.setSpacing(14)

        head = QVBoxLayout()
        head.setSpacing(3)
        t = QLabel(heading)
        t.setObjectName("page_title")
        s = QLabel(subheading)
        s.setObjectName("row_sub")
        head.addWidget(t)
        head.addWidget(s)
        lay.addLayout(head)

        return container, lay

    def _section_label(self, text: str) -> QLabel:
        lbl = QLabel(text.upper())
        lbl.setObjectName("section_label")
        return lbl

    # ---------------- APPEARANCE ----------------
    def _make_appearance_page(self) -> QScrollArea:
        page, lay = self._page_shell(
            "Appearance",
            "Customize theme palette, accent color, and custom typography.",
        )

        # Theme card
        lay.addWidget(self._section_label("Theme"))
        t_card, t_lay = _make_card()

        self.theme_combo = QComboBox()
        self.theme_combo.setMinimumWidth(150)
        self.theme_combo.addItems(list(THEME_PRESETS.keys()))
        self.theme_combo.currentTextChanged.connect(self._on_theme_preview)
        t_lay.addWidget(
            _make_row(
                "Theme Preset",
                "Switch the workspace color palette.",
                self.theme_combo,
                first=True,
            )
        )

        accent_ctrl = QHBoxLayout()
        accent_ctrl.setSpacing(8)
        self.accent_combo = QComboBox()
        self.accent_combo.setMinimumWidth(130)
        for name, hex_col in ACCENT_OPTIONS.items():
            self.accent_combo.addItem(name, hex_col)
        self.accent_combo.addItem("Custom...", "custom")
        self.accent_combo.currentIndexChanged.connect(self._on_accent_preset_changed)

        self.accent_swatch = QPushButton("")
        self.accent_swatch.setFixedSize(28, 28)
        self.accent_swatch.setCursor(Qt.PointingHandCursor)
        self.accent_swatch.setToolTip("Pick custom accent color")
        self.accent_swatch.clicked.connect(self._pick_custom_accent)

        accent_ctrl.addWidget(self.accent_combo)
        accent_ctrl.addWidget(self.accent_swatch)
        t_lay.addWidget(
            _make_row(
                "Accent Color",
                "Used for active buttons, highlights, and selection.",
                accent_ctrl,
            )
        )
        lay.addWidget(t_card)

        # UI Font card
        lay.addWidget(self._section_label("UI Font"))
        ui_card, ui_lay = _make_card()

        self.ui_font_combo = QFontComboBox()
        self.ui_font_combo.setMaximumWidth(210)
        self.ui_font_combo.currentFontChanged.connect(lambda _: self._refresh_previews())
        ui_lay.addWidget(
            _make_row(
                "System Font",
                "Default interface font family.",
                self.ui_font_combo,
                first=True,
            )
        )

        ui_file_ctrl = QHBoxLayout()
        ui_file_ctrl.setSpacing(6)
        self.ui_font_label = QLabel("None")
        self.ui_font_label.setObjectName("file_pill")
        self.ui_font_btn = QPushButton("Load File")
        self.ui_font_btn.clicked.connect(lambda: self._pick_font_file("ui"))
        self.ui_font_clear = QPushButton("Clear")
        self.ui_font_clear.clicked.connect(lambda: self._clear_font_file("ui"))
        ui_file_ctrl.addWidget(self.ui_font_label)
        ui_file_ctrl.addWidget(self.ui_font_btn)
        ui_file_ctrl.addWidget(self.ui_font_clear)
        ui_lay.addWidget(
            _make_row(
                "Custom Font File",
                "Load a local .ttf / .otf / .ttc file.",
                ui_file_ctrl,
            )
        )

        self.ui_font_size = QSpinBox()
        self.ui_font_size.setRange(9, 20)
        self.ui_font_size.setSuffix(" px")
        self.ui_font_size.setFixedWidth(90)
        self.ui_font_size.valueChanged.connect(lambda _: self._refresh_previews())
        ui_lay.addWidget(
            _make_row(
                "UI Font Size",
                "Base text size across menus and panels.",
                self.ui_font_size,
            )
        )

        self.ui_preview = QLabel("The quick brown fox jumps over the lazy dog — 0123456789")
        self.ui_preview.setObjectName("font_preview")
        ui_lay.addWidget(_make_divider())
        ui_lay.addWidget(self.ui_preview)
        lay.addWidget(ui_card)

        # Code Font card
        lay.addWidget(self._section_label("Code Node Font"))
        code_card, code_lay = _make_card()

        self.code_font_combo = QFontComboBox()
        self.code_font_combo.setFontFilters(QFontComboBox.MonospacedFonts)
        self.code_font_combo.setMaximumWidth(210)
        self.code_font_combo.currentFontChanged.connect(lambda _: self._refresh_previews())
        code_lay.addWidget(
            _make_row(
                "Monospace Font",
                "Font used inside code snippet nodes.",
                self.code_font_combo,
                first=True,
            )
        )

        code_file_ctrl = QHBoxLayout()
        code_file_ctrl.setSpacing(6)
        self.code_font_label = QLabel("None")
        self.code_font_label.setObjectName("file_pill")
        self.code_font_btn = QPushButton("Load File")
        self.code_font_btn.clicked.connect(lambda: self._pick_font_file("code"))
        self.code_font_clear = QPushButton("Clear")
        self.code_font_clear.clicked.connect(lambda: self._clear_font_file("code"))
        code_file_ctrl.addWidget(self.code_font_label)
        code_file_ctrl.addWidget(self.code_font_btn)
        code_file_ctrl.addWidget(self.code_font_clear)
        code_lay.addWidget(
            _make_row(
                "Custom Font File",
                "Load a local .ttf / .otf / .ttc file.",
                code_file_ctrl,
            )
        )

        self.code_font_size = QSpinBox()
        self.code_font_size.setRange(8, 18)
        self.code_font_size.setSuffix(" pt")
        self.code_font_size.setFixedWidth(90)
        self.code_font_size.valueChanged.connect(lambda _: self._refresh_previews())
        code_lay.addWidget(
            _make_row(
                "Code Font Size",
                "Font size inside code nodes.",
                self.code_font_size,
            )
        )

        self.code_preview = QLabel("def nexus_init(canvas): return {'nodes': 0, 'active': True}")
        self.code_preview.setObjectName("font_preview")
        code_lay.addWidget(_make_divider())
        code_lay.addWidget(self.code_preview)
        lay.addWidget(code_card)

        lay.addStretch()
        return _scroll_area(page)

    # ---------------- CANVAS ----------------
    def _make_canvas_page(self) -> QScrollArea:
        page, lay = self._page_shell(
            "Canvas",
            "Configure background grid appearance and workspace snapping.",
        )

        lay.addWidget(self._section_label("Grid"))
        card, card_lay = _make_card()

        self.grid_style_combo = QComboBox()
        self.grid_style_combo.setMinimumWidth(140)
        self.grid_style_combo.addItem("Dots", "dots")
        self.grid_style_combo.addItem("Lines", "lines")
        self.grid_style_combo.addItem("None", "none")
        card_lay.addWidget(
            _make_row(
                "Grid Style",
                "Choose between dot matrix, grid lines, or blank canvas.",
                self.grid_style_combo,
                first=True,
            )
        )

        self.grid_size_spin = QSpinBox()
        self.grid_size_spin.setRange(16, 64)
        self.grid_size_spin.setSingleStep(4)
        self.grid_size_spin.setSuffix(" px")
        self.grid_size_spin.setFixedWidth(95)
        card_lay.addWidget(
            _make_row(
                "Grid Spacing",
                "Distance between minor grid marks.",
                self.grid_size_spin,
            )
        )

        self.snap_check = QCheckBox("Enabled")
        card_lay.addWidget(
            _make_row(
                "Snap to Grid",
                "Reserved for aligning dragged nodes to grid increments.",
                self.snap_check,
            )
        )

        lay.addWidget(card)
        lay.addStretch()
        return _scroll_area(page)

    # ---------------- EDITOR & SAVE ----------------
    def _make_editor_page(self) -> QScrollArea:
        page, lay = self._page_shell(
            "Editor & Save",
            "Manage autosave timing and startup behavior.",
        )

        lay.addWidget(self._section_label("Workspace Behavior"))
        card, card_lay = _make_card()

        self.autosave_check = QCheckBox("Enabled")
        card_lay.addWidget(
            _make_row(
                "Autosave",
                "Automatically save changes to disk after editing.",
                self.autosave_check,
                first=True,
            )
        )

        self.autosave_spin = QSpinBox()
        self.autosave_spin.setRange(500, 10000)
        self.autosave_spin.setSingleStep(250)
        self.autosave_spin.setSuffix(" ms")
        self.autosave_spin.setFixedWidth(110)
        card_lay.addWidget(
            _make_row(
                "Autosave Delay",
                "Wait time after the last edit before saving.",
                self.autosave_spin,
            )
        )

        self.restore_check = QCheckBox("Enabled")
        card_lay.addWidget(
            _make_row(
                "Restore Last Project",
                "Reopen your previous workspace automatically on launch.",
                self.restore_check,
            )
        )

        lay.addWidget(card)
        lay.addStretch()
        return _scroll_area(page)

    # ---------------- SHORTCUTS ----------------
    def _make_shortcuts_page(self) -> QScrollArea:
        page, lay = self._page_shell(
            "Shortcuts",
            "Quick keyboard and mouse controls for faster navigation.",
        )

        shortcuts = [
            ("Space + Drag / Middle Drag", "Pan canvas"),
            ("Mouse Wheel", "Zoom in / out"),
            ("Double Click Canvas", "Add Note at cursor"),
            ("Drag Port → Empty Space", "Create & connect new node"),
            ("Right Click Wire", "Cut connection"),
            ("Ctrl + G", "Group selected nodes into Frame"),
            ("Ctrl + Shift + G", "Ungroup selected Frame"),
            ("Ctrl + D", "Duplicate selected node(s)"),
            ("Ctrl + A", "Select all visible nodes"),
            ("Delete / Backspace", "Delete selected node / wire / ungroup"),
            ("Ctrl + ,", "Open Settings"),
        ]

        table = QTableWidget(len(shortcuts), 2)
        table.setObjectName("shortcuts_table")
        table.setHorizontalHeaderLabels(["Shortcut", "Action"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionMode(QTableWidget.NoSelection)
        table.setFocusPolicy(Qt.NoFocus)
        table.setShowGrid(False)
        table.setAlternatingRowColors(True)
        table.horizontalHeader().setStretchLastSection(True)
        table.setColumnWidth(0, 230)

        for r, (key, desc) in enumerate(shortcuts):
            k_item = QTableWidgetItem(key)
            k_font = QFont()
            k_font.setBold(True)
            k_item.setFont(k_font)
            table.setItem(r, 0, k_item)
            table.setItem(r, 1, QTableWidgetItem(desc))
            table.setRowHeight(r, 34)

        table.setFixedHeight(34 * len(shortcuts) + 34)
        lay.addWidget(table)
        lay.addStretch()
        return _scroll_area(page)

    # ---------------- LOCAL POLISHED STYLE ----------------
    def _apply_local_style(self):
        t = get_theme_palette(self._cfg.get("theme", "Obsidian"))
        accent = QColor(self._cfg.get("accent", "#6ea8ff"))
        accent_hex = accent.name()
        accent_hover = accent.lighter(115).name()
        accent_soft = f"rgba({accent.red()}, {accent.green()}, {accent.blue()}, 0.16)"
        is_light = QColor(t["bg"]).lightness() > 150
        thumb = "rgba(0,0,0,0.18)" if is_light else "rgba(255,255,255,0.16)"
        thumb_hover = "rgba(0,0,0,0.32)" if is_light else "rgba(255,255,255,0.28)"
        alt_row = "rgba(0,0,0,0.03)" if is_light else "rgba(255,255,255,0.025)"

        self.setStyleSheet(
            f"""
            QDialog {{
                background-color: {t["bg"]};
                color: {t["text"]};
            }}
            QWidget#page_container {{
                background-color: {t["bg"]};
            }}
            QFrame#settings_sidebar {{
                background-color: {t["surface"]};
                border-right: 1px solid {t["border"]};
            }}
            QFrame#settings_footer {{
                background-color: {t["surface"]};
                border-top: 1px solid {t["border"]};
            }}
            QLabel#sidebar_title {{
                font-size: 16px;
                font-weight: 700;
                padding: 2px 6px 6px 6px;
                background: transparent;
            }}
            QListWidget#settings_nav {{
                background: transparent;
                border: none;
                outline: none;
                padding: 0;
            }}
            QListWidget#settings_nav::item {{
                padding: 9px 12px;
                border-radius: 7px;
                margin-bottom: 3px;
                color: {t["text_muted"]};
                font-weight: 500;
            }}
            QListWidget#settings_nav::item:hover {{
                background-color: {t["surface_alt"]};
                color: {t["text"]};
            }}
            QListWidget#settings_nav::item:selected {{
                background-color: {accent_soft};
                color: {t["text"]};
                font-weight: 600;
            }}
            QLabel#page_title {{
                font-size: 19px;
                font-weight: 700;
                background: transparent;
            }}
            QLabel#section_label {{
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 0.9px;
                color: {t["text_muted"]};
                padding: 4px 2px 0px 2px;
                background: transparent;
            }}
            QFrame#settings_card {{
                background-color: {t["surface"]};
                border: 1px solid {t["border"]};
                border-radius: 10px;
            }}
            QFrame#settings_divider {{
                background-color: {t["border"]};
                border: none;
            }}
            QLabel#row_title {{
                font-size: 12px;
                font-weight: 600;
                color: {t["text"]};
                background: transparent;
            }}
            QLabel#row_sub {{
                font-size: 11px;
                color: {t["text_muted"]};
                background: transparent;
            }}
            QLabel#file_pill {{
                background-color: {t["surface_alt"]};
                border: 1px solid {t["border"]};
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 11px;
                color: {t["text_muted"]};
                max-width: 150px;
            }}
            QLabel#font_preview {{
                background-color: {t["surface_alt"]};
                color: {t["text"]};
                padding: 10px 16px;
                border-bottom-left-radius: 9px;
                border-bottom-right-radius: 9px;
            }}
            QPushButton {{
                background-color: {t["surface_alt"]};
                color: {t["text"]};
                border: 1px solid {t["border"]};
                border-radius: 7px;
                padding: 6px 13px;
                font-weight: 500;
            }}
            QPushButton:hover {{
                border-color: {accent_hex};
            }}
            QPushButton#primary_btn {{
                background-color: {accent_hex};
                color: #0b0b0e;
                border: none;
                font-weight: 700;
                padding: 6px 16px;
            }}
            QPushButton#primary_btn:hover {{
                background-color: {accent_hover};
            }}
            QComboBox, QSpinBox, QFontComboBox {{
                background-color: {t["surface_alt"]};
                color: {t["text"]};
                border: 1px solid {t["border"]};
                border-radius: 6px;
                padding: 5px 8px;
                min-height: 20px;
            }}
            QComboBox:hover, QSpinBox:hover, QFontComboBox:hover {{
                border-color: {accent_hex};
            }}
            QTableWidget#shortcuts_table {{
                background-color: {t["surface"]};
                alternate-background-color: {alt_row};
                border: 1px solid {t["border"]};
                border-radius: 10px;
                padding: 2px;
            }}
            QTableWidget#shortcuts_table::item {{
                padding: 0 12px;
                border: none;
            }}
            QHeaderView::section {{
                background-color: {t["surface_alt"]};
                color: {t["text_muted"]};
                border: none;
                border-bottom: 1px solid {t["border"]};
                padding: 7px 12px;
                font-size: 11px;
                font-weight: 700;
            }}
            /* ---- CUSTOM SLIM SCROLLBAR ---- */
            QScrollArea {{
                background: transparent;
                border: none;
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 8px;
                margin: 6px 2px 6px 0px;
            }}
            QScrollBar::handle:vertical {{
                background: {thumb};
                min-height: 28px;
                border-radius: 3px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {thumb_hover};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                height: 0px;
                background: transparent;
            }}
            QScrollBar:horizontal {{
                background: transparent;
                height: 8px;
                margin: 0px 6px 2px 6px;
            }}
            QScrollBar::handle:horizontal {{
                background: {thumb};
                min-width: 28px;
                border-radius: 3px;
            }}
            QScrollBar::handle:horizontal:hover {{
                background: {thumb_hover};
            }}
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
            QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
                width: 0px;
                background: transparent;
            }}
            """
        )

    # ---------------- LOGIC ----------------
    def _update_swatch(self, hex_col: str):
        self.accent_swatch.setStyleSheet(
            f"background-color: {hex_col}; border: 1px solid rgba(255,255,255,0.25); border-radius: 6px;"
        )

    def _on_theme_preview(self, theme_name: str):
        self._cfg["theme"] = theme_name
        self._apply_local_style()

    def _on_accent_preset_changed(self):
        val = self.accent_combo.currentData()
        if val == "custom":
            self._pick_custom_accent()
        elif val:
            self._cfg["accent"] = val
            self._update_swatch(val)
            self._apply_local_style()

    def _pick_custom_accent(self):
        col = QColorDialog.getColor(QColor(self._cfg["accent"]), self, "Pick Accent Color")
        if col.isValid():
            self._cfg["accent"] = col.name()
            self._update_swatch(col.name())
            self._apply_local_style()

    def _pick_font_file(self, target: str):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Font File",
            "",
            "Font Files (*.ttf *.otf *.ttc)",
        )
        if not path:
            return
        family = load_custom_font(path, "")
        if not family:
            return
        if target == "ui":
            self._cfg["ui_font_path"] = path
            self._cfg["ui_font_family"] = family
            self.ui_font_label.setText(Path(path).name)
            self.ui_font_label.setToolTip(f"{family} — {path}")
        else:
            self._cfg["code_font_path"] = path
            self._cfg["code_font_family"] = family
            self.code_font_label.setText(Path(path).name)
            self.code_font_label.setToolTip(f"{family} — {path}")
        self._refresh_previews()

    def _clear_font_file(self, target: str):
        if target == "ui":
            self._cfg["ui_font_path"] = ""
            self.ui_font_label.setText("None")
            self.ui_font_label.setToolTip("")
        else:
            self._cfg["code_font_path"] = ""
            self.code_font_label.setText("None")
            self.code_font_label.setToolTip("")
        self._refresh_previews()

    def _refresh_previews(self):
        ui_fam = (
            self._cfg["ui_font_family"]
            if self._cfg["ui_font_path"]
            else self.ui_font_combo.currentFont().family()
        )
        ui_f = QFont(ui_fam)
        ui_f.setPixelSize(self.ui_font_size.value())
        self.ui_preview.setFont(ui_f)

        code_fam = (
            self._cfg["code_font_family"]
            if self._cfg["code_font_path"]
            else self.code_font_combo.currentFont().family()
        )
        code_f = QFont(code_fam, self.code_font_size.value())
        self.code_preview.setFont(code_f)

    def _load_into_widgets(self):
        self.theme_combo.blockSignals(True)
        self.theme_combo.setCurrentText(self._cfg["theme"])
        self.theme_combo.blockSignals(False)

        idx = self.accent_combo.findData(self._cfg["accent"])
        self.accent_combo.blockSignals(True)
        self.accent_combo.setCurrentIndex(idx if idx >= 0 else self.accent_combo.count() - 1)
        self.accent_combo.blockSignals(False)
        self._update_swatch(self._cfg["accent"])

        self.ui_font_combo.setCurrentFont(QFont(self._cfg["ui_font_family"]))
        self.ui_font_label.setText(
            Path(self._cfg["ui_font_path"]).name if self._cfg["ui_font_path"] else "None"
        )
        self.ui_font_size.setValue(int(self._cfg["ui_font_size"]))

        self.code_font_combo.setCurrentFont(QFont(self._cfg["code_font_family"]))
        self.code_font_label.setText(
            Path(self._cfg["code_font_path"]).name if self._cfg["code_font_path"] else "None"
        )
        self.code_font_size.setValue(int(self._cfg["code_font_size"]))

        g_idx = self.grid_style_combo.findData(self._cfg["grid_style"])
        self.grid_style_combo.setCurrentIndex(max(0, g_idx))
        self.grid_size_spin.setValue(int(self._cfg["grid_size"]))
        self.snap_check.setChecked(bool(self._cfg["snap_to_grid"]))

        self.autosave_check.setChecked(bool(self._cfg["autosave_enabled"]))
        self.autosave_spin.setValue(int(self._cfg["autosave_interval"]))
        self.restore_check.setChecked(bool(self._cfg["restore_last_project"]))

        self._refresh_previews()

    def get_settings(self) -> dict:
        if not self._cfg["ui_font_path"]:
            self._cfg["ui_font_family"] = self.ui_font_combo.currentFont().family()
        if not self._cfg["code_font_path"]:
            self._cfg["code_font_family"] = self.code_font_combo.currentFont().family()

        self._cfg.update(
            {
                "theme": self.theme_combo.currentText(),
                "ui_font_size": self.ui_font_size.value(),
                "code_font_size": self.code_font_size.value(),
                "grid_style": self.grid_style_combo.currentData(),
                "grid_size": self.grid_size_spin.value(),
                "snap_to_grid": self.snap_check.isChecked(),
                "autosave_enabled": self.autosave_check.isChecked(),
                "autosave_interval": self.autosave_spin.value(),
                "restore_last_project": self.restore_check.isChecked(),
            }
        )
        return dict(self._cfg)

    def _emit_settings(self):
        self.settings_changed.emit(self.get_settings())

    def _save_and_close(self):
        self._emit_settings()
        self.accept()

    def _reset_defaults(self):
        self._cfg = dict(DEFAULT_SETTINGS)
        self._apply_local_style()
        self._load_into_widgets()
        self._emit_settings()
