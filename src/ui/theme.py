from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

STYLESHEET = """
/* ==================== BASE ==================== */
* {
    outline: none;
    font-family: "Segoe UI", "Inter", system-ui, sans-serif;
}

QMainWindow, QWidget {
    background-color: #0b0b0e;
    color: #e6e6ef;
    font-size: 12px;
}

/* ==================== TOPBAR ==================== */
#topbar {
    background-color: #101116;
    border-bottom: 1px solid #20222b;
}

#brandLabel {
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.4px;
    color: #f4f4f8;
}

#breadcrumbLabel {
    color: #7c8092;
    font-size: 11px;
}

#statusDot {
    background-color: #4ade80;
    border-radius: 4px;
    min-width: 8px;
    max-width: 8px;
    min-height: 8px;
    max-height: 8px;
}

#statusDot[state="unsaved"] {
    background-color: #f5b942;
}

#statusDot[state="error"] {
    background-color: #f87171;
}

#statusText {
    color: #8fd3a8;
    font-size: 11px;
}

#statusText[state="unsaved"] {
    color: #f5c96a;
}

#statusText[state="error"] {
    color: #f89393;
}

#topbarSeparator {
    background-color: #262936;
}

/* ==================== BUTTONS ==================== */
QPushButton {
    background-color: #171820;
    border: 1px solid #262834;
    border-radius: 7px;
    padding: 5px 11px;
    color: #d8dae5;
    font-size: 12px;
}

QPushButton:hover {
    background-color: #20222c;
    border-color: #363948;
    color: #ffffff;
}

QPushButton:pressed {
    background-color: #13141a;
}

QPushButton:checked {
    background-color: #e8e8f0;
    border-color: #e8e8f0;
    color: #0b0b0e;
    font-weight: 600;
}

QPushButton#ghostButton {
    background: transparent;
    border: 1px solid transparent;
    color: #b4b8cc;
    padding: 5px 10px;
}

QPushButton#ghostButton:hover {
    background-color: #191b24;
    border-color: #292c3b;
    color: #f4f4f8;
}

QPushButton#exportButton {
    background-color: #181a22;
    border: 1px solid #303445;
    border-radius: 7px;
    color: #f0f1f7;
    font-weight: 600;
    padding: 5px 13px;
}

QPushButton#exportButton:hover {
    background-color: #232633;
    border-color: #4b5066;
}

QPushButton#topbarIconBtn {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 0px;
}

QPushButton#topbarIconBtn:hover {
    background-color: #1b1d26;
    border-color: #282b38;
}

QPushButton#topbarIconBtn:checked {
    background-color: #20222e;
    border-color: #323546;
}

QPushButton#topbarIconBtn:disabled {
    background: transparent;
    border-color: transparent;
}

/* ==================== SIDEBAR / EXPLORER ==================== */
#sidebar {
    background-color: #101116;
    border-right: 1px solid #20222b;
}

#sidebarHeader {
    background-color: #101116;
    border-bottom: 1px solid #1b1d25;
}

#sidebarTitle {
    color: #767a8c;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.6px;
}

QPushButton#sidebarPlusBtn {
    background-color: #171922;
    border: 1px solid #292c3a;
    border-radius: 6px;
    padding: 0px;
}

QPushButton#sidebarPlusBtn:hover {
    background-color: #232633;
    border-color: #3e4256;
}

QTreeView#explorerTree {
    background-color: #101116;
    border: none;
    color: #cfd2df;
    font-size: 12px;
    padding: 8px 6px;
    show-decoration-selected: 1;
}

QTreeView#explorerTree::item {
    height: 29px;
    padding-left: 4px;
    border-radius: 6px;
    margin: 1px 2px;
}

QTreeView#explorerTree::item:hover {
    background-color: #191b24;
    color: #f4f4f8;
}

QTreeView#explorerTree::item:selected {
    background-color: #232633;
    color: #ffffff;
}

/* ==================== FLOATING DOCK & ZOOM PILL ==================== */
#floatingDock, #zoomPill {
    background-color: rgba(18, 19, 26, 235);
    border: 1px solid #2b2d3b;
    border-radius: 12px;
}

#zoomPill {
    border-radius: 10px;
}

#dockSeparator {
    background-color: #2b2d3b;
}

QPushButton#dockButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 6px 11px;
    color: #c8cbd8;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#dockButton:hover {
    background-color: rgba(255, 255, 255, 16);
    border-color: rgba(255, 255, 255, 18);
    color: #ffffff;
}

QPushButton#dockButton:checked {
    background-color: #262936;
    border-color: #3c4054;
    color: #ffffff;
    font-weight: 600;
}

QPushButton#dockDangerButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 6px 8px;
}

QPushButton#dockDangerButton:hover {
    background-color: rgba(220, 75, 95, 38);
    border-color: rgba(220, 75, 95, 85);
}

QPushButton#zoomBtn {
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 0px;
}

QPushButton#zoomBtn:hover {
    background-color: rgba(255, 255, 255, 16);
}

QPushButton#zoomPercentBtn {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #d8dae6;
    font-size: 11px;
    font-weight: 600;
    padding: 3px 6px;
    min-width: 44px;
}

QPushButton#zoomPercentBtn:hover {
    background-color: rgba(255, 255, 255, 16);
    color: #ffffff;
}

/* ==================== COMMAND PALETTE ==================== */
QDialog#commandPalette {
    background-color: #13141b;
    border: 1px solid #303344;
    border-radius: 12px;
}

QLineEdit#paletteInput {
    background: transparent;
    border: none;
    color: #f4f4f9;
    font-size: 13px;
    padding: 6px 2px;
}

QListWidget#paletteList {
    background-color: #101116;
    border: 1px solid #222532;
    border-radius: 8px;
    padding: 4px;
    color: #d6d9e6;
    font-size: 12px;
}

QListWidget#paletteList::item {
    padding: 8px 10px;
    border-radius: 6px;
    margin: 1px 0px;
}

QListWidget#paletteList::item:hover {
    background-color: #1a1d27;
}

QListWidget#paletteList::item:selected {
    background-color: #262938;
    color: #ffffff;
}

QLabel#paletteHint {
    color: #6b6f85;
    font-size: 10px;
    padding: 0px 4px;
}

/* ==================== SPLITTER & CANVAS ==================== */
QSplitter::handle {
    background-color: #161820;
    border-left: 1px solid #20222b;
}

QSplitter::handle:hover {
    background-color: #3d4155;
}

QGraphicsView {
    border: none;
    background-color: #0b0b0e;
}

/* ==================== SELECTION BADGE ==================== */
#selectionBadge {
    background-color: rgba(18, 19, 26, 225);
    border: 1px solid #282a36;
    border-radius: 8px;
    color: #9da1b5;
    font-size: 11px;
    padding: 4px 10px;
}

/* ==================== MENUS, DIALOGS, INPUTS ==================== */
QMenu {
    background-color: #15161d;
    border: 1px solid #2a2c3a;
    border-radius: 8px;
    padding: 5px;
}

QMenu::item {
    padding: 6px 22px 6px 10px;
    border-radius: 5px;
    color: #e0e2ed;
}

QMenu::item:selected {
    background-color: #242734;
    color: #ffffff;
}

QMenu::item:disabled {
    color: #5c6072;
}

QMenu::separator {
    height: 1px;
    background-color: #252734;
    margin: 4px 8px;
}

QDialog, QMessageBox {
    background-color: #121319;
}

QLineEdit {
    background-color: #181a22;
    border: 1px solid #2c2f3e;
    border-radius: 7px;
    padding: 6px 9px;
    color: #f0f1f6;
    selection-background-color: #3f4358;
}

QLineEdit:focus {
    border-color: #6b718f;
}

QToolTip {
    background-color: #191b24;
    color: #edf0f7;
    border: 1px solid #2f3242;
    border-radius: 5px;
    padding: 4px 7px;
    font-size: 11px;
}

/* ==================== SCROLLBARS ==================== */
QScrollBar:vertical {
    background: transparent;
    width: 7px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #282a36;
    border-radius: 3px;
    min-height: 28px;
}

QScrollBar::handle:vertical:hover {
    background: #404457;
}

QScrollBar:horizontal {
    background: transparent;
    height: 7px;
    margin: 0px;
}

QScrollBar::handle:horizontal {
    background: #282a36;
    border-radius: 3px;
    min-width: 28px;
}

QScrollBar::handle:horizontal:hover {
    background: #404457;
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
    palette.setColor(QPalette.Window, QColor("#0b0b0e"))
    palette.setColor(QPalette.WindowText, QColor("#e6e6ef"))
    palette.setColor(QPalette.Base, QColor("#101116"))
    palette.setColor(QPalette.AlternateBase, QColor("#171820"))
    palette.setColor(QPalette.Text, QColor("#e6e6ef"))
    palette.setColor(QPalette.Button, QColor("#171820"))
    palette.setColor(QPalette.ButtonText, QColor("#e6e6ef"))
    palette.setColor(QPalette.Highlight, QColor("#2a2d3d"))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ToolTipBase, QColor("#191b24"))
    palette.setColor(QPalette.ToolTipText, QColor("#edf0f7"))

    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)
