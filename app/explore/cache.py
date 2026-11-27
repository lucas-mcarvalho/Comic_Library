"""Cache em disco das respostas das APIs e das capas, com expiração.

Cada entrada é um arquivo com o nome derivado da chave (a URL da requisição).
A data de gravação fica no próprio arquivo (mtime), então não há índice para manter
e várias threads podem ler e gravar ao mesmo tempo.
"""

import hashlib
import os
import sys
import time
from pathlib import Path


def default_cache_dir() -> Path:
    """~/.cache/comic_library no Linux; %LOCALAPPDATA%\\comic_library\\cache no Windows."""
    if custom := os.environ.get("COMIC_LIBRARY_CACHE"):
        return Path(custom)
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "comic_library" / "cache"
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "comic_library"


class DiskCache:
    def __init__(self, root: str | Path, clock=time.time):
        self.root = Path(root)
        self._clock = clock

    def _path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode()).hexdigest()
        return self.root / digest[:2] / digest

    def get(self, key: str, max_age: float | None = None) -> bytes | None:
        """Conteúdo guardado para `key`, ou None se não existe ou tem mais de `max_age` segundos.

        Com `max_age=None` devolve a entrada mesmo vencida (usado quando a rede falha).
        """
        path = self._path(key)
        try:
            if max_age is not None and self._clock() - path.stat().st_mtime > max_age:
                return None
            return path.read_bytes()
        except OSError:
            return None

    def set(self, key: str, data: bytes):
        path = self._path(key)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            # Grava num arquivo temporário e troca de uma vez: quem lê nunca vê um arquivo pela metade
            temporary = path.with_name(f"{path.name}.{os.getpid()}.{id(data)}.tmp")
            temporary.write_bytes(data)
            now = self._clock()
            os.utime(temporary, (now, now))
            os.replace(temporary, path)
        except OSError:
            pass  # sem cache (disco cheio, pasta sem permissão): o app continua funcionando

    def prune(self, max_age: float) -> int:
        """Apaga as entradas com mais de `max_age` segundos e devolve quantas foram apagadas."""
        removed = 0
        limit = self._clock() - max_age
        for path in self.root.glob("*/*"):
            try:
                if path.stat().st_mtime < limit:
                    path.unlink()
                    removed += 1
            except OSError:
                pass
        return removed
