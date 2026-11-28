"""Cartões da grade de capas, usados na biblioteca e no Explorar mangás."""

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QListView, QListWidget, QStyle, QStyledItemDelegate

from app.ui import theme

COVER_SIZE = QSize(160, 240)
CARD_PADDING = 10
TITLE_LINES = 2
PROGRESS_ROLE = Qt.UserRole + 1
BADGE_ROLE = Qt.UserRole + 2  # etiqueta no canto direito da capa (formato, situação na lista…)
LEFT_BADGE_ROLE = Qt.UserRole + 3  # etiqueta no canto esquerdo ("LIDA", último capítulo…)
PLACEHOLDER_ROLE = Qt.UserRole + 4  # texto no lugar da capa enquanto ela não existe


def card_cover(data: bytes, ratio: float) -> QPixmap:
    """Capa do tamanho do cartão, cortando as sobras e mantendo o topo."""
    source = QPixmap()
    source.loadFromData(data)
    if source.isNull():
        return source
    target = COVER_SIZE * ratio
    scaled = source.scaled(target, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    cover = scaled.copy((scaled.width() - target.width()) // 2, 0, target.width(), target.height())
    cover.setDevicePixelRatio(ratio)
    return cover


def cover_grid() -> QListWidget:
    grid = QListWidget()
    grid.setViewMode(QListView.IconMode)
    grid.setResizeMode(QListView.Adjust)
    grid.setMovement(QListView.Static)
    grid.setUniformItemSizes(True)
    grid.setSpacing(6)
    grid.setMouseTracking(True)
    grid.setVerticalScrollMode(QListView.ScrollPerPixel)
    grid.setItemDelegate(CardDelegate(grid))
    return grid


class CardDelegate(QStyledItemDelegate):
    """Desenha cada item como um cartão: capa arredondada, etiquetas e título."""

    def sizeHint(self, option, index):
        title_height = option.fontMetrics.lineSpacing() * TITLE_LINES
        return QSize(
            COVER_SIZE.width() + CARD_PADDING * 2,
            COVER_SIZE.height() + title_height + CARD_PADDING * 3,
        )

    def paint(self, painter: QPainter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        card = option.rect.adjusted(4, 4, -4, -4)
        selected = bool(option.state & QStyle.State_Selected)
        hovered = bool(option.state & QStyle.State_MouseOver)
        if selected or hovered:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(theme.SURFACE_HOVER))
            painter.drawRoundedRect(card, 10, 10)

        cover = QRect(
            card.center().x() - COVER_SIZE.width() // 2,
            card.top() + CARD_PADDING - 4,
            COVER_SIZE.width(),
            COVER_SIZE.height(),
        )
        clip = QPainterPath()
        clip.addRoundedRect(cover, 6, 6)
        painter.setClipPath(clip)

        pixmap = index.data(Qt.DecorationRole)
        if isinstance(pixmap, QPixmap) and not pixmap.isNull():
            painter.drawPixmap(cover, pixmap)
        else:
            painter.fillRect(cover, QColor(theme.SURFACE))
            painter.setPen(QColor(theme.TEXT_MUTED))
            painter.drawText(cover, Qt.AlignCenter, index.data(PLACEHOLDER_ROLE) or "Carregando…")
        progress = index.data(PROGRESS_ROLE) or 0.0
        if progress > 0:
            bar = QRect(cover.left(), cover.bottom() - 4, cover.width(), 5)
            painter.fillRect(bar, QColor(0, 0, 0, 170))
            painter.fillRect(bar.adjusted(0, 0, -round(bar.width() * (1 - progress)), 0), QColor(theme.ACCENT))
        painter.setClipping(False)

        if selected:
            painter.setPen(QPen(QColor(theme.ACCENT), 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(cover.adjusted(1, 1, -1, -1), 6, 6)

        if badge := index.data(BADGE_ROLE):
            self._paint_badge(painter, cover, badge)
        if badge := index.data(LEFT_BADGE_ROLE):
            self._paint_badge(painter, cover, badge, left=True)

        title = QRect(
            cover.left(),
            cover.bottom() + 8,
            cover.width(),
            option.fontMetrics.lineSpacing() * TITLE_LINES,
        )
        painter.setPen(QColor(theme.TEXT))
        painter.setFont(option.font)
        text = option.fontMetrics.elidedText(index.data(Qt.DisplayRole) or "", Qt.ElideRight, title.width() * TITLE_LINES)
        painter.drawText(title, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, text)
        painter.restore()

    def _paint_badge(self, painter: QPainter, cover: QRect, label: str, left: bool = False):
        painter.save()
        font = QFont(painter.font())
        font.setPointSizeF(font.pointSizeF() * 0.75)
        font.setBold(True)
        painter.setFont(font)
        width = min(painter.fontMetrics().horizontalAdvance(label) + 10, cover.width() // 2 - 8)
        label = painter.fontMetrics().elidedText(label, Qt.ElideRight, width - 10)
        x = cover.left() + 6 if left else cover.right() - width - 6
        badge = QRect(x, cover.top() + 6, width, painter.fontMetrics().height() + 4)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 170))
        painter.drawRoundedRect(badge, 4, 4)
        painter.setPen(QColor("white"))
        painter.drawText(badge, Qt.AlignCenter, label)
        painter.restore()
