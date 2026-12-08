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

    def unit(group: int, cohort: int) -> str:
        return f"Đại đội {group}{cohort}, Tiểu đoàn {group}" if group else "Hệ 3"

    # Fictional people and identifiers; unit labels follow the academy examples.
    profiles = [
        ("Nguyễn Minh Quân", "2004-02-18", 1, 59, "CNTT3"),
        ("Trần Quốc Bảo", "2004-07-09", 2, 58, "Đạn 1"),
        ("Lê Hoàng Nam", "2005-01-23", 3, 60, "Thông tin"),
        ("Phạm Đức Anh", "2005-11-04", 1, 60, "CNTT3"),
        ("Hoàng Gia Huy", "2006-05-16", 2, 61, "Đạn 1"),
        ("Vũ Tuấn Kiệt", "2006-09-27", 3, 61, "Thông tin"),
        ("Đỗ Thanh Bình", "2005-03-12", 1, 59, "CNTT3"),
        ("Bùi Nhật Minh", "2003-06-30", 2, 58, "Đạn 1"),
        ("Ngô Văn Khánh", "2004-06-07", 4, 58, "Xe máy công binh"),
        ("Đặng Hải Long", "2004-08-21", 1, 59, "CNTT3"),
        ("Phan Anh Tuấn", "2005-10-02", 2, 60, "Đạn 1"),
        ("Võ Đức Thịnh", "2005-04-14", 4, 60, "Xe máy công binh"),
        ("Nguyễn Thị Ngọc Anh", "2005-02-26", 1, 59, "CNTT3"),
        ("Trần Thị Thu Hà", "2006-05-19", 2, 61, "Đạn 1"),
        ("Lê Thị Minh Châu", "2006-09-11", 0, 61, "DKNN"),
        ("Phạm Thị Bảo Ngọc", "2004-10-25", 1, 59, "CNTT3"),
        ("Hoàng Thị Thanh Huyền", "2003-12-03", 2, 58, "Đạn 1"),
        ("Vũ Thị Mai Anh", "2005-01-17", 0, 60, "DKNN"),
    ]
    students = []
    for i, (name, born, group, cohort, school_class) in enumerate(profiles, 1):
        year = 1964 + cohort
        code = f"{year}01{200 + i:03d}"
        course = f"K{cohort}" if group else f"DKNN {year}"
        students.append(
            (
                code,
                name,
                born,
                unit(group, cohort),
                school_class,
                course,
                f"hv{code}@example.test",
            )
        )
    scores = (
        8.2,
        7.6,
        6.8,
        8.7,
        7.1,
        9.0,
        8.4,
        7.8,
        6.6,
        8.0,
        7.4,
        8.8,
        7.9,
        6.9,
        8.6,
        9.2,
        7.3,
        8.1,
    )
    results = [
        (
            code,
            "2026-2027",
            1,
            scores[i - 1],
            (
                "Xuất sắc"
                if scores[i - 1] >= 9
                else (
                    "Giỏi"
                    if scores[i - 1] >= 8
                    else "Khá" if scores[i - 1] >= 7 else "Trung bình"
                )
            ),
            "Xuất sắc" if i in (6, 16) else "Khá" if i % 5 == 0 else "Tốt",
            round(6.5 + (i * 3 % 8) * 0.3, 1),
            "Giấy khen học tập" if i in (6, 16) else None,
            None,
        )
        for i, (code, *_rest) in enumerate(students, 1)
    ]
    members = [
        ("DV001", "Nguyễn Văn Thành", unit(1, 59), "2022-06-15", "2022-09-01"),
        ("DV002", "Trần Đức Cường", unit(2, 58), "2021-07-21", "2022-01-10"),
        ("DV003", "Lê Quang Huy", unit(3, 60), "2022-03-12", "2022-08-01"),
        ("DV004", "Phạm Xuân Bắc", unit(1, 59), "2020-11-09", "2021-02-01"),
        ("DV005", "Bùi Việt Anh", unit(4, 58), "2021-05-23", "2022-09-01"),
        ("DV006", "Đỗ Minh Tùng", unit(0, 59), "2022-08-17", "2023-01-01"),
    ]
    accounts = [
        ("canbo1", "canbo", "Nguyễn Văn Hòa", unit(1, 59), None),
        ("chiuy1", "chiuy", "Trần Minh Đức", unit(1, 59), None),
        ("tochuc1", "tochuc", "Lê Quốc Thắng", None, None),
        ("hocvien1", "hocvien", students[0][1], unit(1, 59), students[0][0]),
        ("admin", "quantri", "Phạm Anh Tuấn", None, None),
    ]
    data_parts = [
        "-- Synthetic demo data shared by the installer and app startup.",
        insert("NHOMNGUOIDUNG", ("MaNhom", "TenNhom"), roles),
        insert(
            "HOCVIEN",
            ("MaHV", "HoTen", "NgaySinh", "DonVi", "Lop", "KhoaHoc", "Email"),
            students,
        ),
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
                "KhenThuong",
                "KyLuatDen",
            ),
            results,
        ),
        f"UPDATE KETQUAHTRL SET KyLuatDen=DATEADD(DAY,30,CONVERT(date,GETDATE())) WHERE MaHV=N'{students[4][0]}';",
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
            [("Rà soát nguồn học kỳ I", "2026-2027", 7.0, "Khá", 3, "tochuc1")],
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
