"""Install synthetic demo rows from the checked-in SQL data file."""

from __future__ import annotations

from ..config import ROOT
from ..models.steps import STEPS
from .database import run_script, transaction


def seed_demo() -> None:
    with transaction() as connection:
        cursor = connection.cursor()
        if not cursor.execute("SELECT 1 FROM NGUOIDUNG").fetchone():
            run_script(cursor, ROOT / "db" / "demo_data.sql")


def seed_permissions() -> None:
    """Support older databases that predate the SQL demo data file."""
    with transaction() as connection:
        cursor = connection.cursor()
        if cursor.execute("SELECT 1 FROM QUYEN").fetchone():
            return
        for step in STEPS:
            permission = "STEP:" + step["code"]
            cursor.execute(
                "INSERT QUYEN(MaQuyen,TenQuyen) VALUES(?,?)", permission, step["title"]
            )
            cursor.execute(
                "INSERT PHANQUYEN(MaNhom,MaQuyen) VALUES(?,?)", step["role"], permission
            )
