"""Modelos do Explorar: mangá, capítulo, tag, filtros de busca e links oficiais."""

from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlsplit

COVERS_URL = "https://uploads.mangadex.org/covers"
SITE_URL = "https://mangadex.org"

STATUS_NAMES = {
    "ongoing": "Em andamento",
    "completed": "Concluído",
    "hiatus": "Em hiato",
    "cancelled": "Cancelado",
}
DEMOGRAPHIC_NAMES = {
    "shounen": "Shōnen",
    "shoujo": "Shōjo",
    "seinen": "Seinen",
    "josei": "Josei",
    "none": "Nenhuma",
}
CONTENT_RATING_NAMES = {
    "safe": "Livre",
    "suggestive": "Sugestivo",
    "erotica": "Erótico",
    "pornographic": "Pornográfico",
}
DEFAULT_CONTENT_RATINGS = ("safe", "suggestive")
LANGUAGE_NAMES = {
    "pt-br": "Português (Brasil)",
    "pt": "Português (Portugal)",
    "en": "Inglês",
    "es-la": "Espanhol (América Latina)",
    "es": "Espanhol",
    "ja": "Japonês",
}


@dataclass(frozen=True)
class Tag:
    id: str
    name: str
    group: str  # "genre", "theme", "format" ou "content"


@dataclass(frozen=True)
class OfficialLink:
    site: str  # nome para o botão "Ler oficialmente em …"
    url: str


@dataclass
class Manga:
    id: str
    title: str
    alt_titles: list[str] = field(default_factory=list)
    description: str = ""
    authors: list[str] = field(default_factory=list)
    artists: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    status: str = ""
    year: int | None = None
    demographic: str = ""
    content_rating: str = ""
    original_language: str = ""
    cover_file: str = ""
    # Campo `links` do MangaDex: ids e URLs em outros sites (al = AniList, mal = MyAnimeList, engtl = tradução oficial…)
    links: dict[str, str] = field(default_factory=dict)
    available_languages: list[str] = field(default_factory=list)

    def cover_url(self, size: int | None = 256) -> str:
        """Capa no servidor do MangaDex; `size` 256 ou 512 pede a miniatura em vez do original."""
        if not self.cover_file:
            return ""
        url = f"{COVERS_URL}/{self.id}/{self.cover_file}"
        return f"{url}.{size}.jpg" if size else url

    @property
    def site_url(self) -> str:
        return f"{SITE_URL}/title/{self.id}"

    @property
    def status_name(self) -> str:
        return STATUS_NAMES.get(self.status, self.status)

    @property
    def demographic_name(self) -> str:
        return DEMOGRAPHIC_NAMES.get(self.demographic, self.demographic) if self.demographic else ""


@dataclass
class Chapter:
    id: str
    number: str  # pode ser "10.5" ou vazio (oneshot)
    volume: str
    title: str
    language: str
    published_at: datetime | None
    groups: list[str] = field(default_factory=list)
    # Capítulos publicados oficialmente fora do MangaDex (MANGA Plus, por exemplo) trazem o link
    external_url: str = ""

    @property
    def label(self) -> str:
        if self.number:
            label = f"Cap. {self.number}"
        else:
            label = "Oneshot"
        if self.volume:
            label = f"Vol. {self.volume}, {label}"
        return f"{label} — {self.title}" if self.title else label


@dataclass
class ResultPage[T]:
    items: list[T]
    total: int
    offset: int
    limit: int

    @property
    def has_more(self) -> bool:
        return self.offset + len(self.items) < self.total


@dataclass
class SearchFilters:
    title: str = ""
    language: str = "pt-br"  # idioma com capítulos disponíveis; vazio = qualquer um
    statuses: tuple[str, ...] = ()
    demographics: tuple[str, ...] = ()
    tag_ids: tuple[str, ...] = ()
    content_ratings: tuple[str, ...] = DEFAULT_CONTENT_RATINGS


# Nomes conhecidos para os botões; os outros sites aparecem pelo domínio
SITE_NAMES = {
    "mangaplus.shueisha.co.jp": "MANGA Plus",
    "viz.com": "VIZ",
    "kmanga.kodansha.com": "K MANGA",
    "kodansha.us": "Kodansha",
    "shonenjumpplus.com": "Shōnen Jump+",
    "comic-walker.com": "ComicWalker",
    "comic-days.com": "Comic Days",
    "magazine.jp": "Magazine Pocket",
    "pocket.shonenmagazine.com": "Magazine Pocket",
    "yanmaga.jp": "Yanmaga",
    "webtoons.com": "WEBTOON",
    "tappytoon.com": "Tappytoon",
    "tapas.io": "Tapas",
    "inkr.com": "INKR",
    "comikey.com": "Comikey",
    "azuki.co": "Azuki",
    "mangaup.net": "MangaUP!",
    "yenpress.com": "Yen Press",
    "sevenseasentertainment.com": "Seven Seas",
    "bookwalker.jp": "BOOK☆WALKER",
    "global.bookwalker.jp": "BOOK☆WALKER Global",
    "ebookjapan.yahoo.co.jp": "ebookjapan",
    "amazon.com": "Amazon",
    "amazon.co.jp": "Amazon Japão",
    "amazon.com.br": "Amazon Brasil",
    "cdjapan.co.jp": "CDJapan",
    "panini.com.br": "Panini",
    "lojapanini.com.br": "Panini",
}


def site_name(url: str) -> str:
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    if host in SITE_NAMES:
        return SITE_NAMES[host]
    # Subdomínios: "jumpg-webapi.mangaplus.shueisha.co.jp" → MANGA Plus
    for known, name in SITE_NAMES.items():
        if host.endswith("." + known):
            return name
    return host or url


def merge_links(*groups: list[OfficialLink]) -> list[OfficialLink]:
    """Junta os links de várias fontes, sem repetir a mesma página."""
    seen, merged = set(), []
    for links in groups:
        for link in links:
            key = link.url.lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").rstrip("/")
            if key not in seen:
                seen.add(key)
                merged.append(link)
    return merged
