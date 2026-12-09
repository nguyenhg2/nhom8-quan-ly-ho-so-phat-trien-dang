from __future__ import annotations

import re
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
    if direction not in ("ASC", "DESC"):
        raise ValueError("Thứ tự sắp xếp không hợp lệ")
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
        exists, old_schema, semester = cursor.execute(
            "SELECT OBJECT_ID(N'dbo.HOCVIEN', N'U'), OBJECT_ID(N'dbo.DANGVIEN', N'U'), COL_LENGTH('DSNGUON','HocKyXet')"
        ).fetchone()
        if old_schema or exists and not semester:
            raise RuntimeError(
                "CSDL thuộc bản cũ. Đặt HTTT_DB_NAME=HTTT_NguonDang_Demo4 để giữ nguyên dữ liệu cũ và dùng bản hệ 4."
            )
        if not exists:
            run_script(cursor, ROOT / "db" / "schema.sql")
            password = ensure_local_secret().replace("'", "''")
            cursor.execute(f"CREATE MASTER KEY ENCRYPTION BY PASSWORD = '{password}'")
            cursor.execute(
                "CREATE CERTIFICATE HoSoCert WITH SUBJECT = N'Mã hóa lý lịch hồ sơ phát triển Đảng'"
            )
            cursor.execute(
                "CREATE SYMMETRIC KEY HoSoAES WITH ALGORITHM = AES_256 ENCRYPTION BY CERTIFICATE HoSoCert"
            )

        upgrade_508(cursor)
        run_script(cursor, ROOT / "db" / "academic_period.sql")
        run_script(cursor, ROOT / "db" / "class_catalog.sql")
        run_script(cursor, ROOT / "db" / "inspections.sql")
        if not cursor.execute("SELECT 1 FROM NGUOIDUNG").fetchone():
            run_script(cursor, ROOT / "db" / "demo_data.sql")
        run_script(cursor, ROOT / "db" / "staff_roles.sql")


def current_academic_period():
    with connect() as connection:
        return one_row(
            connection.cursor().execute(
                "SELECT NamHoc,HocKy FROM HOCKYHIENTAI WHERE Id=1"
            )
        )


def upgrade_508(cursor):
    if cursor.execute(
        "SELECT 1 FROM sys.check_constraints WHERE name='CK_RESULT_508'"
    ).fetchone():
        return
    for table, column, constraint in (
        ("KETQUAHTRL", "DiemChiHuy", "CK_RESULT_508"),
        ("TIEUCHIXET", "DiemChiHuyToiThieu", "CK_CRITERIA_508"),
    ):
        previous = cursor.execute(
            "SELECT name FROM sys.check_constraints WHERE parent_object_id=OBJECT_ID(?) AND parent_column_id=COLUMNPROPERTY(OBJECT_ID(?),?,'ColumnId')",
            table,
            table,
            column,
        ).fetchval()
        if previous:
            cursor.execute(f"ALTER TABLE {table} DROP CONSTRAINT [{previous}]")
        cursor.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT {constraint} CHECK({column} BETWEEN 0 AND 10)"
        )
    cursor.execute("DISABLE TRIGGER TR_CRITERIA_LOCK ON TIEUCHIXET")
    try:
        cursor.execute("UPDATE KETQUAHTRL SET DiemChiHuy=ROUND(DiemChiHuy*2.5,2)")
        cursor.execute(
            "UPDATE TIEUCHIXET SET DiemChiHuyToiThieu=ROUND(DiemChiHuyToiThieu*2.5,2)"
        )
    finally:
        cursor.execute("ENABLE TRIGGER TR_CRITERIA_LOCK ON TIEUCHIXET")


def run_script(cursor: pyodbc.Cursor, path: Path) -> None:
    script = path.read_text(encoding="utf-8")
    for batch in re.split(r"(?im)^\s*GO\s*$", script):
        if batch.strip():
            cursor.execute(batch)
            while cursor.nextset():
                pass
