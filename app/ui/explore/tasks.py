"""Requisições do Explorar fora da thread da interface.

Cada tarefa roda num QThreadPool e o resultado volta para a thread da interface por
um sinal, onde o callback é chamado. Resultados de tarefas canceladas são descartados.
"""

from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from app.explore.anilist import AniListClient
from app.explore.cache import DiskCache, default_cache_dir
from app.explore.http import Cancelled, ExploreError
from app.explore.mangadex import MangaDexClient

# Entradas do cache em disco mais velhas que isso são apagadas ao abrir o Explorar
CACHE_MAX_AGE = 30 * 86400


class _Signals(QObject):
    succeeded = Signal(int, object)
    failed = Signal(int, str)


class _Task(QRunnable):
    def __init__(self, task_id: int, function: Callable, signals: _Signals):
        super().__init__()
        self.task_id = task_id
        self.function = function
        self.signals = signals

    def run(self):
        try:
            result = self.function()
        except Cancelled:
            return
        except ExploreError as error:
            self.signals.failed.emit(self.task_id, str(error))
        except Exception as error:
            self.signals.failed.emit(self.task_id, f"Erro inesperado: {error}")
        else:
            self.signals.succeeded.emit(self.task_id, result)


class TaskRunner(QObject):
    def __init__(self, threads: int, parent: QObject | None = None):
        super().__init__(parent)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(threads)
        # Vive na thread da interface: os sinais emitidos pelas threads do pool chegam aqui pela fila de eventos
        self._signals = _Signals(self)
        self._signals.succeeded.connect(self._succeeded)
        self._signals.failed.connect(self._failed)
        self._callbacks: dict[int, tuple[Callable, Callable | None]] = {}
        self._next_id = 0

    def run(self, function: Callable, on_success: Callable, on_error: Callable[[str], None] | None = None) -> int:
        self._next_id += 1
        self._callbacks[self._next_id] = (on_success, on_error)
        self.pool.start(_Task(self._next_id, function, self._signals))
        return self._next_id

    def cancel_all(self):
        """Tira da fila o que ainda não começou e ignora o resultado do que já está rodando."""
        self.pool.clear()
        self._callbacks.clear()

    def shutdown(self):
        self.cancel_all()
        self.pool.waitForDone()

    def _succeeded(self, task_id: int, result):
        callbacks = self._callbacks.pop(task_id, None)
        if callbacks:
            callbacks[0](result)

    def _failed(self, task_id: int, message: str):
        callbacks = self._callbacks.pop(task_id, None)
        if callbacks and callbacks[1]:
            callbacks[1](message)


class ExploreService(QObject):
    """Clientes das APIs e as filas de tarefas, compartilhados pelas telas do Explorar."""

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.cache = DiskCache(default_cache_dir())
        self.mangadex = MangaDexClient.create(self.cache)
        self.anilist = AniListClient.create(self.cache)
        self.api = TaskRunner(3, self)
        # Capas numa fila separada, que é esvaziada a cada nova busca
        self.covers = TaskRunner(4, self)
        self.api.run(lambda: self.cache.prune(CACHE_MAX_AGE), lambda removed: None)

    def shutdown(self):
        # Acorda as threads que estão esperando o limite de requisições
        self.mangadex.cancel()
        self.anilist.cancel()
        self.api.shutdown()
        self.covers.shutdown()
