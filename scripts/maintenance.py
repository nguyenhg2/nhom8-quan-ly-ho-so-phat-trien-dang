"""Run maintenance from Windows Task Scheduler or by hand.

Use the same Windows account that has SQL Server backup/restore rights.
"""

from __future__ import annotations

import argparse
import json

from app.services.backup import create_backup, create_log_backup, restore_test
from app.services.retention import purge_sensitive
from app.repositories.database import connect, one_row
from app.controllers.planning import alerts


def administrator() -> dict:
    with connect() as connection:
        account = one_row(
            connection.cursor().execute(
                "SELECT TOP 1 Id,TenDangNhap,MaNhom FROM NGUOIDUNG WHERE MaNhom=N'quantri' AND HoatDong=1 ORDER BY Id"
            )
        )
    if not account:
        raise RuntimeError("Không có tài khoản quản trị đang hoạt động")
    return account


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Bảo trì hệ thống hồ sơ phát triển Đảng"
    )
    parser.add_argument(
        "job", choices=("alerts", "backup", "log-backup", "restore-test", "retention")
    )
    parser.add_argument("--backup-id", type=int)
    arguments = parser.parse_args()
    if arguments.job == "alerts":
        result = {"alerts": len(alerts(user={"MaNhom": "tochuc"}))}
    elif arguments.job == "backup":
        result = create_backup(administrator())
    elif arguments.job == "log-backup":
        result = create_log_backup(administrator())
    elif arguments.job == "retention":
        result = purge_sensitive(administrator())
    else:
        if arguments.backup_id is None:
            with connect() as connection:
                arguments.backup_id = (
                    connection.cursor()
                    .execute(
                        "SELECT TOP 1 Id FROM NHATKYSAOLUU WHERE LoaiSaoLuu=N'Đầy đủ mã hóa' ORDER BY Id DESC"
                    )
                    .fetchval()
                )
        if arguments.backup_id is None:
            raise RuntimeError("Chưa có bản sao lưu để thử phục hồi")
        result = restore_test(arguments.backup_id, administrator())
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
