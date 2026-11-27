"""Configuração do servidor: os mesmos arquivos do app desktop, sem depender do Qt.

A pasta de HQs, o login do GCD e a chave do ComicVine vêm, nesta ordem, de:
argumentos da linha de comando, variáveis de ambiente e preferências do app desktop.
"""

import configparser
import os
import secrets
import sys
from pathlib import Path


def _data_dir() -> Path:
    """Mesmo lugar que o QStandardPaths.GenericDataLocation usa no app desktop."""
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def _config_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Preferences"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


DATABASE_PATH = _data_dir() / "ComicLibrary" / "library.db"
# Preferências salvas pelo QSettings do app desktop (no Windows elas ficam no registro)
DESKTOP_SETTINGS_PATH = _config_dir() / "ComicLibrary" / "ComicLibrary.conf"
TOKEN_PATH = _config_dir() / "ComicLibrary" / "server-token"


def _desktop_setting(section: str, key: str) -> str:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(DESKTOP_SETTINGS_PATH, encoding="utf-8")
    except configparser.Error:
        return ""
    value = parser.get(section, key, fallback="").strip()
    # O QSettings põe entre aspas valores com vírgula ou espaços nas pontas
    return value[1:-1] if len(value) >= 2 and value[0] == value[-1] == '"' else value


def comics_folder() -> str:
    return os.environ.get("COMIC_LIBRARY_FOLDER") or _desktop_setting("library", "folder")


def comicvine_key() -> str:
    return os.environ.get("COMICVINE_API_KEY") or _desktop_setting("comicvine", "api_key")


def gcd_login() -> tuple[str, str] | None:
    user = os.environ.get("GCD_USER") or _desktop_setting("gcd", "user")
    password = os.environ.get("GCD_PASSWORD") or _desktop_setting("gcd", "password")
    return (user, password) if user and password else None


def access_token() -> str:
    """Token que o celular precisa enviar. Gerado na primeira execução e guardado para as próximas."""
    token = os.environ.get("COMIC_LIBRARY_TOKEN", "").strip()
    if token:
        return token
    try:
        token = TOKEN_PATH.read_text(encoding="utf-8").strip()
    except OSError:
        token = ""
    if not token:
        token = secrets.token_urlsafe(24)
        TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_PATH.write_text(token, encoding="utf-8")
        TOKEN_PATH.chmod(0o600)
    return token
