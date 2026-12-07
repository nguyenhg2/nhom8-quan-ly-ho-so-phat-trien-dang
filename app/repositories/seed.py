from __future__ import annotations

from datetime import date, timedelta

from ..models.steps import STEPS
from ..services.security import password_hash
from .database import transaction

DEMO_PASSWORD = "Demo@12345"


def seed_demo() -> None:
    """Insert synthetic local data only into a new database."""
    with transaction() as connection:
        cursor = connection.cursor()
        if cursor.execute("SELECT COUNT(*) FROM NGUOIDUNG").fetchval():
            return
        roles = [
            ("canbo", "Cán bộ quản lý học viên"),
            ("chiuy", "Chi ủy"),
            ("tochuc", "Cán bộ tổ chức"),
            ("hocvien", "Học viên"),
            ("quantri", "Quản trị hệ thống"),
        ]
        cursor.executemany("INSERT NHOMNGUOIDUNG(MaNhom,TenNhom) VALUES(?,?)", roles)
        units = ["Đại đội 1", "Đại đội 2", "Đại đội 3"]
        students = [
            (f"HV{i:06d}", f"Học viên mẫu {i:02d}", units[(i - 1) % 3], f"CNTT{i%3+1}")
            for i in range(1, 19)
        ]
        cursor.executemany(
            "INSERT HOCVIEN(MaHV,HoTen,DonVi,Lop,KhoaHoc) VALUES(?,?,?,?,?)",
            [(code, name, unit, cls, "K59") for code, name, unit, cls in students],
        )
        for i, (code, _, _, _) in enumerate(students, 1):
            cursor.execute(
                "INSERT KETQUAHTRL(MaHV,NamHoc,HocKy,DiemTB,XepLoaiHT,XepLoaiRL,DiemChiHuy,KyLuatDen) VALUES(?,?,?,?,?,?,?,?)",
                code,
                "2026-2027",
                1,
                round(6.0 + i * 0.17, 2),
                "Khá" if i < 12 else "Giỏi",
                "Tốt" if i % 5 else "Khá",
                7.5,
                date.today() + timedelta(days=30) if i == 5 else None,
            )
        cursor.executemany(
            "INSERT DANGVIEN(MaDV,HoTen,DonVi,NgayChinhThuc,NgayBatDauCungHoc) VALUES(?,?,?,?,?)",
            [
                (
                    f"DV{i:03d}",
                    f"Đảng viên mẫu {i}",
                    units[(i - 1) % 3],
                    "2024-01-01",
                    "2024-01-01",
                )
                for i in range(1, 7)
            ],
        )
        accounts = [
            ("canbo1", "canbo", "Cán bộ quản lý 1", "Đại đội 1", None),
            ("chiuy1", "chiuy", "Chi ủy Đại đội 1", "Đại đội 1", None),
            ("tochuc1", "tochuc", "Cán bộ tổ chức", None, None),
            ("hocvien1", "hocvien", "Học viên mẫu 01", "Đại đội 1", "HV000001"),
            ("admin", "quantri", "Quản trị hệ thống", None, None),
        ]
        cursor.executemany(
            "INSERT NGUOIDUNG(TenDangNhap,MatKhauHash,MaNhom,HoTen,PhamViDonVi,MaHV) VALUES(?,?,?,?,?,?)",
            [
                (username, password_hash(DEMO_PASSWORD), role, name, unit, student)
                for username, role, name, unit, student in accounts
            ],
        )
        cursor.execute(
            "INSERT TIEUCHIXET(TenDot,NamHoc,DiemToiThieu,XepLoaiRLToiThieu,TrangThaiDuyet,NguoiTao) VALUES(?,?,?,?,?,?)",
            "Đợt 1",
            "2026-2027",
            7.0,
            "Khá",
            3,
            "tochuc1",
        )


def seed_permissions() -> None:
    """Default business permissions, applied once so admin changes persist."""
    with transaction() as connection:
        cursor = connection.cursor()
        if cursor.execute("SELECT COUNT(*) FROM QUYEN").fetchval():
            return
        for step in STEPS:
            permission = "STEP:" + step["code"]
            cursor.execute(
                "INSERT QUYEN(MaQuyen,TenQuyen) VALUES(?,?)", permission, step["title"]
            )
            cursor.execute(
                "INSERT PHANQUYEN(MaNhom,MaQuyen) VALUES(?,?)", step["role"], permission
            )
