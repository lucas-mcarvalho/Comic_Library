"""Minha lista: mangás salvos como Lendo, Quero ler, Concluído ou Abandonado (guardados no SQLite)."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QListWidgetItem, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from app.database.database import LIST_STATUSES, Library, MangaListEntry
from app.ui.cards import BADGE_ROLE, LEFT_BADGE_ROLE, PLACEHOLDER_ROLE, card_cover, cover_grid
from app.ui.explore.search_page import message_page
from app.ui.explore.tasks import ExploreService


class MyListPage(QWidget):
    entry_selected = Signal(object)  # MangaListEntry
    explore_requested = Signal()

    def __init__(self, service: ExploreService, library: Library):
        super().__init__()
        self.service = service
        self.library = library
        self.status = ""  # filtro atual; vazio = todos
        self.generation = 0
        self.items: dict[str, QListWidgetItem] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 12)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(0)
        title = QLabel("Minha lista")
        title.setObjectName("heading")
        header.addWidget(title)
        header.addSpacing(20)
        group = QButtonGroup(self)
        options = {"": "Todos", **LIST_STATUSES}
        for position, (key, name) in enumerate(options.items()):
            button = QPushButton(name)
            button.setObjectName("segment")
            button.setProperty("position", "left" if position == 0 else "right" if position == len(options) - 1 else "middle")
            button.setCheckable(True)
            button.setChecked(key == self.status)
            button.clicked.connect(lambda checked=False, key=key: self.set_filter(key))
            group.addButton(button)
            header.addWidget(button)
        header.addStretch()
        self.count = QLabel()
        self.count.setObjectName("muted")
        header.addWidget(self.count)
        layout.addLayout(header)

        self.grid = cover_grid()
        self.grid.itemClicked.connect(lambda item: self.entry_selected.emit(item.data(Qt.UserRole)))
        self.grid.itemActivated.connect(lambda item: self.entry_selected.emit(item.data(Qt.UserRole)))
        self.empty, self.empty_title, self.empty_text, explore_button = message_page("Sua lista está vazia")
        explore_button.setText("Explorar mangás")
        explore_button.setObjectName("primary")
        explore_button.clicked.connect(self.explore_requested)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.grid)
        self.stack.addWidget(self.empty)
        layout.addWidget(self.stack, 1)

    def set_filter(self, status: str):
        self.status = status
        self.refresh()

    def refresh(self):
        self.generation += 1
        self.grid.clear()
        self.items.clear()
        entries = self.library.manga_list(self.status or None)
        for entry in entries:
            self._add(entry)

        total = len(self.library.manga_list()) if self.status else len(entries)
        self.count.setText(f"{len(entries)} de {total} mangás" if self.status else f"{total} mangás")
        if entries:
            self.stack.setCurrentWidget(self.grid)
        else:
            if self.status:
                self.empty_title.setText(f"Nada em “{LIST_STATUSES[self.status]}”")
            else:
                self.empty_title.setText("Sua lista está vazia")
            self.empty_text.setText("Abra um mangá no Explorar e escolha uma situação em “Minha lista”.")
            self.stack.setCurrentWidget(self.empty)

    def _add(self, entry: MangaListEntry):
        item = QListWidgetItem(entry.title)
        item.setData(Qt.UserRole, entry)
        item.setData(BADGE_ROLE, entry.status_name)
        if entry.last_chapter:
            item.setData(LEFT_BADGE_ROLE, f"Cap. {entry.last_chapter}")
        item.setToolTip(f"{entry.title}\n{entry.status_name}" + (f" · cap. {entry.last_chapter}" if entry.last_chapter else ""))
        self.grid.addItem(item)
        self.items[entry.manga_id] = item
        if not entry.cover_url:
            item.setData(PLACEHOLDER_ROLE, "Sem capa")
            return
        generation = self.generation
        self.service.covers.run(
            lambda: self.service.mangadex.cover_from_url(entry.cover_url),
            lambda data: self._set_cover(generation, entry.manga_id, data),
            lambda message: self._set_cover(generation, entry.manga_id, None),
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
