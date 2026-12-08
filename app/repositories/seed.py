"""Install synthetic demo rows from the checked-in SQL data file."""

from __future__ import annotations

from ..config import ROOT
from .database import run_script, transaction


def seed_demo() -> None:
    with transaction() as connection:
        cursor = connection.cursor()
        if not cursor.execute("SELECT 1 FROM NGUOIDUNG").fetchone():
            run_script(cursor, ROOT / "db" / "demo_data.sql")
