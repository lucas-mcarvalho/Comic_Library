"""Biblioteca do lado do servidor: varredura da pasta, capas, páginas, progresso e busca online.

As requisições chegam em várias threads ao mesmo tempo. O banco é acessado sempre com
`self.lock`; ler arquivos e buscar online acontecem fora do lock, para uma HQ lenta não
travar as outras requisições.
"""

import hashlib
import io
import threading
import zlib
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from app.database.database import ComicRecord, Library
from app.library import online
from app.library.metadata import Metadata, fill_missing
from app.library.scanner import Comic, scan_folder
from app.reader.document import open_document, read_details
from app.server import config

STORED_COVER_WIDTH = 400
OPEN_DOCUMENTS = 3  # HQs mantidas abertas na memória (CBR/CBZ são carregados inteiros)

# Formatos que qualquer navegador exibe, reconhecidos pelos primeiros bytes
BROWSER_FORMATS = {
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG": "image/png",
    b"GIF8": "image/gif",
}


def comic_id(path: Path) -> str:
    """Identificador estável na URL, sem expor o caminho do arquivo."""
    return hashlib.sha1(str(path).encode()).hexdigest()[:12]


def media_type(data: bytes) -> str | None:
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return next((kind for magic, kind in BROWSER_FORMATS.items() if data.startswith(magic)), None)


def to_jpeg(data: bytes, max_width: int | None = None) -> bytes:
    image = Image.open(io.BytesIO(data))
    if max_width and image.width > max_width:
        image.thumbnail((max_width, max_width * 4))
    output = io.BytesIO()
    image.convert("RGB").save(output, "JPEG", quality=85)
    return output.getvalue()


class NotFound(Exception):
    pass


class InvalidRequest(Exception):
    pass


@dataclass
class OpenDocument:
    document: object
    lock: threading.Lock
    closed: bool = False


class LibraryService:
    def __init__(self, folder: str | Path, db_path: Path = config.DATABASE_PATH):
        self.folder = Path(folder).expanduser()
        self.library = Library(db_path, threaded=True)
        self.lock = threading.RLock()
        self.comics: dict[str, Comic] = {}
        self.documents: OrderedDict[str, OpenDocument] = OrderedDict()
        self.documents_lock = threading.Lock()
        self.scan_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="capas")

    def close(self):
        self.scan_pool.shutdown(wait=False, cancel_futures=True)
        with self.documents_lock:
            for entry in self.documents.values():
                self._close(entry)
            self.documents.clear()
        with self.lock:
            self.library.close()

    # ---------- biblioteca ----------

    def rescan(self) -> int:
        """Relê a pasta e extrai, em segundo plano, capa e metadados das HQs novas ou alteradas."""
        comics = scan_folder(self.folder)
        with self.lock:
            records = self.library.sync(comics)
            self.comics = {comic_id(comic.path): comic for comic in comics}
        for comic in comics:
            if records[comic.path].needs_scan:
                self.scan_pool.submit(self._scan, comic)
        return len(comics)

    def _scan(self, comic: Comic):
        try:
            cover, page_count, metadata = read_details(comic.path, max_width=STORED_COVER_WIDTH)
        except Exception:
            return  # arquivo corrompido ou ilegível: fica sem capa
        with self.lock:
            self.library.save_scan(comic.path, cover, page_count, metadata)

    def _comic(self, id: str) -> Comic:
        try:
            return self.comics[id]
        except KeyError:
            raise NotFound("HQ não encontrada") from None

    def _record(self, comic: Comic) -> ComicRecord:
        with self.lock:
            record = self.library.get(comic.path)
        if record is None:
            raise NotFound("HQ não encontrada")
        return record

    def _scanned_record(self, comic: Comic) -> ComicRecord:
        """Registro com capa e total de páginas, extraindo na hora se a varredura ainda não chegou nela."""
        record = self._record(comic)
        if record.needs_scan:
            self._scan(comic)
            record = self._record(comic)
        return record

    def list_comics(self, query: str = "") -> list[dict]:
        query = query.strip().lower()
        comics = [(id, comic) for id, comic in self.comics.items() if query in comic.title.lower()]
        with self.lock:
            records = self.library.records([comic.path for _, comic in comics])
        items = [self._summary(id, comic, records[comic.path]) for id, comic in comics if comic.path in records]
        return sorted(items, key=lambda item: item["title"].lower())

    def details(self, id: str) -> dict:
        comic = self._comic(id)
        return self._details(id, comic, self._record(comic))

    # ---------- capas e páginas ----------

    def cover(self, id: str, source: str = "") -> bytes:
        record = self._scanned_record(self._comic(id))
        data = {"file": record.cover, "online": record.online_cover}.get(source, record.display_cover)
        if not data:
            raise NotFound("Esta HQ não tem essa capa")
        return data

    def page(self, id: str, index: int, max_width: int | None = None) -> tuple[bytes, str]:
        comic = self._comic(id)
        while True:
            entry = self._open(id, comic)
            with entry.lock:
                if entry.closed:
                    continue  # saiu do cache enquanto esperava; abre de novo
                if not 0 <= index < entry.document.page_count:
                    raise NotFound(f"A HQ tem {entry.document.page_count} páginas")
                data = entry.document.page(index)
                break

        kind = media_type(data)
        if kind is None or max_width:
            # PDF (renderizado em PPM), BMP etc. viram JPEG; e o celular pode pedir uma página menor
            data, kind = to_jpeg(data, max_width), "image/jpeg"
        return data, kind

    def _open(self, id: str, comic: Comic) -> OpenDocument:
        with self.documents_lock:
            if id in self.documents:
                self.documents.move_to_end(id)
                return self.documents[id]
        # Abrir um CBR grande demora; é feito fora do lock para não travar outras HQs
        entry = OpenDocument(open_document(comic.path), threading.Lock())
        with self.documents_lock:
            if id in self.documents:  # outra requisição abriu a mesma HQ enquanto isso
                entry.document.close()
                return self.documents[id]
            self.documents[id] = entry
            while len(self.documents) > OPEN_DOCUMENTS:
                self._close(self.documents.popitem(last=False)[1])
        return entry

    @staticmethod
    def _close(entry: OpenDocument):
        with entry.lock:
            entry.closed = True
            entry.document.close()

    # ---------- alterações ----------

    def save_progress(self, id: str, page: int) -> dict:
        comic = self._comic(id)
        page_count = self._scanned_record(comic).page_count or 0
        if not 0 <= page < page_count:
            raise InvalidRequest(f"Página inválida: a HQ tem {page_count} páginas (de 0 a {page_count - 1}).")
        with self.lock:
            self.library.save_progress(comic.path, page, page_count)
        return self.details(id)

    def save_metadata(self, id: str, metadata: Metadata) -> dict:
        comic = self._comic(id)
        with self.lock:
            self.library.save_metadata(comic.path, metadata, "manual")
        return self.details(id)

    def set_cover_choice(self, id: str, use_online: bool) -> dict:
        comic = self._comic(id)
        with self.lock:
            self.library.set_use_online_cover(comic.path, use_online)
        return self.details(id)

    def lookup(self, id: str) -> dict:
        """Busca online (GCD e, se configurado, ComicVine). Pode levar alguns segundos."""
        comic = self._comic(id)
        record = self._scanned_record(comic)
        metadata = record.metadata
        result = online.lookup(
            metadata.series, metadata.number, metadata.year, record.cover, config.comicvine_key(), config.gcd_login()
        )
        with self.lock:
            if result is None:
                self.library.mark_looked_up(comic.path)
            else:
                found = fill_missing(result.metadata, metadata)
                self.library.save_online(comic.path, found, result.source, result.source_url, result.cover)
        return {"found": result is not None, "comic": self.details(id)}

    # ---------- formato das respostas ----------

    def _summary(self, id: str, comic: Comic, record: ComicRecord) -> dict:
        cover = record.display_cover
        return {
            "id": id,
            "title": comic.title,
            "format": comic.path.suffix[1:].lower(),
            "series": record.metadata.series,
            "number": record.metadata.number,
            "year": record.metadata.year,
            "has_summary": bool(record.metadata.summary),
            "page_count": record.page_count,
            "last_page": record.last_page,
            "started": record.started,
            "finished": record.finished,
            "progress": round(record.progress, 4),
            "last_read_at": record.last_read_at,
            # A versão muda quando a capa muda, então o celular pode guardar a imagem em cache
            "cover_url": f"/api/comics/{id}/cover?v={zlib.crc32(cover):08x}" if cover else None,
        }

    def _details(self, id: str, comic: Comic, record: ComicRecord) -> dict:
        metadata = record.metadata
        return {
            **self._summary(id, comic, record),
            "writer": metadata.writer,
            "publisher": metadata.publisher,
            "summary": metadata.summary,
            "size_bytes": comic.size_bytes,
            "metadata_source": record.metadata_source,
            "source_url": record.source_url,
            "looked_up_at": record.looked_up_at,
            "has_online_cover": record.online_cover is not None,
            "use_online_cover": record.use_online_cover,
        }
