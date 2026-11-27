"""Rotas HTTP do servidor. Documentação interativa em /docs."""

import hmac
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from app.library import online
from app.library.metadata import Metadata
from app.server.service import InvalidRequest, LibraryService, NotFound

TOKEN_COOKIE = "comic_library_token"
# Páginas e capas versionadas não mudam: o celular pode guardar por bastante tempo
PAGE_CACHE = "private, max-age=604800"
COVER_CACHE = "private, max-age=31536000, immutable"


class ProgressIn(BaseModel):
    page: int = Field(ge=0, description="Página atual, começando em 0")


class CoverChoiceIn(BaseModel):
    online: bool


class MetadataIn(BaseModel):
    series: str = ""
    number: str = ""
    year: int | None = None
    writer: str = ""
    publisher: str = ""
    summary: str = ""


def create_app(service: LibraryService, token: str) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        service.rescan()
        yield
        service.close()

    app = FastAPI(title="Comic Library", version="1.0", lifespan=lifespan)

    @app.middleware("http")
    async def require_token(request: Request, call_next):
        """Aceita o token no cabeçalho, na URL (?token=) ou no cookie que a URL deixa gravado.

        O cookie existe para o navegador do celular: <img src="..."> não envia cabeçalhos.
        """
        header = request.headers.get("authorization", "")
        sent = (
            header.removeprefix("Bearer ").strip()
            or request.query_params.get("token", "")
            or request.cookies.get(TOKEN_COOKIE, "")
        )
        if not hmac.compare_digest(sent.encode(), token.encode()):
            return JSONResponse({"detail": "Token de acesso ausente ou inválido."}, status_code=401)

        response = await call_next(request)
        if request.query_params.get("token"):
            response.set_cookie(TOKEN_COOKIE, token, max_age=31536000, httponly=True, samesite="strict")
        return response

    @app.exception_handler(NotFound)
    async def not_found(request: Request, error: NotFound):
        return JSONResponse({"detail": str(error)}, status_code=404)

    @app.exception_handler(InvalidRequest)
    async def invalid_request(request: Request, error: InvalidRequest):
        return JSONResponse({"detail": str(error)}, status_code=400)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "folder": str(service.folder), "comics": len(service.comics)}

    @app.post("/api/library/rescan")
    def rescan():
        """Relê a pasta de HQs (depois de adicionar arquivos no Drive, por exemplo)."""
        return {"comics": service.rescan()}

    @app.get("/api/comics")
    def list_comics(q: str = Query("", description="Filtra pelo título")):
        return service.list_comics(q)

    @app.get("/api/comics/{id}")
    def comic(id: str):
        return service.details(id)

    @app.get("/api/comics/{id}/cover")
    def cover(id: str, source: str = Query("", pattern="^(|file|online)$")):
        """Capa escolhida para a HQ; `source=file` ou `source=online` pede uma específica."""
        return Response(service.cover(id, source), media_type="image/jpeg", headers={"Cache-Control": COVER_CACHE})

    @app.get("/api/comics/{id}/pages/{index}")
    def page(id: str, index: int, width: int | None = Query(None, ge=200, le=4000)):
        """Página `index` (começando em 0). `width` reduz a imagem para economizar dados no celular."""
        data, media_type = service.page(id, index, width)
        return Response(data, media_type=media_type, headers={"Cache-Control": PAGE_CACHE})

    @app.put("/api/comics/{id}/progress")
    def progress(id: str, body: ProgressIn):
        return service.save_progress(id, body.page)

    @app.put("/api/comics/{id}/metadata")
    def metadata(id: str, body: MetadataIn):
        return service.save_metadata(id, Metadata(**body.model_dump()))

    @app.put("/api/comics/{id}/cover-choice")
    def cover_choice(id: str, body: CoverChoiceIn):
        return service.set_cover_choice(id, body.online)

    @app.post("/api/comics/{id}/lookup")
    def lookup(id: str):
        """Busca descrição e capa no Grand Comics Database (e no ComicVine, se configurado)."""
        try:
            return service.lookup(id)
        except online.RateLimitError as error:
            headers = {"Retry-After": str(error.retry_after)} if error.retry_after else None
            raise HTTPException(429, str(error), headers=headers) from error
        except (online.InvalidKeyError, online.InvalidLoginError) as error:
            raise HTTPException(400, str(error)) from error
        except online.OnlineError as error:
            raise HTTPException(502, str(error)) from error

    return app
