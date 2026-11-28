"""Tela de um mangá do Explorar: capa, sinopse, fontes oficiais, capítulos e a Minha lista."""

import html

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.database.database import LIST_STATUSES, Library, MangaListEntry
from app.explore.mangadex import official_links
from app.explore.models import CONTENT_RATING_NAMES, Chapter, Manga, OfficialLink, ResultPage, merge_links
from app.ui import theme
from app.ui.details_page import TEXT_MAX_WIDTH, BackdropPage, rounded, summary_html
from app.ui.explore.search_page import credit_label
from app.ui.explore.tasks import ExploreService
from app.ui.flow_layout import FlowLayout

COVER_SIZE = QSize(300, 450)
CHAPTERS_PER_PAGE = 50
CHAPTER_LANGUAGE = "pt-br"
# Botões de fontes oficiais mostrados antes do "Mais fontes"
VISIBLE_LINKS = 6
ALT_TITLES_SHOWN = 4


class MangaPage(BackdropPage):
    back_requested = Signal()
    list_changed = Signal()  # o mangá entrou, saiu ou mudou na Minha lista

    def __init__(self, service: ExploreService, library: Library):
        super().__init__()
        self.service = service
        self.library = library
        self.manga: Manga | None = None
        self.cover_url = ""  # miniatura guardada na Minha lista
        self.generation = 0
        self.chapter_offset = 0
        self.chapter_page: ResultPage[Chapter] | None = None
        self.links: list[OfficialLink] = []
        self.show_all_links = False

        scroll = QScrollArea()
        scroll.setObjectName("detailsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.viewport().setAutoFillBackground(False)
        self.scroll = scroll
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        content = QWidget()
        content.setObjectName("detailsContent")
        page = QVBoxLayout(content)
        page.setContentsMargins(40, 24, 40, 40)
        page.setSpacing(24)
        scroll.setWidget(content)

        self.back_button = QPushButton("← Explorar")
        self.back_button.setObjectName("flat")
        self.back_button.setToolTip("Voltar (Esc)")
        self.back_button.clicked.connect(self.back_requested)
        page.addWidget(self.back_button, alignment=Qt.AlignLeft)

        body = QHBoxLayout()
        body.setSpacing(40)
        page.addLayout(body)
        page.addStretch()

        # ---------- coluna da capa e da Minha lista ----------
        cover_column = QVBoxLayout()
        cover_column.setSpacing(12)
        self.cover = QLabel()
        self.cover.setFixedSize(COVER_SIZE)
        self.cover.setAlignment(Qt.AlignCenter)
        shadow = QGraphicsDropShadowEffect(blurRadius=40, xOffset=0, yOffset=12, color=QColor(0, 0, 0, 180))
        self.cover.setGraphicsEffect(shadow)
        cover_column.addWidget(self.cover)
        cover_column.addSpacing(8)

        cover_column.addWidget(self._label("section", "MINHA LISTA"))
        self.list_status = QComboBox()
        self.list_status.addItem("Fora da lista", "")
        for key, name in LIST_STATUSES.items():
            self.list_status.addItem(name, key)
        self.list_status.currentIndexChanged.connect(self._save_entry)
        cover_column.addWidget(self.list_status)
        self.last_chapter = QLineEdit()
        self.last_chapter.setPlaceholderText("Último capítulo lido (ex.: 42)")
        self.last_chapter.editingFinished.connect(self._chapter_edited)
        cover_column.addWidget(self.last_chapter)
        self.list_feedback = self._label("muted")
        cover_column.addWidget(self.list_feedback)
        cover_column.addStretch()
        cover_widget = QWidget()
        cover_widget.setLayout(cover_column)
        cover_widget.setFixedWidth(COVER_SIZE.width())
        body.addWidget(cover_widget, alignment=Qt.AlignTop)

        # ---------- coluna do texto ----------
        info = QVBoxLayout()
        info.setSpacing(10)
        body.addLayout(info, 1)

        self.title = self._label("detailsTitle")
        self.title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.alt_titles = self._label("muted")
        self.alt_titles.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.meta = self._label("detailsMeta")
        self.people = self._label("muted")
        self.tags = self._label("muted")
        for widget in (self.title, self.alt_titles, self.meta, self.people, self.tags):
            info.addWidget(widget)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(3)
        self.progress.setMaximumWidth(TEXT_MAX_WIDTH)
        info.addWidget(self.progress)
        self.error = self._label("muted")
        info.addWidget(self.error)
        info.addSpacing(10)

        info.addWidget(self._label("section", "LER OFICIALMENTE"))
        links_widget = QWidget()
        links_widget.setMaximumWidth(TEXT_MAX_WIDTH)
        self.links_flow = FlowLayout(links_widget)
        info.addWidget(links_widget)
        self.links_status = self._label("muted")
        info.addWidget(self.links_status)
        info.addSpacing(10)

        info.addWidget(self._label("section", "SINOPSE"))
        self.summary = self._label("summary")
        self.summary.setTextFormat(Qt.RichText)
        self.summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.summary.setMaximumWidth(TEXT_MAX_WIDTH)
        info.addWidget(self.summary)
        info.addSpacing(10)

        chapters_header = QHBoxLayout()
        chapters_title = self._label("section", "CAPÍTULOS EM PORTUGUÊS (BRASIL)")
        chapters_title.setWordWrap(False)
        chapters_header.addWidget(chapters_title)
        chapters_header.addStretch()
        self.previous_chapters = QPushButton("‹ Mais novos")
        self.previous_chapters.setObjectName("flat")
        self.previous_chapters.clicked.connect(lambda: self._load_chapters(self.chapter_offset - CHAPTERS_PER_PAGE))
        self.chapters_range = self._label("muted")
        self.chapters_range.setWordWrap(False)
        self.next_chapters = QPushButton("Mais antigos ›")
        self.next_chapters.setObjectName("flat")
        self.next_chapters.clicked.connect(lambda: self._load_chapters(self.chapter_offset + CHAPTERS_PER_PAGE))
        for widget in (self.previous_chapters, self.chapters_range, self.next_chapters):
            chapters_header.addWidget(widget)
        header_widget = QWidget()
        header_widget.setLayout(chapters_header)
        header_widget.setMaximumWidth(TEXT_MAX_WIDTH)
        chapters_header.setContentsMargins(0, 0, 0, 0)
        info.addWidget(header_widget)

        self.chapters = QVBoxLayout()
        self.chapters.setSpacing(0)
        info.addLayout(self.chapters)
        self.chapters_status = self._label("muted")
        info.addWidget(self.chapters_status)
        info.addSpacing(16)

        credit = credit_label()
        credit.setMaximumWidth(TEXT_MAX_WIDTH)
        info.addWidget(credit)
        self.site_link = self._label("muted")
        self.site_link.setOpenExternalLinks(True)
        info.addWidget(self.site_link)
        info.addStretch()

        for key in (Qt.Key_Escape, Qt.Key_Backspace):
            QShortcut(QKeySequence(key), self, self.back_requested.emit, context=Qt.WidgetWithChildrenShortcut)

    @staticmethod
    def _label(name: str = "", text: str = "") -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        if name:
            label.setObjectName(name)
        return label

    def set_back_text(self, text: str):
        self.back_button.setText(f"← {text}")

    # ---------- abrir um mangá ----------

    def show_manga(self, manga: Manga):
        """Mangá vindo da busca: os dados já estão completos."""
        self._start(manga, manga.cover_url(256))
        self._loaded_manga(self.generation, manga)

    def show_entry(self, entry: MangaListEntry):
        """Mangá da Minha lista: só id, título e capa estão no banco; o resto vem do MangaDex."""
        self._start(Manga(entry.manga_id, entry.title), entry.cover_url)
        self._load_cover(entry.cover_url)
        self.progress.setVisible(True)
        generation = self.generation
        self.service.api.run(
            lambda: self.service.mangadex.manga(entry.manga_id),
            lambda manga: self._loaded_manga(generation, manga),
            lambda message: self._manga_failed(generation, message),
        )

    def _start(self, manga: Manga, cover_url: str):
        self.generation += 1
        self.manga = manga
        self.cover_url = cover_url
        self.links = []
        self.show_all_links = False
        self.scroll.verticalScrollBar().setValue(0)
        self.error.setVisible(False)
        self.progress.setVisible(False)
        self.cover.setPixmap(QPixmap())
        self.cover.setText("Carregando capa…")
        self.set_backdrop(None)
        self._render_info(manga)
        self._render_links()
        self.links_status.setText("Procurando fontes oficiais…")
        self._clear_chapters()
        self.chapters_status.setText("")
        self.chapters_range.setText("")
        self.previous_chapters.setVisible(False)
        self.next_chapters.setVisible(False)
        self._show_entry()

    def _loaded_manga(self, generation: int, manga: Manga):
        if generation != self.generation:
            return
        self.manga = manga
        self.cover_url = manga.cover_url(256) or self.cover_url
        self.progress.setVisible(False)
        self._render_info(manga)
        self._load_cover(manga.cover_url(512))
        self._load_chapters(0)

        # Links do próprio MangaDex na hora; os da AniList chegam depois
        self.links = official_links(manga)
        self._render_links()
        self.links_status.setText("Procurando mais fontes na AniList…")
        self.service.api.run(
            lambda: self.service.anilist.official_links(manga),
            lambda links: self._loaded_links(generation, links),
            lambda message: self._loaded_links(generation, []),
        )

    def _manga_failed(self, generation: int, message: str):
        if generation != self.generation:
            return
        self.progress.setVisible(False)
        self.error.setText(f"Não foi possível carregar os dados do mangá. {message}")
        self.error.setVisible(True)
        self.links_status.setText("")

    # ---------- informações ----------

    def _render_info(self, manga: Manga):
        self.title.setText(manga.title)
        self.alt_titles.setText("  ·  ".join(manga.alt_titles[:ALT_TITLES_SHOWN]))
        self.alt_titles.setVisible(bool(manga.alt_titles))
        if len(manga.alt_titles) > ALT_TITLES_SHOWN:
            self.alt_titles.setToolTip("\n".join(manga.alt_titles))

        meta = [manga.status_name, str(manga.year or ""), manga.demographic_name]
        if manga.content_rating:
            meta.append(CONTENT_RATING_NAMES.get(manga.content_rating, manga.content_rating))
        meta = [part for part in meta if part]
        self.meta.setText("  •  ".join(meta))
        self.meta.setVisible(bool(meta))

        if manga.authors and manga.authors == manga.artists:
            people = f"Autor: {', '.join(manga.authors)}"
        else:
            parts = []
            if manga.authors:
                parts.append(f"História: {', '.join(manga.authors)}")
            if manga.artists:
                parts.append(f"Arte: {', '.join(manga.artists)}")
            people = "  ·  ".join(parts)
        self.people.setText(people)
        self.people.setVisible(bool(people))
        self.tags.setText("  ·  ".join(manga.tags))
        self.tags.setVisible(bool(manga.tags))

        if manga.description:
            self.summary.setText(summary_html(manga.description))
            self.summary.setProperty("empty", False)
        else:
            self.summary.setText("Sem sinopse em português ou inglês no MangaDex.")
            self.summary.setProperty("empty", True)
        self.summary.style().polish(self.summary)
        self.site_link.setText(f'<a href="{html.escape(manga.site_url)}">Ver no MangaDex</a>')

    def _load_cover(self, url: str):
        if not url:
            self.cover.setText("Sem capa")
            return
        generation = self.generation
        self.service.api.run(
            lambda: self.service.mangadex.cover_from_url(url),
            lambda data: self._set_cover(generation, data),
            lambda message: self._set_cover(generation, None),
        )

    def _set_cover(self, generation: int, data: bytes | None):
        if generation != self.generation:
            return
        pixmap = QPixmap()
        if not data or not pixmap.loadFromData(data):
            if self.cover.pixmap().isNull():
                self.cover.setText("Sem capa")
            return
        ratio = self.devicePixelRatioF()
        scaled = pixmap.scaled(COVER_SIZE * ratio, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        scaled.setDevicePixelRatio(ratio)
        self.cover.setPixmap(rounded(scaled, 8))
        self.set_backdrop(pixmap)

    # ---------- fontes oficiais ----------

    def _loaded_links(self, generation: int, links: list[OfficialLink]):
        if generation != self.generation:
            return
        self.links = merge_links(self.links, links)
        self._render_links()
        self.links_status.setText("" if self.links else "Nenhuma fonte oficial encontrada.")
        self.links_status.setVisible(not self.links)

    def _render_links(self):
        self.links_flow.clear()
        shown = self.links if self.show_all_links else self.links[:VISIBLE_LINKS]
        for position, link in enumerate(shown):
            button = QPushButton(f"Ler oficialmente em {link.site}")
            if position == 0:
                button.setObjectName("primary")
            button.setToolTip(link.url)
            button.clicked.connect(lambda checked=False, url=link.url: QDesktopServices.openUrl(QUrl(url)))
            self.links_flow.addWidget(button)
        if len(self.links) > VISIBLE_LINKS and not self.show_all_links:
            more = QPushButton(f"Mais {len(self.links) - VISIBLE_LINKS} fontes")
            more.setObjectName("flat")
            more.clicked.connect(self._expand_links)
            self.links_flow.addWidget(more)
        self.links_status.setVisible(True)

    def _expand_links(self):
        self.show_all_links = True
        self._render_links()
        self.links_status.setVisible(False)

    # ---------- capítulos ----------

    def _clear_chapters(self):
        while (item := self.chapters.takeAt(0)) is not None:
            if widget := item.widget():
                widget.deleteLater()

    def _load_chapters(self, offset: int):
        if self.manga is None:
            return
        self.chapter_offset = max(0, offset)
        self.chapters_status.setText("Carregando capítulos…")
        self.chapters_status.setVisible(True)
        self.previous_chapters.setEnabled(False)
        self.next_chapters.setEnabled(False)
        generation, manga_id, offset = self.generation, self.manga.id, self.chapter_offset
        self.service.api.run(
            lambda: self.service.mangadex.chapters(manga_id, CHAPTER_LANGUAGE, offset, CHAPTERS_PER_PAGE),
            lambda page: self._loaded_chapters(generation, page),
            lambda message: self._chapters_failed(generation, message),
        )

    def _loaded_chapters(self, generation: int, page: ResultPage[Chapter]):
        if generation != self.generation:
            return
        self.chapter_page = page
        self._clear_chapters()
        for chapter in page.items:
            self.chapters.addWidget(self._chapter_row(chapter))
        if page.total:
            first = page.offset + 1
            self.chapters_range.setText(f"{first}–{page.offset + len(page.items)} de {page.total}")
        else:
            self.chapters_range.setText("")
        self.chapters_status.setText("" if page.items else "Nenhum capítulo em português no MangaDex.")
        self.chapters_status.setVisible(not page.items)
        paged = page.total > CHAPTERS_PER_PAGE
        self.previous_chapters.setVisible(paged)
        self.next_chapters.setVisible(paged)
        self.previous_chapters.setEnabled(page.offset > 0)
        self.next_chapters.setEnabled(page.has_more)

    def _chapters_failed(self, generation: int, message: str):
        if generation != self.generation:
            return
        self.chapters_status.setText(f"Não foi possível carregar os capítulos. {message}")
        self.chapters_status.setVisible(True)
        self.previous_chapters.setEnabled(self.chapter_offset > 0)
        self.next_chapters.setEnabled(True)

    def _chapter_row(self, chapter: Chapter) -> QLabel:
        details = []
        if chapter.groups:
            details.append(", ".join(chapter.groups))  # crédito aos grupos de tradução
        if chapter.published_at:
            details.append(chapter.published_at.astimezone().strftime("%d/%m/%Y"))
        line = html.escape("  ·  ".join(details))
        if chapter.external_url:
            link = html.escape(chapter.external_url)
            line += f'{"  ·  " if line else ""}<a href="{link}" style="color: {theme.ACCENT};">ler no site oficial</a>'
        label = QLabel(f'<b>{html.escape(chapter.label)}</b><br><span style="color: {theme.TEXT_MUTED};">{line}</span>')
        label.setObjectName("chapterRow")
        label.setTextFormat(Qt.RichText)
        label.setOpenExternalLinks(True)
        label.setWordWrap(True)
        label.setMaximumWidth(TEXT_MAX_WIDTH)
        return label

    # ---------- Minha lista ----------

    def _show_entry(self):
        entry = self.library.manga_entry(self.manga.id) if self.manga else None
        self.list_status.blockSignals(True)
        self.list_status.setCurrentIndex(max(0, self.list_status.findData(entry.status if entry else "")))
        self.list_status.blockSignals(False)
        self.last_chapter.setText(entry.last_chapter if entry else "")
        self.list_feedback.setText("")

    def _chapter_edited(self):
        # Anotar um capítulo num mangá fora da lista já o coloca em "Lendo"
        if self.last_chapter.text().strip() and not self.list_status.currentData():
            self.list_status.setCurrentIndex(self.list_status.findData("reading"))  # dispara _save_entry
        else:
            self._save_entry()

    def _save_entry(self):
        if self.manga is None:
            return
        status = self.list_status.currentData()
        old = self.library.manga_entry(self.manga.id)
        if not status:
            if old is None:
                return
            self.library.remove_manga_entry(self.manga.id)
            self.last_chapter.clear()
            self.list_feedback.setText("Removido da Minha lista.")
        else:
            chapter = self.last_chapter.text().strip()
            if old and (old.status, old.last_chapter) == (status, chapter):
                return
            self.library.save_manga_entry(self.manga.id, self.manga.title, self.cover_url, status, chapter)
            self.list_feedback.setText("Salvo na Minha lista.")
        self.list_changed.emit()
