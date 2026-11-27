"""Links oficiais de leitura vindos da API GraphQL da AniList (https://docs.anilist.co).

O MangaDex informa o id do mangá na AniList (`links.al`) ou no MyAnimeList (`links.mal`);
com ele, a AniList devolve os `externalLinks`, onde ficam MANGA Plus, VIZ, K MANGA etc.
"""

from app.explore.cache import DiskCache
from app.explore.http import HttpClient, NotFoundError, RateLimiter
from app.explore.models import Manga, OfficialLink

API_URL = "https://graphql.anilist.co"
# A AniList permite 90 requisições por minuto (30 quando está sobrecarregada)
REQUESTS_PER_SECOND = 0.5
TTL_LINKS = 86400

QUERY = """
query ($id: Int, $idMal: Int) {
  Media(id: $id, idMal: $idMal, type: MANGA) {
    id
    siteUrl
    externalLinks { url site type language isDisabled }
  }
}
"""

LANGUAGE_NAMES = {
    "Portuguese": "português",
    "English": "inglês",
    "Japanese": "japonês",
    "Spanish": "espanhol",
    "French": "francês",
    "German": "alemão",
    "Italian": "italiano",
    "Korean": "coreano",
    "Chinese": "chinês",
    "Thai": "tailandês",
    "Indonesian": "indonésio",
    "Vietnamese": "vietnamita",
}
# Ordem dos botões: português, inglês e o original japonês antes dos outros idiomas
LANGUAGE_ORDER = {"Portuguese": 0, "English": 1, "Japanese": 2}


def parse_links(body: dict) -> list[OfficialLink]:
    """Só os links do tipo STREAMING (leitores oficiais); INFO e SOCIAL ficam de fora."""
    media = (body.get("data") or {}).get("Media") or {}
    links = []
    for link in media.get("externalLinks") or []:
        if link.get("type") != "STREAMING" or link.get("isDisabled") or not link.get("url"):
            continue
        site, language = link.get("site") or link["url"], link.get("language")
        if language:
            site = f"{site} ({LANGUAGE_NAMES.get(language, language)})"
        links.append((LANGUAGE_ORDER.get(language, len(LANGUAGE_ORDER)), OfficialLink(site, link["url"])))
    return [link for _, link in sorted(links, key=lambda pair: pair[0])]


def _int(value: str | None) -> int | None:
    try:
        return int(value) if value else None
    except ValueError:
        return None


class AniListClient:
    def __init__(self, http: HttpClient):
        self.http = http

    @classmethod
    def create(cls, cache: DiskCache | None) -> "AniListClient":
        return cls(HttpClient("AniList", RateLimiter(REQUESTS_PER_SECOND), cache))

    def cancel(self):
        self.http.cancelled.set()

    def official_links(self, manga: Manga) -> list[OfficialLink]:
        """Leitores oficiais do mangá na AniList; lista vazia se ele não estiver ligado a ela."""
        variables = {}
        if anilist_id := _int(manga.links.get("al")):
            variables["id"] = anilist_id
        elif mal_id := _int(manga.links.get("mal")):
            variables["idMal"] = mal_id
        else:
            return []
        try:
            body = self.http.post_json(API_URL, {"query": QUERY, "variables": variables}, ttl=TTL_LINKS)
        except NotFoundError:
            return []
        return parse_links(body)
