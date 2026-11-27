"""Área "Explorar mangás": junta a busca, a tela do mangá e a Minha lista."""

from PySide6.QtWidgets import QStackedWidget

from app.database.database import Library
from app.ui.explore.manga_page import MangaPage
from app.ui.explore.my_list_page import MyListPage
from app.ui.explore.search_page import SearchPage
from app.ui.explore.tasks import ExploreService


class ExploreView(QStackedWidget):
    def __init__(self, library: Library, parent=None):
        super().__init__(parent)
        self.service = ExploreService(self)
        self.search_page = SearchPage(self.service)
        self.my_list_page = MyListPage(self.service, library)
        self.manga_page = MangaPage(self.service, library)
        for page in (self.search_page, self.my_list_page, self.manga_page):
            self.addWidget(page)

        # Página para onde o "← Voltar" da tela do mangá leva
        self.origin = self.search_page
        self.search_page.manga_selected.connect(lambda manga: self._open(self.search_page, manga))
        self.my_list_page.entry_selected.connect(lambda entry: self._open(self.my_list_page, entry))
        self.manga_page.back_requested.connect(lambda: self._show(self.origin))
        self.manga_page.list_changed.connect(self.my_list_page.refresh)

    @property
    def explore_requested(self):
        """Sinal do botão "Explorar mangás" da Minha lista vazia."""
        return self.my_list_page.explore_requested

    def show_search(self):
        self.search_page.ensure_started()
        self._show(self.search_page)

    def show_my_list(self):
        self.my_list_page.refresh()
        self._show(self.my_list_page)

    def _show(self, page):
        self.setCurrentWidget(page)
        page.setFocus()

    def _open(self, origin, manga_or_entry):
        self.origin = origin
        self.manga_page.set_back_text("Explorar" if origin is self.search_page else "Minha lista")
        if origin is self.search_page:
            self.manga_page.show_manga(manga_or_entry)
        else:
            self.manga_page.show_entry(manga_or_entry)
        self._show(self.manga_page)

    def shutdown(self):
        self.service.shutdown()
