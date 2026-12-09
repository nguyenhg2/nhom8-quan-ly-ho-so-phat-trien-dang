from __future__ import annotations

import hashlib
from pathlib import Path

from app.models.steps import STEPS
from app.repositories.demo_data import demo_rows, unit
from app.services.security import password_hash

ROOT = Path(__file__).resolve().parents[1]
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


def build_seed() -> str:
    roles = [
        ("canbo", "Cán bộ quản lý học viên"),
        ("chiuy", "Chi ủy"),
        ("tochuc", "Cán bộ tổ chức"),
        ("hocvien", "Học viên"),
        ("quantri", "Quản trị hệ thống"),
        ("kiemtra", "Cán bộ kiểm tra"),
    ]

    students, results, active = demo_rows()
    accounts = [
        ("canbo1", "canbo", "Nguyễn Văn Hòa", unit(1, 59), None),
        ("chiuy1", "chiuy", "Trần Minh Đức", unit(1, 59), None),
        ("tochuc1", "tochuc", "Lê Quốc Thắng", None, None),
        ("hocvien1", "hocvien", students[0][1], unit(1, 59), students[0][0]),
        ("admin", "quantri", "Phạm Anh Tuấn", None, None),
        ("kiemtra1", "kiemtra", "Vũ Minh Khôi", None, None),
    ]
    units = sorted(
        {x[3] for x in students}, key=lambda name: (name != unit(1, 59), name)
    )
    creators = {unit(1, 59): ("canbo1", "chiuy1")}
    for index, name in enumerate(units):
        if name == unit(1, 59):
            continue
        suffix = name.split()[2].rstrip(",") if name != "Hệ 3" else "h3"
        cb, cy = "canbo" + suffix, "chiuy" + suffix
        accounts.extend(
            [
                (
                    cb,
                    "canbo",
                    f"Nguyễn Minh {['Hòa', 'Hùng', 'Tuấn', 'Thắng'][index % 4]}",
                    name,
                    None,
                ),
                (
                    cy,
                    "chiuy",
                    f"Trần Quốc {['Dũng', 'Thành', 'Hải', 'Sơn'][index % 4]}",
                    name,
                    None,
                ),
            ]
        )
        creators[name] = (cb, cy)
    for cohort in (58, 60, 61):
        person = next(x for x in students if x[5] == f"K{cohort}")
        accounts.append(
            (f"hocvien{cohort}", "hocvien", person[1], person[3], person[0])
        )
    data_parts = [
        "-- Synthetic demo data shared by the installer and app startup.",
        insert("NHOMNGUOIDUNG", ("MaNhom", "TenNhom"), roles),
        insert(
            "DANHMUCLOP",
            ("DonVi", "KhoaHoc", "Lop"),
            sorted({(person[3], person[5], person[4]) for person in students}),
        ),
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
                "DiemChiHuyToiThieu",
                "XepLoaiRLToiThieu",
                "TrangThaiDuyet",
                "NguoiTao",
            ),
            [
                ("Rà soát nguồn học kỳ I", "2026-2027", 2.5, 6.25, "Khá", 3, "tochuc1"),
                ("Tiêu chí dự kiến 2027", "2027-2028", 2.8, 6.25, "Tốt", 0, "tochuc1"),
            ],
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
    ]
    if active:
        data_parts.append(
            "UPDATE KETQUAHTRL SET KyLuatDen=DATEADD(DAY,30,CONVERT(date,GETDATE())) WHERE NamHoc=N'2025-2026' AND HocKy=2 AND MaHV IN ("
            + ",".join(q(x) for x in active)
            + ");"
        )
    recent = {("2025-2026", 2), ("2025-2026", 1), ("2024-2025", 2)}
    eligible = []
    for student in students:
        rows = [x for x in results if x[0] == student[0] and (x[1], x[2]) in recent]
        if (
            len(rows) == 3
            and student[0] not in active
            and all(
                x[3] >= 2.5 and x[6] >= 6.25 and x[5] in ("Khá", "Tốt", "Xuất sắc")
                for x in rows
            )
        ):
            eligible.append(student)
    data_parts.append("SET IDENTITY_INSERT DSNGUON ON;")
    for index, name in enumerate(units):
        cb, cy = creators[name]
        people = [x for x in eligible if x[3] == name]
        approved = people[:3]
        draft = people[3:6]
        data_parts.append(
            insert(
                "KEHOACHPTD",
                (
                    "TenKeHoach",
                    "NamHoc",
                    "DonVi",
                    "ChiTieuNguon",
                    "TrangThaiDuyet",
                    "NguoiTao",
                ),
                [("Kế hoạch nguồn 2026-2027", "2026-2027", name, 12, 3, "tochuc1")],
            )
        )
        if not approved:
            continue
        for offset, members in enumerate((approved, draft)):
            if not members:
                continue
            identity = index * 2 + offset + 1
            status = 3 if offset == 0 else 2 if index % 3 == 0 else 0
            opinion = "Bổ sung kết quả, kiểm tra lại danh sách" if status == 2 else None
            day = f"2026-10-{index + 1:02d}"
            data_parts.append(
                insert(
                    "DSNGUON",
                    (
                        "Id",
                        "TenDot",
                        "DonVi",
                        "NamHoc",
                        "HocKyXet",
                        "NamHocKetQua",
                        "HocKyKetQua",
                        "NgayLap",
                        "TrangThaiDuyet",
                        "NgayDuyet",
                        "YKien",
                        "NguoiTao",
                    ),
                    [
                        (
                            identity,
                            (
                                "Nguồn đã thông qua"
                                if offset == 0
                                else "Đợt bổ sung học kỳ I"
                            ),
                            name,
                            "2026-2027",
                            1,
                            "2025-2026",
                            2,
                            day,
                            status,
                            day if status in (2, 3) else None,
                            opinion,
                            cb,
                        )
                    ],
                )
            )
            data_parts.append(
                insert(
                    "CT_DSNGUON",
                    ("DsNguonId", "MaHV"),
                    [(identity, x[0]) for x in members],
                )
            )
        if approved:
            data_parts.append(
                insert(
                    "GIAYCNBD",
                    ("MaHV", "SoGiay", "NgayCap", "NguoiTao"),
                    [(approved[0][0], f"CN-2026-{index + 1:03d}", "2026-11-15", cb)],
                )
            )
    data_parts.append("SET IDENTITY_INSERT DSNGUON OFF;")
    for account, role, label, name, code in accounts:
        if role != "hocvien":
            continue
        person = next(x for x in students if x[0] == code)
        alternatives = sorted(
            {
                x[4]
                for x in students
                if x[3] == person[3] and x[5] == person[5] and x[4] != person[4]
            }
        )
        if not alternatives:
            continue
        data_parts.append(
            "INSERT YEUCAUDIEUCHINH(MaHV,BangDuLieu,KhoaBanGhi,TruongDuLieu,NoiDungDeNghi,LyDo,GiaTriCu,NguoiYeuCau,NguonYeuCau) SELECT "
            + ",".join(
                q(v)
                for v in (
                    code,
                    "HOCVIEN",
                    code,
                    "Lop",
                    alternatives[0],
                    "Cập nhật thông tin lớp",
                    person[4],
                )
            )
            + ",Id,N'Học viên' FROM NGUOIDUNG WHERE TenDangNhap="
            + q(account)
            + ";"
        )
    data_parts.append("GO\nPRINT N'Demo database ready.';\nGO")
    return "\n\n".join(data_parts) + "\n"


if __name__ == "__main__":
    DEMO_DATA.write_text(build_seed(), encoding="utf-8")
    print(DEMO_DATA)
