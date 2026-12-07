"""Local configuration. Secrets stay in .env and are never committed."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"


def _load_env() -> None:
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                name, value = line.split("=", 1)
                os.environ.setdefault(name.strip(), value.strip())


_load_env()
SQL_SERVER = os.getenv("HTTT_SQL_SERVER", ".")
DB_NAME = os.getenv("HTTT_DB_NAME", "HTTT_PhatTrienDang_Nhom8")
ODBC_DRIVER = os.getenv("HTTT_ODBC_DRIVER", "ODBC Driver 17 for SQL Server")


def ensure_secret(name: str) -> str:
    """Persist a random local secret without committing it to source control."""
    _load_env()
    value = os.getenv(name)
    if value:
        return value
    value = secrets.token_urlsafe(48)
    with ENV_FILE.open("a", encoding="utf-8") as file:
        file.write(f"{name}={value}\n")
    os.environ[name] = value
    return value


def ensure_local_secret() -> str:
    return ensure_secret("HTTT_DMK_PASSWORD")
