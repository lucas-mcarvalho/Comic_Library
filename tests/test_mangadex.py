import json
import unittest
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

from app.explore.http import HttpClient, Response
from app.explore.mangadex import MangaDexClient, clean_description, official_links, parse_manga, search_params
from app.explore.models import OfficialLink, SearchFilters, merge_links, site_name
from tests.test_http import FakeTransport

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> Response:
    return Response(200, {}, (FIXTURES / name).read_bytes())


def query(request) -> list[tuple[str, str]]:
    return urllib.parse.parse_qsl(urllib.parse.urlsplit(request.full_url).query)


class SearchParamsTest(unittest.TestCase):
    def test_default_filters(self):
        params = search_params(SearchFilters(title=" one piece "), offset=24, limit=24)
        self.assertIn(("title", "one piece"), params)
        self.assertIn(("order[relevance]", "desc"), params)
        self.assertIn(("availableTranslatedLanguage[]", "pt-br"), params)
        self.assertIn(("offset", "24"), params)
        for include in ("cover_art", "author", "artist"):
            self.assertIn(("includes[]", include), params)
        ratings = [value for key, value in params if key == "contentRating[]"]
        self.assertEqual(ratings, ["safe", "suggestive"])

    def test_without_title_orders_by_popularity(self):
        params = search_params(SearchFilters(), 0, 24)
        self.assertIn(("order[followedCount]", "desc"), params)
        self.assertNotIn("title", dict(params))

    def test_all_filters(self):
        filters = SearchFilters(
            language="",
            statuses=("ongoing", "hiatus"),
            demographics=("seinen",),
            tag_ids=("t1", "t2"),
            content_ratings=("safe", "erotica"),
        )
        params = search_params(filters, 0, 10)
        self.assertNotIn("availableTranslatedLanguage[]", dict(params))
        self.assertEqual([v for k, v in params if k == "status[]"], ["ongoing", "hiatus"])
        self.assertEqual([v for k, v in params if k == "publicationDemographic[]"], ["seinen"])
        self.assertEqual([v for k, v in params if k == "includedTags[]"], ["t1", "t2"])
        self.assertEqual([v for k, v in params if k == "contentRating[]"], ["safe", "erotica"])


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((FIXTURES / "mangadex_search.json").read_text())["data"]

    def test_full_manga(self):
        manga = parse_manga(self.data[0])
        self.assertEqual(manga.title, "One Piece")
        self.assertEqual(manga.alt_titles, ["ワンピース", "Wan Pīsu"])
        self.assertEqual(manga.authors, ["Oda Eiichiro"])
        self.assertEqual(manga.artists, ["Oda Eiichiro"])
        self.assertEqual(manga.tags, ["Action", "Adventure"])
        self.assertEqual((manga.status_name, manga.year, manga.demographic_name), ("Em andamento", 1997, "Shōnen"))
        self.assertEqual(manga.available_languages, ["pt-br", "en"])
        self.assertEqual(
            manga.cover_url(256),
            "https://uploads.mangadex.org/covers/a1c7c817-4e59-43b7-9365-09675a149a6f/capa.jpg.256.jpg",
        )
        self.assertEqual(manga.cover_url(None), "https://uploads.mangadex.org/covers/a1c7c817-4e59-43b7-9365-09675a149a6f/capa.jpg")

    def test_description_prefers_portuguese_and_drops_markdown(self):
        manga = parse_manga(self.data[0])
        self.assertEqual(manga.description, "Gol D. Roger era conhecido como o Rei dos Piratas.\n\nVeja também a Wiki.")

    def test_description_falls_back_to_english(self):
        self.data[0]["attributes"]["description"].pop("pt-br")
        self.assertEqual(parse_manga(self.data[0]).description, "Gol D. Roger was known as the Pirate King.")

    def test_sparse_manga(self):
        manga = parse_manga(self.data[1])
        self.assertEqual(manga.title, "Shingeki no Kyojin")
        self.assertEqual((manga.description, manga.cover_url(), manga.links, manga.year), ("", "", {}, None))

    def test_clean_description_without_links_section(self):
        self.assertEqual(clean_description("Texto __forte__.\n\n\n\nFim"), "Texto forte.\n\nFim")


class OfficialLinksTest(unittest.TestCase):
    def test_links_from_mangadex(self):
        manga = parse_manga(json.loads((FIXTURES / "mangadex_search.json").read_text())["data"][0])
        self.assertEqual(
            official_links(manga),
            [
                OfficialLink("MANGA Plus (inglês)", "https://mangaplus.shueisha.co.jp/titles/100020"),
                OfficialLink("Shōnen Jump+ (original)", "https://shonenjumpplus.com/episode/10833497643049553376"),
                OfficialLink("BOOK☆WALKER", "https://bookwalker.jp/series/12345"),
                OfficialLink("Amazon Japão", "https://www.amazon.co.jp/dp/4088725093"),
            ],
        )

    def test_ignores_values_that_are_not_urls(self):
        manga = parse_manga(json.loads((FIXTURES / "mangadex_search.json").read_text())["data"][1])
        manga.links = {"amz": "não é url", "mu": "abc"}
        self.assertEqual(official_links(manga), [])

    def test_site_name(self):
        self.assertEqual(site_name("https://www.viz.com/shonenjump/chapters/one-piece"), "VIZ")
        self.assertEqual(site_name("https://jumpg-webapi.mangaplus.shueisha.co.jp/x"), "MANGA Plus")
        self.assertEqual(site_name("https://exemplo.com.br/manga"), "exemplo.com.br")

    def test_merge_links_removes_duplicates(self):
        a = [OfficialLink("MANGA Plus (inglês)", "https://mangaplus.shueisha.co.jp/titles/100020")]
        b = [
            OfficialLink("MANGA Plus", "http://www.mangaplus.shueisha.co.jp/titles/100020/"),
            OfficialLink("VIZ", "https://www.viz.com/x"),
        ]
        self.assertEqual([link.site for link in merge_links(a, b)], ["MANGA Plus (inglês)", "VIZ"])


class ClientTest(unittest.TestCase):
    def client(self, transport) -> MangaDexClient:
        return MangaDexClient(HttpClient("MangaDex", transport=transport, sleep=lambda seconds: None))

    def test_search(self):
        transport = FakeTransport(fixture("mangadex_search.json"))
        page = self.client(transport).search(SearchFilters(title="one piece"))
        self.assertEqual([manga.title for manga in page.items], ["One Piece", "Shingeki no Kyojin"])
        self.assertEqual((page.total, page.has_more), (2, False))
        url = urllib.parse.urlsplit(transport.requests[0].full_url)
        self.assertEqual(f"{url.scheme}://{url.netloc}{url.path}", "https://api.mangadex.org/manga")

    def test_search_respects_the_result_window(self):
        transport = FakeTransport(fixture("mangadex_search.json"))
        client = self.client(transport)
        client.search(SearchFilters(), offset=9990, limit=24)
        self.assertIn(("limit", "10"), query(transport.requests[0]))
        page = client.search(SearchFilters(), offset=10_000)
        self.assertEqual((page.items, page.has_more), ([], False))
        self.assertEqual(len(transport.requests), 1)

    def test_manga(self):
        single = json.loads((FIXTURES / "mangadex_search.json").read_text())["data"][0]
        transport = FakeTransport(Response(200, {}, json.dumps({"result": "ok", "data": single}).encode()))
        manga = self.client(transport).manga(single["id"])
        self.assertEqual(manga.title, "One Piece")
        self.assertTrue(transport.requests[0].full_url.startswith(f"https://api.mangadex.org/manga/{single['id']}?"))

    def test_chapters(self):
        transport = FakeTransport(fixture("mangadex_feed.json"))
        page = self.client(transport).chapters("m1", offset=0, limit=2)
        params = query(transport.requests[0])
        self.assertIn(("translatedLanguage[]", "pt-br"), params)
        self.assertIn(("includes[]", "scanlation_group"), params)
        self.assertTrue(page.has_more)

        first, second = page.items
        self.assertEqual(first.label, "Vol. 1, Cap. 2 — O primeiro passo")
        self.assertEqual(first.groups, ["Grupo Exemplo"])
        self.assertEqual(first.published_at, datetime(2024, 3, 12, 10, tzinfo=timezone.utc))
        self.assertEqual((second.label, second.published_at), ("Cap. 1", None))
        self.assertEqual(second.external_url, "https://mangaplus.shueisha.co.jp/viewer/1000486")

    def test_tags(self):
        body = {
            "data": [
                {"id": "2", "attributes": {"name": {"en": "Romance"}, "group": "genre"}},
                {"id": "1", "attributes": {"name": {"en": "Action"}, "group": "genre"}},
                {"id": "3", "attributes": {"name": {"en": "Isekai"}, "group": "theme"}},
            ]
        }
        transport = FakeTransport(Response(200, {}, json.dumps(body).encode()))
        tags = self.client(transport).tags()
        self.assertEqual([tag.name for tag in tags], ["Action", "Romance", "Isekai"])

    def test_cover(self):
        manga = parse_manga(json.loads((FIXTURES / "mangadex_search.json").read_text())["data"][0])
        transport = FakeTransport(Response(200, {}, b"\xff\xd8\xffjpeg"))
        self.assertEqual(self.client(transport).cover(manga, 512), b"\xff\xd8\xffjpeg")
        self.assertTrue(transport.requests[0].full_url.endswith("/capa.jpg.512.jpg"))


if __name__ == "__main__":
    unittest.main()
