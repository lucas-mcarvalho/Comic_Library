"""Tema escuro da aplicação."""

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from app.explore.cache import default_cache_dir

BACKGROUND = "#121418"
SURFACE = "#1b1e24"
SURFACE_HOVER = "#262a32"
BORDER = "#2e333c"
TEXT = "#e8eaed"
TEXT_MUTED = "#8c939e"
ACCENT = "#e5484d"
ACCENT_HOVER = "#f2555a"
READER_BACKGROUND = "#0b0c0e"

STYLESHEET = f"""
QMainWindow, QStackedWidget {{ background: {BACKGROUND}; }}

QToolBar {{
    background: {SURFACE};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 6px 10px;
    spacing: 6px;
}}
QToolBar#bottomBar {{ border-bottom: none; border-top: 1px solid {BORDER}; }}
QToolButton {{
    color: {TEXT};
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 6px 10px;
}}
QToolButton:hover {{ background: {SURFACE_HOVER}; }}
QToolButton:checked {{ background: {SURFACE_HOVER}; color: {ACCENT}; }}
QToolButton:disabled {{ color: {BORDER}; }}

QPushButton {{
    color: {TEXT};
    background: {SURFACE_HOVER};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 7px 14px;
}}
QPushButton:hover {{ border-color: {TEXT_MUTED}; }}
QPushButton#primary {{
    color: white;
    background: {ACCENT};
    border: none;
    font-weight: 600;
}}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}

QLineEdit, QPlainTextEdit {{
    color: {TEXT};
    background: {BACKGROUND};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: {ACCENT};
}}
QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: {TEXT_MUTED}; border-color: {BORDER}; }}
QDialog {{ background: {SURFACE}; }}

QListView {{ background: {BACKGROUND}; border: none; outline: none; }}
QScrollArea {{ background: {READER_BACKGROUND}; border: none; }}

QLabel#title {{ color: {TEXT}; font-size: 22px; font-weight: 600; }}
QLabel#muted {{ color: {TEXT_MUTED}; }}
QLabel#heading {{ color: {TEXT}; font-size: 16px; font-weight: 600; }}
QLabel#section {{ color: {TEXT_MUTED}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}

QScrollArea#detailsScroll, QWidget#detailsContent {{ background: transparent; }}
QLabel#detailsTitle {{ color: {TEXT}; font-size: 28px; font-weight: 700; }}
QLabel#detailsMeta {{ color: {TEXT}; font-size: 14px; }}
QLabel#summary {{ color: {TEXT}; font-size: 15px; }}
QLabel#summary[empty="true"] {{ color: {TEXT_MUTED}; font-style: italic; }}

QPushButton#flat {{ background: transparent; border: none; color: {TEXT_MUTED}; padding: 6px 8px; }}
QPushButton#flat:hover {{ color: {TEXT}; }}
QPushButton#segment {{ border-radius: 0; padding: 5px 12px; font-size: 12px; }}
QPushButton#segment[position="left"] {{ border-top-left-radius: 6px; border-bottom-left-radius: 6px; }}
QPushButton#segment[position="right"] {{ border-top-right-radius: 6px; border-bottom-right-radius: 6px; border-left: none; }}
QPushButton#segment[position="middle"] {{ border-left: none; }}
QPushButton#segment:checked {{ background: {ACCENT}; color: white; border-color: {ACCENT}; }}

QComboBox {{
    color: {TEXT};
    background: {SURFACE_HOVER};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 10px;
}}
QComboBox:hover {{ border-color: {TEXT_MUTED}; }}
QComboBox::drop-down {{ border: none; background: transparent; width: 24px; }}
QComboBox QAbstractItemView {{
    color: {TEXT};
    background: {SURFACE};
    border: 1px solid {BORDER};
    selection-background-color: {ACCENT};
}}
QCheckBox {{ color: {TEXT}; spacing: 6px; }}
QListWidget#tagList {{ background: {BACKGROUND}; border: 1px solid {BORDER}; border-radius: 6px; }}
QLabel#chapterRow {{ color: {TEXT}; padding: 8px 0; border-bottom: 1px solid {BORDER}; }}

QProgressBar {{ background: {BORDER}; border: none; border-radius: 2px; max-height: 4px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 2px; }}

QStatusBar {{ background: {SURFACE}; color: {TEXT_MUTED}; border-top: 1px solid {BORDER}; }}
QStatusBar::item {{ border: none; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {BORDER}; border-radius: 3px; min-height: 30px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: {TEXT_MUTED}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QSlider::groove:horizontal {{ height: 4px; background: {BORDER}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
/* Leitura da direita para a esquerda: a parte lida fica à direita do marcador */
QSlider#rightToLeft::sub-page:horizontal {{ background: {BORDER}; }}
QSlider#rightToLeft::add-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: {TEXT};
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}}

QToolTip {{ color: {TEXT}; background: {SURFACE}; border: 1px solid {BORDER}; padding: 4px; }}
QMessageBox {{ background: {SURFACE}; }}
"""


# A folha de estilo só aceita a seta da caixa de seleção como arquivo; ele é gravado no cache
ARROW_SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" width="10" height="6" viewBox="0 0 10 6">
<path d="M1 1l4 4 4-4" fill="none" stroke="{TEXT_MUTED}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""


def _arrow_style() -> str:
    path = default_cache_dir() / "ui" / "arrow-down.svg"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists() or path.read_text() != ARROW_SVG:
            path.write_text(ARROW_SVG)
    except OSError:
        return ""
    return f'QComboBox::down-arrow {{ image: url("{path.as_posix()}"); width: 10px; height: 6px; }}'


def apply_dark_theme(app: QApplication):
    app.setStyle("Fusion")

    palette = QPalette()
    colors = {
        QPalette.Window: BACKGROUND,
        QPalette.WindowText: TEXT,
        QPalette.Base: SURFACE,
        QPalette.AlternateBase: SURFACE_HOVER,
        QPalette.Text: TEXT,
        QPalette.Button: SURFACE,
        QPalette.ButtonText: TEXT,
        QPalette.Highlight: ACCENT,
        QPalette.HighlightedText: "#ffffff",
        QPalette.ToolTipBase: SURFACE,
        QPalette.ToolTipText: TEXT,
        QPalette.PlaceholderText: TEXT_MUTED,
        QPalette.Link: ACCENT,
    }
    for role, color in colors.items():
        palette.setColor(role, QColor(color))
    for role in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText):
        palette.setColor(QPalette.Disabled, role, QColor(TEXT_MUTED))

    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET + _arrow_style())
