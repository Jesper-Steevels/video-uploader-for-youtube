"""Colours, icons and the style sheet for the white and dark modes."""
from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .storage import ASSETS

DELETE, DELETE_HOVER = "#c42b1c", "#9c2115"  # the red delete button, in both modes

THEMES = {
    "light": {
        "window": "#ffffff", "text": "#1b1b1b", "muted": "#5c5c5c", "grid": "#dcdcdc",
        "border": "#c4c4c4", "field": "#ffffff", "button": "#ebebeb", "button_hover": "#dedede",
        "button_press": "#d0d0d0", "button_off": "#f5f5f5", "text_off": "#9a9a9a",
        "select": "#dcebf9", "accent": "#0f6cbd", "scroll": "#b4b4b4",
        "uploaded": ("#dff6dd", "#0e700e", "#0c5e0c"), "failed": ("#fde7e9", "#c42b1c", "#a4210f"),
        "uploading": ("#e1effa", "#0f6cbd", "#0c5a9e"), "waiting": ("#f3f3f3", "#b8b8b8", "#5c5c5c"),
    },
    "dark": {
        "window": "#1f1f1f", "text": "#ffffff", "muted": "#c0c0c0", "grid": "#3b3b3b",
        "border": "#525252", "field": "#2a2a2a", "button": "#484848", "button_hover": "#565656",
        "button_press": "#3c3c3c", "button_off": "#2d2d2d", "text_off": "#7d7d7d",
        "select": "#17405f", "accent": "#4ba0e8", "scroll": "#6e6e6e",
        "uploaded": ("#16401f", "#2f9e4a", "#8ce99f"), "failed": ("#4a1c1e", "#d0474c", "#ffb0b3"),
        "uploading": ("#133a56", "#4ba0e8", "#a9d6ff"), "waiting": ("#2d2d2d", "#666666", "#c0c0c0"),
    },
}


def pixmap(name, color, size, ratio=1.0):
    """Draw an icon from assets/icons in the given colour."""
    svg = (ASSETS / "icons" / f"{name}.svg").read_text(encoding="utf-8")
    svg = svg.replace("<svg ", f'<svg fill="{color}" ', 1)
    image = QPixmap(round(size * ratio), round(size * ratio))
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(image.rect()))
    painter.end()
    image.setDevicePixelRatio(ratio)
    return image


def icon(name, colors, size):
    result = QIcon()
    for ratio in (1, 2):
        result.addPixmap(pixmap(name, colors["text"], size, ratio), QIcon.Mode.Normal)
        result.addPixmap(pixmap(name, colors["text_off"], size, ratio), QIcon.Mode.Disabled)
    return result


def style_sheet(c, scale):
    px = lambda value: f"{round(value * scale)}px"
    return f"""
    * {{ font-family: Inter, "Segoe UI"; font-weight: 600; font-size: {px(13)}; color: {c['text']}; }}
    #window, QDialog, QMessageBox {{ background: {c['window']}; }}
    QLineEdit, QComboBox {{
        background: {c['field']}; border: 1px solid {c['border']}; border-radius: 2px;
        padding: 0 {px(10)}; min-height: {px(32)}; selection-background-color: {c['accent']};
        selection-color: white; }}
    QLineEdit:focus, QComboBox:focus {{ border: 1px solid {c['accent']}; }}
    QComboBox::drop-down {{ border: none; width: {px(30)}; }}
    QComboBox::down-arrow {{ image: none; }}
    QComboBox QAbstractItemView {{
        background: {c['field']}; border: 1px solid {c['border']}; outline: none;
        selection-background-color: {c['select']}; selection-color: {c['text']}; }}
    QPushButton {{
        background: {c['button']}; border: 1px solid transparent; border-radius: 2px;
        padding: 0 {px(13)}; min-height: {px(34)}; font-size: {px(14)}; font-weight: 700; }}
    QPushButton:hover {{ background: {c['button_hover']}; }}
    QPushButton:pressed {{ background: {c['button_press']}; }}
    QPushButton:focus {{ border: 1px solid {c['accent']}; }}
    QPushButton:disabled {{ background: {c['button_off']}; color: {c['text_off']}; }}
    QPushButton[square="true"] {{ padding: 0; min-width: {px(36)}; max-width: {px(36)}; }}
    QTableView {{
        background: {c['window']}; border: none; border-bottom: 1px solid {c['grid']};
        gridline-color: {c['grid']}; outline: none; }}
    QHeaderView {{ background: {c['window']}; }}
    QHeaderView::section {{
        background: {c['window']}; border: none; border-right: 1px solid {c['grid']};
        border-bottom: 1px solid {c['grid']}; padding: 0 {px(12)}; min-height: {px(34)};
        font-weight: 700; }}
    QProgressBar {{ background: {c['button']}; border: none; border-radius: 2px;
        min-height: {px(6)}; max-height: {px(6)}; }}
    QProgressBar::chunk {{ background: {c['accent']}; border-radius: 2px; }}
    QScrollBar:vertical {{ background: transparent; width: {px(12)}; margin: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: {px(12)}; margin: 0; }}
    QScrollBar::handle {{ background: {c['scroll']}; border-radius: 3px; margin: 3px;
        min-height: {px(32)}; min-width: {px(32)}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QMenu {{ background: {c['field']}; border: 1px solid {c['border']}; padding: {px(4)}; }}
    QMenu::item {{ padding: {px(7)} {px(20)}; }}
    QMenu::item:selected {{ background: {c['select']}; }}
    QMenu::item:disabled {{ color: {c['text_off']}; }}
    QCheckBox {{ spacing: {px(8)}; }}
    QCheckBox::indicator {{ width: {px(16)}; height: {px(16)}; border-radius: 2px;
        border: 1px solid {c['muted']}; background: {c['field']}; }}
    QCheckBox::indicator:checked {{ background: #0f6cbd; border-color: {c['accent']};
        image: url("{(ASSETS / 'icons' / 'check-white.svg').as_posix()}"); }}
    QToolTip {{ background: {c['field']}; border: 1px solid {c['border']}; padding: {px(4)}; }}
    """
