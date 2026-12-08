from __future__ import annotations

import re
import hashlib
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pyodbc

from ..config import DB_NAME, ODBC_DRIVER, ROOT, SQL_SERVER, ensure_local_secret


def connect(database: str | None = None, autocommit: bool = False) -> pyodbc.Connection:
    name = database or DB_NAME
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,100}", name):
        raise ValueError("Tên cơ sở dữ liệu không hợp lệ")
    connection = (
        f"DRIVER={{{ODBC_DRIVER}}};SERVER={SQL_SERVER};DATABASE={name};"
        "Trusted_Connection=yes;TrustServerCertificate=yes;"
    )
    return pyodbc.connect(connection, timeout=10, autocommit=autocommit)


@contextmanager
def transaction():
    connection = connect()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def all_rows(cursor: pyodbc.Cursor) -> list[dict]:
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, map(json_value, record))) for record in cursor.fetchall()]


def one_row(cursor: pyodbc.Cursor) -> dict | None:
    columns = [column[0] for column in cursor.description]
    record = cursor.fetchone()
    return dict(zip(columns, map(json_value, record))) if record else None


def json_value(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, bytes):
        return value.hex()
    return value


def vietnamese_name_order(column: str, direction: str = "ASC") -> str:
    """Order by given name, then family name, then the full name."""
    if direction not in ("ASC", "DESC"):
        raise ValueError("Thứ tự sắp xếp không hợp lệ")
    # Column names supplied here are fixed SQL identifiers from the callers.
    name = f"LTRIM(RTRIM({column}))"
    given = f"RIGHT({name},CHARINDEX(N' ',REVERSE({name})+N' ')-1)"
    family = f"LEFT({name},CHARINDEX(N' ',{name}+N' ')-1)"
    return ", ".join(
        f"{part} COLLATE Vietnamese_100_CI_AS {direction}"
        for part in (given, family, name)
    )


def init_db() -> None:
    with connect("master", autocommit=True) as master:
        exists = master.cursor().execute("SELECT DB_ID(?)", DB_NAME).fetchval()
        if exists is None:
            master.cursor().execute(f"CREATE DATABASE [{DB_NAME}]")
    with transaction() as connection:
        cursor = connection.cursor()
        if not cursor.execute("SELECT OBJECT_ID(N'dbo.HOCVIEN', N'U')").fetchval():
            run_script(cursor, ROOT / "db" / "schema.sql")
            password = ensure_local_secret().replace("'", "''")
            cursor.execute(f"CREATE MASTER KEY ENCRYPTION BY PASSWORD = '{password}'")
            cursor.execute(
                "CREATE CERTIFICATE HoSoCert WITH SUBJECT = N'Mã hóa lý lịch hồ sơ phát triển Đảng'"
            )
            cursor.execute(
                "CREATE SYMMETRIC KEY HoSoAES WITH ALGORITHM = AES_256 ENCRYPTION BY CERTIFICATE HoSoCert"
            )
        if not cursor.execute(
            "SELECT OBJECT_ID(N'dbo.SCHEMA_MIGRATIONS', N'U')"
        ).fetchval():
            cursor.execute(
                "CREATE TABLE SCHEMA_MIGRATIONS (TenTep NVARCHAR(200) NOT NULL PRIMARY KEY, MaBam CHAR(64) NOT NULL, NgayApDung DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME())"
            )
        for path in sorted((ROOT / "db" / "migrations").glob("*.sql")):
            script = path.read_text(encoding="utf-8").replace("\r\n", "\n")
            digest = hashlib.sha256(script.encode("utf-8")).hexdigest()
            applied = cursor.execute(
                "SELECT MaBam FROM SCHEMA_MIGRATIONS WHERE TenTep=?", path.name
            ).fetchval()
            if applied:
                if applied != digest:
                    raise RuntimeError(
                        f"Migration {path.name} đã thay đổi sau khi áp dụng"
                    )
                continue
            run_script(cursor, path)
            cursor.execute(
                "INSERT SCHEMA_MIGRATIONS(TenTep,MaBam) VALUES(?,?)", path.name, digest
            )


def run_script(cursor: pyodbc.Cursor, path: Path) -> None:
    script = path.read_text(encoding="utf-8")
    for batch in re.split(r"(?im)^\s*GO\s*$", script):
        if batch.strip():
            cursor.execute(batch)
