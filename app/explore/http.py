"""Acesso HTTP das APIs do Explorar: User-Agent, limite de requisições, novas tentativas e cache.

Roda sempre em threads de trabalho, nunca na thread da interface. O transporte é
injetável para os testes simularem respostas sem usar a rede.
"""

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from app.explore.cache import DiskCache

USER_AGENT = "Comic_Library/0.1 (+https://github.com/lucas-mcarvalho/Comic_Library)"
TIMEOUT = 20
# Esperas maiores que isso num HTTP 429 viram erro em vez de deixar a tela carregando
MAX_RETRY_WAIT = 60
RETRYABLE_STATUS = {500, 502, 503, 504}


class ExploreError(Exception):
    """Erro com uma mensagem pronta para mostrar ao usuário."""


class NetworkError(ExploreError):
    pass


class NotFoundError(ExploreError):
    pass


class ApiError(ExploreError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class RateLimitError(ExploreError):
    def __init__(self, message: str, retry_after: float):
        super().__init__(message)
        self.retry_after = retry_after


class Cancelled(ExploreError):
    """O app está fechando ou a tela não precisa mais do resultado."""


@dataclass
class Response:
    status: int
    headers: Mapping[str, str]
    body: bytes


Transport = Callable[[urllib.request.Request, float], Response]


def urllib_transport(request: urllib.request.Request, timeout: float) -> Response:
    """Faz a requisição; falhas de conexão sobem como URLError/OSError para o HttpClient explicar."""
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return Response(response.status, dict(response.headers.items()), response.read())
    except urllib.error.HTTPError as error:
        return Response(error.code, dict(error.headers.items()), error.read())


def connection_message(service: str, error: Exception) -> str:
    """Explica a falha de conexão sem culpar a internet quando ela está funcionando."""
    reason = getattr(error, "reason", error)
    if isinstance(reason, ConnectionResetError):
        # Conexão aberta e derrubada no início do TLS: típico de rede ou provedor bloqueando o site
        return (
            f"A conexão com o {service} foi interrompida. Se outros sites abrem normalmente, "
            f"sua rede ou provedor pode estar bloqueando o {service}; tente outra rede ou uma VPN."
        )
    if isinstance(reason, TimeoutError):
        return f"O {service} demorou demais para responder. Tente de novo daqui a pouco."
    return f"Não foi possível conectar ao {service}. Verifique a internet."


def retry_after(headers: Mapping[str, str], default: float, now: float | None = None) -> float:
    """Segundos de espera pedidos num HTTP 429.

    Retry-After traz segundos; o MangaDex manda X-RateLimit-Retry-After com o horário (Unix) de liberação.
    """
    headers = {name.lower(): value for name, value in headers.items()}
    value = headers.get("retry-after", "").strip()
    if value.isdigit():
        return float(value)
    value = headers.get("x-ratelimit-retry-after", "").strip()
    if value.isdigit():
        return max(1.0, float(value) - (time.time() if now is None else now))
    return default


class RateLimiter:
    """Espaça as requisições para no máximo `per_second` por segundo, somando todas as threads."""

    def __init__(self, per_second: float, clock=time.monotonic):
        self._interval = 1.0 / per_second
        self._clock = clock
        self._next = 0.0
        self._lock = threading.Lock()

    def reserve(self) -> float:
        """Reserva a próxima vaga e devolve quantos segundos esperar até ela."""
        with self._lock:
            now = self._clock()
            start = max(now, self._next)
            self._next = start + self._interval
            return start - now

    def pause(self, seconds: float):
        """Ninguém requisita nada nos próximos `seconds` (depois de um HTTP 429)."""
        with self._lock:
            self._next = max(self._next, self._clock() + seconds)


class HttpClient:
    def __init__(
        self,
        service: str,
        limiter: RateLimiter | None = None,
        cache: DiskCache | None = None,
        transport: Transport = urllib_transport,
        sleep: Callable[[float], None] | None = None,
        max_retries: int = 3,
    ):
        self.service = service
        self.limiter = limiter
        self.cache = cache
        self.transport = transport
        self.max_retries = max_retries
        self.cancelled = threading.Event()
        self._sleep_function = sleep

    def _sleep(self, seconds: float):
        if seconds <= 0:
            return
        if self._sleep_function is not None:
            self._sleep_function(seconds)
        elif self.cancelled.wait(seconds):
            raise Cancelled("Cancelado.")

    def get(self, url: str, params: list[tuple[str, str]] | None = None, ttl: float | None = None) -> bytes:
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        return self._send("GET", url, None, ttl)

    def get_json(self, url: str, params: list[tuple[str, str]] | None = None, ttl: float | None = None) -> dict:
        return self._json(self.get(url, params, ttl))

    def post_json(self, url: str, payload: dict, ttl: float | None = None) -> dict:
        return self._json(self._send("POST", url, json.dumps(payload, sort_keys=True).encode(), ttl))

    def _json(self, data: bytes) -> dict:
        try:
            return json.loads(data)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ApiError(f"Resposta inválida do {self.service}.") from error

    def _send(self, method: str, url: str, body: bytes | None, ttl: float | None) -> bytes:
        key = f"{method} {url} {body.decode() if body else ''}"
        if ttl and self.cache and (cached := self.cache.get(key, ttl)) is not None:
            return cached
        try:
            data = self._fetch(method, url, body)
        except NetworkError:
            # Sem internet: uma resposta antiga é melhor que nenhuma
            stale = self.cache.get(key) if ttl and self.cache else None
            if stale is None:
                raise
            return stale
        if ttl and self.cache:
            self.cache.set(key, data)
        return data

    def _fetch(self, method: str, url: str, body: bytes | None) -> bytes:
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"

        for attempt in range(self.max_retries + 1):
            if self.cancelled.is_set():
                raise Cancelled("Cancelado.")
            if self.limiter is not None:
                self._sleep(self.limiter.reserve())

            request = urllib.request.Request(url, data=body, headers=headers, method=method)
            try:
                response = self.transport(request, TIMEOUT)
            except NetworkError:
                raise
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                raise NetworkError(connection_message(self.service, error)) from error

            if 200 <= response.status < 300:
                return response.body
            last_try = attempt == self.max_retries

            if response.status == 429:
                wait = retry_after(response.headers, default=2.0**attempt)
                if last_try or wait > MAX_RETRY_WAIT:
                    when = f"em {max(1, round(wait / 60))} min" if wait >= 60 else "daqui a pouco"
                    raise RateLimitError(f"Muitas requisições ao {self.service}; tente de novo {when}.", wait)
                # Todas as threads esperam, não só esta
                if self.limiter is not None:
                    self.limiter.pause(wait)
                else:
                    self._sleep(wait)
                continue
            if response.status in RETRYABLE_STATUS and not last_try:
                self._sleep(2.0**attempt)
                continue
            if response.status == 404:
                raise NotFoundError(f"Não encontrado no {self.service}.")
            raise ApiError(f"O {self.service} respondeu com erro {response.status}.", response.status)

        raise AssertionError("inalcançável")
