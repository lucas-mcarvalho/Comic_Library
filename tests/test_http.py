import json
import tempfile
import unittest
import urllib.error
import urllib.request

from app.explore.cache import DiskCache
from app.explore.http import (
    USER_AGENT,
    ApiError,
    HttpClient,
    NetworkError,
    NotFoundError,
    RateLimiter,
    RateLimitError,
    Response,
    retry_after,
)


class FakeTransport:
    """Devolve as respostas da fila, na ordem, e guarda as requisições recebidas."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests: list[urllib.request.Request] = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def ok(payload) -> Response:
    return Response(200, {}, json.dumps(payload).encode())


class RateLimiterTest(unittest.TestCase):
    def test_spaces_requests_to_five_per_second(self):
        limiter = RateLimiter(5, clock=lambda: 10.0)
        delays = [limiter.reserve() for _ in range(6)]
        self.assertEqual([round(delay, 3) for delay in delays], [0.0, 0.2, 0.4, 0.6, 0.8, 1.0])

    def test_no_wait_when_requests_are_already_spaced(self):
        now = [0.0]
        limiter = RateLimiter(5, clock=lambda: now[0])
        self.assertEqual(limiter.reserve(), 0)
        now[0] = 1.0
        self.assertEqual(limiter.reserve(), 0)

    def test_pause_delays_the_next_request(self):
        limiter = RateLimiter(5, clock=lambda: 0.0)
        limiter.pause(3)
        self.assertEqual(limiter.reserve(), 3)


class RetryAfterTest(unittest.TestCase):
    def test_retry_after_seconds(self):
        self.assertEqual(retry_after({"Retry-After": "7"}, default=1), 7)

    def test_mangadex_header_is_a_timestamp(self):
        headers = {"X-RateLimit-Retry-After": "1010"}
        self.assertEqual(retry_after(headers, default=1, now=1000), 10)

    def test_default_without_headers(self):
        self.assertEqual(retry_after({}, default=4), 4)


class HttpClientTest(unittest.TestCase):
    def setUp(self):
        self.sleeps: list[float] = []
        self.folder = tempfile.TemporaryDirectory()
        self.cache = DiskCache(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def client(self, transport, **options) -> HttpClient:
        return HttpClient("MangaDex", transport=transport, sleep=self.sleeps.append, **options)

    def test_sends_user_agent_and_query(self):
        transport = FakeTransport(ok({"result": "ok"}))
        self.client(transport).get_json("https://api.mangadex.org/manga", [("title", "one piece"), ("includes[]", "author")])
        request = transport.requests[0]
        self.assertEqual(request.get_header("User-agent"), USER_AGENT)
        self.assertIn("Comic_Library/", USER_AGENT)
        self.assertEqual(request.full_url, "https://api.mangadex.org/manga?title=one+piece&includes%5B%5D=author")

    def test_429_waits_and_retries(self):
        transport = FakeTransport(Response(429, {"Retry-After": "2"}, b""), ok({"result": "ok"}))
        self.assertEqual(self.client(transport).get_json("https://x"), {"result": "ok"})
        self.assertEqual(len(transport.requests), 2)
        self.assertEqual(self.sleeps, [2.0])

    def test_429_pauses_the_shared_limiter(self):
        limiter = RateLimiter(5, clock=lambda: 0.0)
        transport = FakeTransport(Response(429, {"Retry-After": "3"}, b""), ok({}))
        self.client(transport, limiter=limiter).get_json("https://x")
        # primeira requisição sem espera; a segunda espera os 3 s pedidos pelo servidor
        self.assertEqual(self.sleeps, [3.0])

    def test_429_gives_up_after_the_retries(self):
        transport = FakeTransport(*[Response(429, {"Retry-After": "1"}, b"")] * 3)
        with self.assertRaises(RateLimitError):
            self.client(transport, max_retries=2).get_json("https://x")
        self.assertEqual(len(transport.requests), 3)

    def test_429_with_long_wait_fails_right_away(self):
        transport = FakeTransport(Response(429, {"Retry-After": "600"}, b""))
        with self.assertRaises(RateLimitError) as context:
            self.client(transport).get_json("https://x")
        self.assertIn("10 min", str(context.exception))
        self.assertEqual(self.sleeps, [])

    def test_server_error_is_retried(self):
        transport = FakeTransport(Response(503, {}, b""), ok({"a": 1}))
        self.assertEqual(self.client(transport).get_json("https://x"), {"a": 1})
        self.assertEqual(self.sleeps, [1.0])

    def test_404_and_other_errors(self):
        with self.assertRaises(NotFoundError):
            self.client(FakeTransport(Response(404, {}, b""))).get("https://x")
        with self.assertRaises(ApiError) as context:
            self.client(FakeTransport(Response(400, {}, b""))).get("https://x")
        self.assertEqual(context.exception.status, 400)
        self.assertIn("erro 400", str(context.exception))

    def test_invalid_json(self):
        with self.assertRaises(ApiError):
            self.client(FakeTransport(Response(200, {}, b"<html>"))).get_json("https://x")

    def test_cached_response_skips_the_network(self):
        transport = FakeTransport(ok({"n": 1}))
        client = self.client(transport, cache=self.cache)
        self.assertEqual(client.get_json("https://x", ttl=60), {"n": 1})
        self.assertEqual(client.get_json("https://x", ttl=60), {"n": 1})
        self.assertEqual(len(transport.requests), 1)

    def test_without_ttl_nothing_is_cached(self):
        transport = FakeTransport(ok({"n": 1}), ok({"n": 2}))
        client = self.client(transport, cache=self.cache)
        client.get_json("https://x")
        self.assertEqual(client.get_json("https://x"), {"n": 2})

    def test_stale_cache_is_used_when_offline(self):
        self.cache.set("GET https://x ", b'{"n": 1}')
        transport = FakeTransport(NetworkError("sem internet"))
        client = self.client(transport, cache=DiskCache(self.folder.name, clock=lambda: 10**12))
        self.assertEqual(client.get_json("https://x", ttl=60), {"n": 1})

    def test_offline_without_cache_raises(self):
        with self.assertRaises(NetworkError):
            self.client(FakeTransport(OSError("sem rede"))).get("https://x")

    def test_connection_reset_suggests_a_block(self):
        error = urllib.error.URLError(ConnectionResetError(104, "Connection reset by peer"))
        with self.assertRaises(NetworkError) as context:
            self.client(FakeTransport(error)).get("https://x")
        self.assertIn("bloqueando o MangaDex", str(context.exception))

    def test_timeout_message(self):
        with self.assertRaises(NetworkError) as context:
            self.client(FakeTransport(TimeoutError())).get("https://x")
        self.assertIn("demorou demais", str(context.exception))

    def test_post_json_body(self):
        transport = FakeTransport(ok({"data": {}}))
        self.client(transport).post_json("https://graphql.anilist.co", {"query": "q", "variables": {"id": 1}})
        request = transport.requests[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(json.loads(request.data), {"query": "q", "variables": {"id": 1}})
        self.assertEqual(request.get_header("Content-type"), "application/json")


if __name__ == "__main__":
    unittest.main()
