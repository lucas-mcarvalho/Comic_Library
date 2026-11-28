"""Busca do Explorar: título, filtros e a grade de capas vinda do MangaDex."""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.explore.models import (
    CONTENT_RATING_NAMES,
    DEFAULT_CONTENT_RATINGS,
    DEMOGRAPHIC_NAMES,
    LANGUAGE_NAMES,
    STATUS_NAMES,
    Manga,
    ResultPage,
    SearchFilters,
    Tag,
)
from app.ui import theme
from app.ui.cards import BADGE_ROLE, PLACEHOLDER_ROLE, card_cover, cover_grid
from app.ui.explore.tasks import ExploreService

PAGE_SIZE = 24
# Espera depois da última tecla ou filtro antes de buscar, para não fazer uma requisição por letra
SEARCH_DELAY_MS = 500
TAG_GROUPS = {"genre": "Gêneros", "theme": "Temas", "format": "Formato", "content": "Conteúdo"}
# Etiqueta da capa conforme o idioma original
ORIGIN_BADGES = {"ja": "MANGÁ", "ko": "MANHWA", "zh": "MANHUA", "zh-hk": "MANHUA"}


def credit_label() -> QLabel:
    """Crédito exigido pelas regras de uso da API do MangaDex."""
    label = QLabel(
        f'Catálogo, capas e capítulos: <a href="https://mangadex.org" style="color: {theme.ACCENT};">MangaDex</a>'
        f' · fontes oficiais: MangaDex e <a href="https://anilist.co" style="color: {theme.ACCENT};">AniList</a>.'
        " O Comic Library não hospeda nem exibe capítulos: a leitura é feita nos sites oficiais."
    )
    label.setObjectName("muted")
    label.setWordWrap(True)
    label.setOpenExternalLinks(True)
    return label


def message_page(title: str) -> tuple[QWidget, QLabel, QLabel, QPushButton]:
    """Página centralizada para estados vazios e erros: título, explicação e um botão."""
    page = QWidget()
    layout = QVBoxLayout(page)
    layout.setAlignment(Qt.AlignCenter)
    layout.setSpacing(12)
    heading = QLabel(title)
    heading.setObjectName("title")
    heading.setAlignment(Qt.AlignCenter)
    text = QLabel()
    text.setObjectName("muted")
    text.setAlignment(Qt.AlignCenter)
    text.setWordWrap(True)
    text.setMinimumWidth(420)
    button = QPushButton()
    layout.addWidget(heading)
    layout.addWidget(text)
    layout.addWidget(button, alignment=Qt.AlignCenter)
    return page, heading, text, button


class TagsDialog(QDialog):
    def __init__(self, tags: list[Tag], selected: set[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Tags")
        self.resize(360, 520)
        layout = QVBoxLayout(self)

        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrar tags…")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._filter)
        layout.addWidget(self.filter)

        note = QLabel("Mostra só os mangás que têm todas as tags marcadas.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        self.list = QListWidget()
        self.list.setObjectName("tagList")
        group = None
        for tag in tags:
            if tag.group != group:
                group = tag.group
                header = QListWidgetItem(TAG_GROUPS.get(group, group).upper())
                header.setFlags(Qt.NoItemFlags)
                self.list.addItem(header)
            item = QListWidgetItem(tag.name)
            item.setData(Qt.UserRole, tag.id)
            # Sem ItemIsUserCheckable: o clique (na caixinha ou no nome) é tratado só em _toggle
            item.setFlags(Qt.ItemIsEnabled)
            item.setCheckState(Qt.Checked if tag.id in selected else Qt.Unchecked)
            self.list.addItem(item)
        self.list.itemClicked.connect(self._toggle)
        layout.addWidget(self.list)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        clear = buttons.addButton("Limpar", QDialogButtonBox.ResetRole)
        clear.clicked.connect(lambda: [item.setCheckState(Qt.Unchecked) for item in self._tag_items()])
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _tag_items(self) -> list[QListWidgetItem]:
        return [item for row in range(self.list.count()) if (item := self.list.item(row)).data(Qt.UserRole)]

    def _toggle(self, item: QListWidgetItem):
        if item.data(Qt.UserRole):
            item.setCheckState(Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked)

    def _filter(self, text: str):
        query = text.strip().casefold()
        for row in range(self.list.count()):
            item = self.list.item(row)
            item.setHidden(bool(query) and (not item.data(Qt.UserRole) or query not in item.text().casefold()))

    def selected_ids(self) -> tuple[str, ...]:
        return tuple(item.data(Qt.UserRole) for item in self._tag_items() if item.checkState() == Qt.Checked)


class SearchPage(QWidget):
    manga_selected = Signal(object)  # Manga

    def __init__(self, service: ExploreService):
        super().__init__()
        self.service = service
        self.generation = 0
        self.started = False
        self.loading = False
        self.last_page: ResultPage | None = None
        self.items: dict[str, QListWidgetItem] = {}
        self.tags: list[Tag] | None = None
        self.tag_ids: tuple[str, ...] = ()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 12)
        layout.setSpacing(10)

        search_row = QHBoxLayout()
        self.title = QLineEdit()
        self.title.setPlaceholderText("Buscar mangá por título…")
        self.title.setClearButtonEnabled(True)
        self.title.returnPressed.connect(self.search)
        search_button = QPushButton("Buscar")
        search_button.setObjectName("primary")
        search_button.clicked.connect(self.search)
        search_row.addWidget(self.title, 1)
        search_row.addWidget(search_button)
        layout.addLayout(search_row)

        self.search_timer = QTimer(self, singleShot=True, interval=SEARCH_DELAY_MS)
        self.search_timer.timeout.connect(self.search)
        self.title.textEdited.connect(lambda: self.search_timer.start())

        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.language = self._combo({**LANGUAGE_NAMES, "": "Qualquer idioma"}, "pt-br")
        self.language.setToolTip("Mostra só mangás com capítulos neste idioma")
        self.status = self._combo({"": "Qualquer situação", **STATUS_NAMES})
        self.demographic = self._combo({"": "Qualquer demografia", **DEMOGRAPHIC_NAMES})
        self.tags_button = QPushButton("Tags")
        self.tags_button.clicked.connect(self.choose_tags)
        for widget in (self.language, self.status, self.demographic, self.tags_button):
            filters.addWidget(widget)
        filters.addSpacing(12)
        rating_label = QLabel("Classificação:")
        rating_label.setObjectName("muted")
        filters.addWidget(rating_label)
        self.ratings: dict[str, QCheckBox] = {}
        for key, name in CONTENT_RATING_NAMES.items():
            box = QCheckBox(name)
            box.setChecked(key in DEFAULT_CONTENT_RATINGS)
            box.toggled.connect(self._filters_changed)
            self.ratings[key] = box
            filters.addWidget(box)
        filters.addStretch()
        layout.addLayout(filters)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # indeterminada: "carregando"
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(3)
        self.progress.setVisible(False)
        layout.addWidget(self.progress)

        self.grid = cover_grid()
        self.grid.itemClicked.connect(lambda item: self.manga_selected.emit(item.data(Qt.UserRole)))
        self.grid.itemActivated.connect(lambda item: self.manga_selected.emit(item.data(Qt.UserRole)))
        self.grid.verticalScrollBar().valueChanged.connect(self._scrolled)
        self.message, self.message_title, self.message_text, self.message_button = message_page("")
        self.message_button.clicked.connect(self.search)
        self.results = QStackedWidget()
        self.results.addWidget(self.grid)
        self.results.addWidget(self.message)
        layout.addWidget(self.results, 1)

        footer = QHBoxLayout()
        self.count = QLabel()
        self.count.setObjectName("muted")
        self.more_button = QPushButton("Carregar mais")
        self.more_button.clicked.connect(self.load_more)
        footer.addWidget(self.count, 1)
        footer.addWidget(self.more_button)
        layout.addLayout(footer)
        layout.addWidget(credit_label())

        self._update_footer()

    def _combo(self, options: dict[str, str], default: str = "") -> QComboBox:
        combo = QComboBox()
        for key, name in options.items():
            combo.addItem(name, key)
        combo.setCurrentIndex(max(0, combo.findData(default)))
        combo.currentIndexChanged.connect(self._filters_changed)
        return combo

    def _filters_changed(self):
        self.search_timer.start()

    def filters(self) -> SearchFilters:
        return SearchFilters(
            title=self.title.text().strip(),
            language=self.language.currentData(),
            statuses=(self.status.currentData(),) if self.status.currentData() else (),
            demographics=(self.demographic.currentData(),) if self.demographic.currentData() else (),
            tag_ids=self.tag_ids,
            content_ratings=tuple(key for key, box in self.ratings.items() if box.isChecked()),
        )

    # ---------- busca ----------

    def ensure_started(self):
        """A primeira busca (os mais seguidos) só acontece quando a tela é aberta."""
        if not self.started:
            self.search()

    def search(self):
        self.started = True
        self.search_timer.stop()
        self.generation += 1
        self.service.covers.cancel_all()
        self.grid.clear()
        self.items.clear()
        self.last_page = None
        self.results.setCurrentWidget(self.grid)
        if not any(box.isChecked() for box in self.ratings.values()):
            self._show_message("Nenhuma classificação marcada", "Marque ao menos uma classificação de conteúdo.", None)
            return
        self._load(0)

    def load_more(self):
        if self.loading:
            return
        if self.last_page is None:
            self.search()  # a primeira página falhou: tenta de novo do começo
        elif self.last_page.has_more:
            self._load(self.last_page.offset + len(self.last_page.items))

    def _scrolled(self, value: int):
        # Rolagem infinita: carrega a próxima página perto do fim
        bar = self.grid.verticalScrollBar()
        if value >= bar.maximum() - 200 and self.last_page and self.last_page.has_more:
            self.load_more()

    def _load(self, offset: int):
        generation, filters = self.generation, self.filters()
        self._set_loading(True)
        self.service.api.run(
            lambda: self.service.mangadex.search(filters, offset, PAGE_SIZE),
            lambda page: self._loaded(generation, page),
            lambda message: self._failed(generation, message),
        )

    def _loaded(self, generation: int, page: ResultPage[Manga]):
        if generation != self.generation:
            return
        self._set_loading(False)
        self.last_page = page
        for manga in page.items:
            if manga.id not in self.items:
                self._add(manga)
        if not self.items:
            self._show_message(
                "Nenhum mangá encontrado",
                "Tente outro título ou afrouxe os filtros (idioma, situação, tags).",
                None,
            )
        self._update_footer()

    def _failed(self, generation: int, message: str):
        if generation != self.generation:
            return
        self._set_loading(False)
        if not self.items:
            self._show_message("Não foi possível buscar", message, "Tentar de novo")
        else:
            self.count.setText(message)
            self.more_button.setText("Tentar de novo")
            self.more_button.setVisible(True)

    def _add(self, manga: Manga):
        item = QListWidgetItem(manga.title)
        item.setData(Qt.UserRole, manga)
        item.setToolTip(manga.title + (f"\n{manga.year}" if manga.year else "") + f"\n{manga.status_name}")
        item.setData(BADGE_ROLE, ORIGIN_BADGES.get(manga.original_language, manga.original_language.upper()))
        self.grid.addItem(item)
        self.items[manga.id] = item
        if not manga.cover_file:
            item.setData(PLACEHOLDER_ROLE, "Sem capa")
            return
        generation = self.generation
        self.service.covers.run(
            lambda: self.service.mangadex.cover(manga),
            lambda data: self._set_cover(generation, manga.id, data),
            lambda message: self._set_cover(generation, manga.id, None),
        )

    def _set_cover(self, generation: int, manga_id: str, data: bytes | None):
        if generation != self.generation or manga_id not in self.items:
            return
        item = self.items[manga_id]
        pixmap = card_cover(data, self.devicePixelRatioF()) if data else None
        if pixmap is None or pixmap.isNull():
            item.setData(PLACEHOLDER_ROLE, "Sem capa")
        else:
            item.setData(Qt.DecorationRole, pixmap)

    def _show_message(self, title: str, text: str, button: str | None):
        self.message_title.setText(title)
        self.message_text.setText(text)
        self.message_button.setText(button or "")
        self.message_button.setVisible(bool(button))
        self.results.setCurrentWidget(self.message)
        self._update_footer()

    def _set_loading(self, loading: bool):
        self.loading = loading
        self.progress.setVisible(loading)
        self._update_footer()

    def _update_footer(self):
        page = self.last_page
        if self.loading:
            self.count.setText("Carregando…")
        elif page is not None and self.items:
            self.count.setText(f"{len(self.items)} de {page.total} mangás")
        else:
            self.count.setText("")
        self.more_button.setText("Carregar mais")
        self.more_button.setVisible(bool(page and page.has_more and self.items))
        self.more_button.setEnabled(not self.loading)

    # ---------- tags ----------

    def choose_tags(self):
        if self.tags is None:
            self.tags_button.setEnabled(False)
            self.tags_button.setText("Carregando tags…")
            self.service.api.run(self.service.mangadex.tags, self._tags_loaded, self._tags_failed)
            return
        dialog = TagsDialog(self.tags, set(self.tag_ids), self)
        if dialog.exec() == QDialog.Accepted and dialog.selected_ids() != self.tag_ids:
            self.tag_ids = dialog.selected_ids()
            self.tags_button.setText(f"Tags ({len(self.tag_ids)})" if self.tag_ids else "Tags")
            self.search()

    def _tags_loaded(self, tags: list[Tag]):
        self.tags = tags
        self.tags_button.setEnabled(True)
        self.tags_button.setText("Tags")
        self.choose_tags()

    def _tags_failed(self, message: str):
        self.tags_button.setEnabled(True)
        self.tags_button.setText("Tags")
        QMessageBox.warning(self, "Tags", f"Não foi possível carregar as tags.\n\n{message}")
