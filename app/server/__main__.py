"""Inicia o servidor: python -m app.server [--folder PASTA] [--host 0.0.0.0] [--port 8000]"""

import argparse
import socket
import sys
from pathlib import Path

import uvicorn

from app.server import config
from app.server.api import create_app
from app.server.service import LibraryService


def local_ip() -> str:
    """IP do PC na rede local, para mostrar o endereço que o celular deve abrir."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("10.255.255.255", 1))  # não envia nada; só escolhe a interface de rede
            return probe.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def main():
    parser = argparse.ArgumentParser(prog="python -m app.server", description="Servidor do Comic Library")
    parser.add_argument("--folder", default=config.comics_folder(), help="pasta das HQs (padrão: a do app desktop)")
    parser.add_argument("--host", default="0.0.0.0", help="use 127.0.0.1 para aceitar só este computador")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if not args.folder or not Path(args.folder).expanduser().is_dir():
        sys.exit("Pasta de HQs não encontrada. Informe com --folder ou abra uma pasta no app desktop antes.")

    token = config.access_token()
    service = LibraryService(args.folder)
    host = local_ip() if args.host == "0.0.0.0" else args.host
    print(f"Comic Library: servindo {Path(args.folder).expanduser()}")
    print(f"Banco: {config.DATABASE_PATH}")
    print(f"\nNo celular (mesma rede), abra:\n  http://{host}:{args.port}/api/comics?token={token}")
    print(f"Documentação da API: http://{host}:{args.port}/docs?token={token}\n", flush=True)

    uvicorn.run(create_app(service, token), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
