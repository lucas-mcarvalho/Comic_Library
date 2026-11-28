import json
import unittest

from app.explore.anilist import AniListClient
from app.explore.http import HttpClient, Response
from app.explore.models import Manga, OfficialLink
from tests.test_http import FakeTransport

BODY = {
    "data": {
        "Media": {
            "id": 30013,
            "siteUrl": "https://anilist.co/manga/30013",
            "externalLinks": [
                {"url": "https://www.viz.com/one-piece", "site": "VIZ", "type": "STREAMING", "language": "English", "isDisabled": False},
                {"url": "https://twitter.com/x", "site": "Twitter", "type": "SOCIAL", "language": None, "isDisabled": False},
                {"url": "https://old.example.com", "site": "Antigo", "type": "STREAMING", "language": None, "isDisabled": True},
                {"url": "https://mangaplus.shueisha.co.jp/titles/100020", "site": "MANGA Plus", "type": "STREAMING", "language": "Portuguese", "isDisabled": False},
                {"url": "https://example.com/info", "site": "Site oficial", "type": "INFO", "language": "Japanese", "isDisabled": False},
            ],
        }
    }
}


class AniListTest(unittest.TestCase):
    def client(self, transport) -> AniListClient:
        return AniListClient(HttpClient("AniList", transport=transport, sleep=lambda seconds: None))

    def test_streaming_links_portuguese_first(self):
        transport = FakeTransport(Response(200, {}, json.dumps(BODY).encode()))
        links = self.client(transport).official_links(Manga("m", "One Piece", links={"al": "30013"}))
        self.assertEqual(
            links,
            [
                OfficialLink("MANGA Plus (português)", "https://mangaplus.shueisha.co.jp/titles/100020"),
                OfficialLink("VIZ (inglês)", "https://www.viz.com/one-piece"),
            ],
        )
        payload = json.loads(transport.requests[0].data)
        self.assertEqual(payload["variables"], {"id": 30013})
        self.assertIn("externalLinks", payload["query"])
        self.assertEqual(transport.requests[0].full_url, "https://graphql.anilist.co")

    def test_uses_myanimelist_id_when_there_is_no_anilist_id(self):
        transport = FakeTransport(Response(200, {}, json.dumps(BODY).encode()))
        self.client(transport).official_links(Manga("m", "x", links={"mal": "13"}))
        self.assertEqual(json.loads(transport.requests[0].data)["variables"], {"idMal": 13})

    def test_without_ids_does_not_call_the_api(self):
        transport = FakeTransport()
        self.assertEqual(self.client(transport).official_links(Manga("m", "x", links={"al": "abc"})), [])
        self.assertEqual(transport.requests, [])

    def test_not_found(self):
        body = {"data": {"Media": None}, "errors": [{"message": "Not Found.", "status": 404}]}
        transport = FakeTransport(Response(404, {}, json.dumps(body).encode()))
        self.assertEqual(self.client(transport).official_links(Manga("m", "x", links={"al": "1"})), [])


if __name__ == "__main__":
    unittest.main()
