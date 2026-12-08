"""Build a standalone sqlcmd installer with schema, migrations and demo rows."""

from __future__ import annotations

import hashlib
from pathlib import Path

from app.models.steps import STEPS
from app.services.security import password_hash

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "db" / "install_demo.sql"
DEMO_DATA = ROOT / "db" / "demo_data.sql"


def q(value):
    if value is None:
        return "NULL"
    if isinstance(value, (int, float)):
        return str(value)
    return "N'" + str(value).replace("'", "''") + "'"


def insert(table: str, columns: tuple[str, ...], rows: list[tuple]) -> str:
    names = ",".join(columns)
    return "\n".join(
        f"INSERT {table}({names}) VALUES({','.join(q(value) for value in row)});"
        for row in rows
    )


def demo_hash(username: str) -> str:
    # Public demo accounts use reproducible salts; changing a password uses a fresh random salt.
    salt = hashlib.sha256(f"nhom8-demo:{username}".encode()).digest()[:16]
    return password_hash("Demo@12345", salt)


def build() -> tuple[str, str]:
    parts = [
        "-- Synthetic local demo only. Run with sqlcmd -S . -E -b -f 65001 -v DatabaseName=HTTT_PhatTrienDang_Nhom8 -i db\\install_demo.sql",
        "-- A unique master-key password is generated for each installation. Back up the SQL Server key for real deployments.",
        "SET ANSI_NULLS ON; SET ANSI_PADDING ON; SET ANSI_WARNINGS ON; SET ARITHABORT ON; SET CONCAT_NULL_YIELDS_NULL ON; SET QUOTED_IDENTIFIER ON; SET NUMERIC_ROUNDABORT OFF;\nGO",
        "USE master;\nGO",
        "IF DB_ID(N'$(DatabaseName)') IS NOT NULL THROW 51020, N'Database already exists; choose another DatabaseName.', 1;\nGO",
        "CREATE DATABASE [$(DatabaseName)];\nGO",
        "USE [$(DatabaseName)];\nGO",
        (ROOT / "db" / "schema.sql").read_text(encoding="utf-8").strip(),
        "DECLARE @secret NVARCHAR(100)=CONVERT(NVARCHAR(36),NEWID())+CONVERT(NVARCHAR(36),NEWID());"
        "EXEC(N'CREATE MASTER KEY ENCRYPTION BY PASSWORD = ''' + @secret + N'''');\nGO",
        "CREATE CERTIFICATE HoSoCert WITH SUBJECT = N'Mã hóa lý lịch hồ sơ phát triển Đảng';\nGO",
        "CREATE SYMMETRIC KEY HoSoAES WITH ALGORITHM = AES_256 ENCRYPTION BY CERTIFICATE HoSoCert;\nGO",
        "CREATE TABLE SCHEMA_MIGRATIONS (TenTep NVARCHAR(200) NOT NULL PRIMARY KEY, MaBam CHAR(64) NOT NULL, NgayApDung DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME());\nGO",
    ]
    for path in sorted((ROOT / "db" / "migrations").glob("*.sql")):
        script = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        digest = hashlib.sha256(script.encode("utf-8")).hexdigest()
        parts += [
            f"-- Migration {path.name}",
            script.strip(),
            f"INSERT SCHEMA_MIGRATIONS(TenTep,MaBam) VALUES(N'{path.name}','{digest}');\nGO",
        ]
    roles = [
        ("canbo", "Cán bộ quản lý học viên"),
        ("chiuy", "Chi ủy"),
        ("tochuc", "Cán bộ tổ chức"),
        ("hocvien", "Học viên"),
        ("quantri", "Quản trị hệ thống"),
    ]
    units = ("Đại đội 1", "Đại đội 2", "Đại đội 3")
    students = [
        (
            f"HV{i:06d}",
            f"Học viên mẫu {i:02d}",
            units[(i - 1) % 3],
            f"CNTT{i % 3 + 1}",
            "K59",
        )
        for i in range(1, 19)
    ]
    results = [
        (
            code,
            "2026-2027",
            1,
            round(6.0 + i * 0.17, 2),
            "Khá" if i < 12 else "Giỏi",
            "Tốt" if i % 5 else "Khá",
            7.5,
            None,
        )
        for i, (code, *_rest) in enumerate(students, 1)
    ]
    members = [
        (
            f"DV{i:03d}",
            f"Đảng viên mẫu {i}",
            units[(i - 1) % 3],
            "2024-01-01",
            "2024-01-01",
        )
        for i in range(1, 7)
    ]
    accounts = [
        ("canbo1", "canbo", "Cán bộ quản lý 1", "Đại đội 1", None),
        ("chiuy1", "chiuy", "Chi ủy Đại đội 1", "Đại đội 1", None),
        ("tochuc1", "tochuc", "Cán bộ tổ chức", None, None),
        ("hocvien1", "hocvien", "Học viên mẫu 01", "Đại đội 1", "HV000001"),
        ("admin", "quantri", "Quản trị hệ thống", None, None),
    ]
    data_parts = [
        "-- Synthetic demo data shared by the installer and app startup.",
        insert("NHOMNGUOIDUNG", ("MaNhom", "TenNhom"), roles),
        insert("HOCVIEN", ("MaHV", "HoTen", "DonVi", "Lop", "KhoaHoc"), students),
        insert(
            "KETQUAHTRL",
            (
                "MaHV",
                "NamHoc",
                "HocKy",
                "DiemTB",
                "XepLoaiHT",
                "XepLoaiRL",
                "DiemChiHuy",
                "KyLuatDen",
            ),
            results,
        ),
        "UPDATE KETQUAHTRL SET KyLuatDen=DATEADD(DAY,30,CONVERT(date,GETDATE())) WHERE MaHV=N'HV000005';",
        insert(
            "DANGVIEN",
            ("MaDV", "HoTen", "DonVi", "NgayChinhThuc", "NgayBatDauCungHoc"),
            members,
        ),
        insert(
            "NGUOIDUNG",
            ("TenDangNhap", "MatKhauHash", "MaNhom", "HoTen", "PhamViDonVi", "MaHV"),
            [
                (name, demo_hash(name), role, label, unit, student)
                for name, role, label, unit, student in accounts
            ],
        ),
        insert(
            "TIEUCHIXET",
            (
                "TenDot",
                "NamHoc",
                "DiemToiThieu",
                "XepLoaiRLToiThieu",
                "TrangThaiDuyet",
                "NguoiTao",
            ),
            [("Đợt 1", "2026-2027", 7.0, "Khá", 3, "tochuc1")],
        ),
        insert(
            "QUYEN",
            ("MaQuyen", "TenQuyen"),
            [("STEP:" + step["code"], step["title"]) for step in STEPS],
        ),
        insert(
            "PHANQUYEN",
            ("MaNhom", "MaQuyen"),
            [(step["role"], "STEP:" + step["code"]) for step in STEPS],
        ),
        "GO\nPRINT N'Demo database ready.';\nGO",
    ]
    return "\n\n".join(parts + data_parts) + "\n", "\n\n".join(data_parts) + "\n"


if __name__ == "__main__":
    installer, demo_data = build()
    OUTPUT.write_text(installer, encoding="utf-8")
    DEMO_DATA.write_text(demo_data, encoding="utf-8")
    print(OUTPUT, DEMO_DATA)
