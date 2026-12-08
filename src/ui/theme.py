from PySide6.QtGui import QPalette, QColor
from PySide6.QtWidgets import QApplication


def apply_theme(app: QApplication):
    app.setStyle("Fusion")

    palette = QPalette()

    palette.setColor(
        QPalette.Window,
        QColor("#181a20")
    )

    palette.setColor(
        QPalette.WindowText,
        QColor("#e8eaf0")
    )

    palette.setColor(
        QPalette.Base,
        QColor("#20232b")
    )

    palette.setColor(
        QPalette.AlternateBase,
        QColor("#292d37")
    )

    palette.setColor(
        QPalette.Text,
        QColor("#e8eaf0")
    )

    palette.setColor(
        QPalette.Button,
        QColor("#292d37")
    )

    palette.setColor(
        QPalette.ButtonText,
        QColor("#e8eaf0")
    )

    palette.setColor(
        QPalette.Highlight,
        QColor("#6875d9")
    )

    palette.setColor(
        QPalette.HighlightedText,
        QColor("#ffffff")
    )

    app.setPalette(palette)
