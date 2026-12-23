from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

STYLESHEET = """
/* ==================== BASE ==================== */
* {
    outline: none;
    font-family: "Segoe UI", "Inter", system-ui, sans-serif;
}

QMainWindow, QWidget {
    background-color: #0f0f11;
    color: #e6e6eb;
    font-size: 12px;
}

/* ==================== TOPBAR ==================== */
#topbar {
    background-color: #141417;
    border-bottom: 1px solid #24242a;
}

#brandLabel {
    font-size: 15px;
    font-weight: 800;
    letter-spacing: 3px;
    color: #f4f4f7;
    padding-right: 6px;
}

#projectBadge {
    color: #8c8c96;
    font-size: 11px;
    background-color: #1c1c21;
    border: 1px solid #282830;
    border-radius: 5px;
    padding: 3px 8px;
}

#topbarSeparator {
    background-color: #27272e;
    max-width: 1px;
    margin: 4px 4px;
}

/* ==================== BUTTONS ==================== */
QPushButton {
    background-color: #1c1c21;
    border: 1px solid #2b2b33;
    border-radius: 6px;
    padding: 6px 11px;
    color: #dcdce2;
    font-size: 12px;
}

QPushButton:hover {
    background-color: #25252c;
    border-color: #3a3a45;
    color: #ffffff;
}

QPushButton:pressed {
    background-color: #18181c;
}

QPushButton:checked {
    background-color: #e8e8ee;
    border-color: #e8e8ee;
    color: #0f0f11;
    font-weight: 600;
}

QPushButton#dangerButton:hover {
    background-color: #2d1c1e;
    border-color: #5c2d33;
    color: #f5b5bc;
}

QPushButton#iconButton {
    background: transparent;
    border: none;
    border-radius: 4px;
    color: #8f8f99;
    font-size: 14px;
    padding: 0px;
}

QPushButton#iconButton:hover {
    background-color: #232329;
    color: #f4f4f7;
}

QPushButton#iconButton:pressed {
    background-color: #2c2c34;
}

/* ==================== SIDEBAR / EXPLORER ==================== */
#sidebar {
    background-color: #121215;
    border-right: 1px solid #24242a;
}

#sidebarHeader {
    background-color: #141417;
    border-bottom: 1px solid #24242a;
}

#sidebarTitle {
    color: #8c8c96;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.5px;
}

QTreeView#explorerTree {
    background-color: #121215;
    border: none;
    color: #d0d0d8;
    font-size: 12px;
    padding: 6px 4px;
    show-decoration-selected: 1;
}

QTreeView#explorerTree::item {
    height: 28px;
    padding-left: 4px;
    border-radius: 5px;
    margin: 1px 2px;
}

QTreeView#explorerTree::item:hover {
    background-color: #1c1c22;
    color: #f4f4f7;
}

QTreeView#explorerTree::item:selected {
    background-color: #26262e;
    color: #ffffff;
}

/* ==================== SPLITTER & CANVAS ==================== */
QSplitter::handle {
    background-color: #24242a;
}

QSplitter::handle:hover {
    background-color: #3f3f4a;
}

QGraphicsView {
    border: none;
    background-color: #0d0d0f;
}

/* ==================== FOOTER ==================== */
#footer {
    background-color: #141417;
    border-top: 1px solid #24242a;
}

#statusLabel, #selectionLabel {
    color: #85858f;
    font-size: 11px;
}

/* ==================== MENUS, DIALOGS, INPUTS ==================== */
QMenu {
    background-color: #18181c;
    border: 1px solid #2a2a32;
    border-radius: 7px;
    padding: 4px;
}

QMenu::item {
    padding: 6px 20px 6px 12px;
    border-radius: 4px;
    color: #e0e0e6;
}

QMenu::item:selected {
    background-color: #282832;
    color: #ffffff;
}

QMenu::separator {
    height: 1px;
    background-color: #27272e;
    margin: 4px 8px;
}

QDialog, QMessageBox {
    background-color: #141417;
}

QLineEdit {
    background-color: #1b1b20;
    border: 1px solid #2e2e37;
    border-radius: 6px;
    padding: 6px 8px;
    color: #f0f0f5;
    selection-background-color: #464654;
}

QLineEdit:focus {
    border-color: #6b6b7a;
}

QToolTip {
    background-color: #1f1f25;
    color: #ededf2;
    border: 1px solid #32323c;
    border-radius: 4px;
    padding: 4px 6px;
    font-size: 11px;
}

/* ==================== SCROLLBARS ==================== */
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #2c2c35;
    border-radius: 4px;
    min-height: 28px;
}

QScrollBar::handle:vertical:hover {
    background: #42424f;
}

QScrollBar:horizontal {
    background: transparent;
    height: 8px;
    margin: 0px;
}

QScrollBar::handle:horizontal {
    background: #2c2c35;
    border-radius: 4px;
    min-width: 28px;
}

QScrollBar::handle:horizontal:hover {
    background: #42424f;
}

QScrollBar::add-line, QScrollBar::sub-line,
QScrollBar::add-page, QScrollBar::sub-page {
    background: none;
    border: none;
}
"""


def apply_theme(app: QApplication):
    app.setStyle("Fusion")

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor("#0f0f11"))
    palette.setColor(QPalette.WindowText, QColor("#e6e6eb"))
    palette.setColor(QPalette.Base, QColor("#141417"))
    palette.setColor(QPalette.AlternateBase, QColor("#1b1b20"))
    palette.setColor(QPalette.Text, QColor("#e6e6eb"))
    palette.setColor(QPalette.Button, QColor("#1c1c21"))
    palette.setColor(QPalette.ButtonText, QColor("#e6e6eb"))
    palette.setColor(QPalette.Highlight, QColor("#2f2f38"))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ToolTipBase, QColor("#1f1f25"))
    palette.setColor(QPalette.ToolTipText, QColor("#ededf2"))

    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)
