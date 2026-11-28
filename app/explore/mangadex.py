"""Cliente da API pública do MangaDex, usada só para catálogo e metadados.

O app não baixa nem exibe as páginas dos capítulos: a leitura é feita nos sites
oficiais. Documentação: https://api.mangadex.org/docs/
"""

import re
from datetime import datetime

from app.explore.cache import DiskCache
from app.explore.http import HttpClient, RateLimiter
from app.explore.models import (
    CONTENT_RATING_NAMES,
    Chapter,
    Manga,
    OfficialLink,
    ResultPage,
    SearchFilters,
    Tag,
    site_name,
)

API_URL = "https://api.mangadex.org"
# A API aceita no máximo ~5 requisições por segundo por IP
REQUESTS_PER_SECOND = 5
# offset + limit não pode passar disso nas listagens
MAX_WINDOW = 10_000

TTL_SEARCH = 30 * 60
TTL_MANGA = 6 * 3600
TTL_CHAPTERS = 3600
TTL_TAGS = 7 * 86400
TTL_COVER = 30 * 86400

MANGA_INCLUDES = [("includes[]", "cover_art"), ("includes[]", "author"), ("includes[]", "artist")]
TITLE_LANGUAGES = ("pt-br", "en", "ja-ro", "ja")
DESCRIPTION_LANGUAGES = ("pt-br", "en")

# Campos de `links` que levam a lojas ou leitores oficiais; o valor é a URL, menos no BOOK☆WALKER
STORE_LINKS = {
    "bw": "https://bookwalker.jp/{}",
    "amz": "{}",
    "ebj": "{}",
    "cdj": "{}",
}


def pick_language(texts: dict[str, str], preferred: tuple[str, ...]) -> str:
    for language in preferred:
        if texts.get(language):
            return texts[language]
    return next((text for text in texts.values() if text), "")


def clean_description(text: str) -> str:
    """Tira o Markdown das sinopses: links viram texto e a seção de links após '---' some."""
    text = re.split(r"\n\s*---+\s*(\n|$)", text.replace("\r\n", "\n"), maxsplit=1)[0]
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"(\*\*|__)(.+?)\1", r"\2", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def search_params(filters: SearchFilters, offset: int, limit: int) -> list[tuple[str, str]]:
    params = [("limit", str(limit)), ("offset", str(offset)), *MANGA_INCLUDES]
    if filters.title.strip():
        params += [("title", filters.title.strip()), ("order[relevance]", "desc")]
    else:
        params.append(("order[followedCount]", "desc"))
    if filters.language:
        params.append(("availableTranslatedLanguage[]", filters.language))
    params += [("status[]", status) for status in filters.statuses]
    params += [("publicationDemographic[]", demographic) for demographic in filters.demographics]
    params += [("includedTags[]", tag) for tag in filters.tag_ids]
    params += [("contentRating[]", rating) for rating in filters.content_ratings]
    return params


def parse_manga(data: dict) -> Manga:
    attributes = data.get("attributes") or {}
    title = pick_language(attributes.get("title") or {}, TITLE_LANGUAGES)

    alt_titles = []
    for entry in attributes.get("altTitles") or []:
        for text in entry.values():
            if text and text != title and text not in alt_titles:
                alt_titles.append(text)

    people = {"author": [], "artist": []}
    cover_file = ""
    for relation in data.get("relationships") or []:
        info = relation.get("attributes") or {}
        if relation.get("type") in people and info.get("name"):
            people[relation["type"]].append(info["name"])
        elif relation.get("type") == "cover_art":
            cover_file = info.get("fileName", "")

    tags = [
        pick_language((tag.get("attributes") or {}).get("name") or {}, ("en",))
        for tag in attributes.get("tags") or []
    ]
    return Manga(
        id=data["id"],
        title=title or "(sem título)",
        alt_titles=alt_titles,
        description=clean_description(pick_language(attributes.get("description") or {}, DESCRIPTION_LANGUAGES)),
        authors=people["author"],
        artists=people["artist"],
        tags=sorted(filter(None, tags)),
        status=attributes.get("status") or "",
        year=attributes.get("year"),
        demographic=attributes.get("publicationDemographic") or "",
        content_rating=attributes.get("contentRating") or "",
        original_language=attributes.get("originalLanguage") or "",
        cover_file=cover_file,
        links={key: str(value) for key, value in (attributes.get("links") or {}).items() if value},
        available_languages=[language for language in attributes.get("availableTranslatedLanguages") or [] if language],
    )


def parse_chapter(data: dict) -> Chapter:
    attributes = data.get("attributes") or {}
    published = attributes.get("publishAt") or attributes.get("readableAt")
    try:
        published_at = datetime.fromisoformat(published) if published else None
    except ValueError:
        published_at = None
    groups = [
        relation["attributes"]["name"]
        for relation in data.get("relationships") or []
        if relation.get("type") == "scanlation_group" and (relation.get("attributes") or {}).get("name")
    ]
    return Chapter(
        id=data["id"],
        number=attributes.get("chapter") or "",
        volume=attributes.get("volume") or "",
        title=attributes.get("title") or "",
        language=attributes.get("translatedLanguage") or "",
        published_at=published_at,
        groups=groups,
        external_url=attributes.get("externalUrl") or "",
    )


def official_links(manga: Manga) -> list[OfficialLink]:
    """Leitores e lojas oficiais listados no MangaDex."""
    links = []
    if url := manga.links.get("engtl"):
        links.append(OfficialLink(f"{site_name(url)} (inglês)", url))
    if url := manga.links.get("raw"):
        links.append(OfficialLink(f"{site_name(url)} (original)", url))
    for key, template in STORE_LINKS.items():
        if value := manga.links.get(key):
            url = template.format(value.removeprefix("/"))
            if url.startswith(("http://", "https://")):
                links.append(OfficialLink(site_name(url), url))
    return links


class MangaDexClient:
    def __init__(self, http: HttpClient, covers: HttpClient | None = None):
        self.http = http
        self.covers = covers or http

    @classmethod
    def create(cls, cache: DiskCache | None) -> "MangaDexClient":
        # As capas vêm de outro servidor (uploads.mangadex.org), com o próprio limite
        return cls(
            HttpClient("MangaDex", RateLimiter(REQUESTS_PER_SECOND), cache),
            HttpClient("MangaDex", RateLimiter(REQUESTS_PER_SECOND), cache),
        )

    def cancel(self):
        self.http.cancelled.set()
        self.covers.cancelled.set()

    def search(self, filters: SearchFilters, offset: int = 0, limit: int = 24) -> ResultPage[Manga]:
        limit = max(0, min(limit, MAX_WINDOW - offset))
        if limit == 0:
            return ResultPage([], offset, offset, 0)
        body = self.http.get_json(f"{API_URL}/manga", search_params(filters, offset, limit), ttl=TTL_SEARCH)
        mangas = [parse_manga(item) for item in body.get("data") or []]
        total = min(int(body.get("total") or 0), MAX_WINDOW)
        return ResultPage(mangas, total, int(body.get("offset") or offset), int(body.get("limit") or limit))

    def manga(self, manga_id: str) -> Manga:
        body = self.http.get_json(f"{API_URL}/manga/{manga_id}", MANGA_INCLUDES, ttl=TTL_MANGA)
        return parse_manga(body["data"])

    def chapters(self, manga_id: str, language: str = "pt-br", offset: int = 0, limit: int = 50) -> ResultPage[Chapter]:
        params = [
            ("translatedLanguage[]", language),
            ("order[volume]", "desc"),
            ("order[chapter]", "desc"),
            ("limit", str(limit)),
            ("offset", str(offset)),
            ("includes[]", "scanlation_group"),
            # O mangá já foi escolhido; sem isso a API esconde capítulos de algumas classificações
            *(("contentRating[]", rating) for rating in CONTENT_RATING_NAMES),
        ]
        body = self.http.get_json(f"{API_URL}/manga/{manga_id}/feed", params, ttl=TTL_CHAPTERS)
        chapters = [parse_chapter(item) for item in body.get("data") or []]
        return ResultPage(chapters, int(body.get("total") or 0), offset, limit)

    def tags(self) -> list[Tag]:
        body = self.http.get_json(f"{API_URL}/manga/tag", ttl=TTL_TAGS)
        tags = [
            Tag(item["id"], pick_language(item["attributes"]["name"], ("en",)), item["attributes"].get("group", ""))
            for item in body.get("data") or []
        ]
        return sorted(tags, key=lambda tag: (tag.group, tag.name.casefold()))

    def cover(self, manga: Manga, size: int | None = 256) -> bytes | None:
        return self.cover_from_url(manga.cover_url(size))

    def cover_from_url(self, url: str) -> bytes | None:
        return self.covers.get(url, ttl=TTL_COVER) if url else None
