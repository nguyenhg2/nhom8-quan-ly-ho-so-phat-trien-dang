from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException
from .validation import (
    fail,
    value,
    as_date,
    as_int,
    text,
    school_year,
    checked_result,
    student_code,
)

from ..repositories.database import one_row
from ..models.steps import STEP_BY_CODE

ENCRYPT = "ENCRYPTBYKEY(KEY_GUID('HoSoAES'),CONVERT(NVARCHAR(MAX),?),1,CONVERT(VARBINARY(128),?))"


def row(cursor, sql, *args):
    return one_row(cursor.execute(sql, *args))


def student_row(cursor, student: str, user: dict):
    record = row(
        cursor,
        "SELECT MaHV,HoTen,NgaySinh,DonVi,Lop,KhoaHoc,Email FROM HOCVIEN WHERE MaHV=?",
        student,
    )
    if not record:
        fail("Không tìm thấy học viên", 404)
    if user["MaNhom"] in ("canbo", "chiuy") and record["DonVi"] != user["PhamViDonVi"]:
        fail("Hồ sơ nằm ngoài phạm vi đơn vị", 403)
    if user["MaNhom"] == "hocvien" and record["MaHV"] != user["MaHV"]:
        fail("Chỉ được xem hồ sơ của mình", 403)
    if user["MaNhom"] == "quantri":
        fail("Quản trị không được xem nội dung hồ sơ", 403)
    return record


def insert(cursor, table: str, columns: list[str], values: list):
    placeholders = ",".join("?" for _ in columns)
    cursor.execute(
        f"INSERT {table}({','.join(columns)}) VALUES({placeholders})", *values
    )


def source_member(cursor, student: str):
    if not cursor.execute(
        "SELECT 1 FROM CT_DSNGUON c JOIN DSNGUON d ON d.Id=c.DsNguonId WHERE c.MaHV=? AND d.TrangThaiDuyet=3",
        student,
    ).fetchone():
        fail("Học viên chưa thuộc danh sách nguồn đã được chi bộ thông qua")


def audit_hash(
    before, actor, action, object_type, object_id, note, when, session_id=None
) -> str:
    values = [
        before,
        actor,
        action,
        object_type,
        object_id,
        note or "",
        when.isoformat(),
    ]
    if session_id:
        values.append(session_id)
    payload = json.dumps(
        values,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def audit(
    cursor, user: dict, action: str, object_type: str, object_id: str, note: str = ""
):
    # A table lock keeps the hash chain linear under concurrent writes.
    previous = cursor.execute(
        "SELECT TOP 1 HashDong FROM NHATKYTHAOTAC WITH (TABLOCKX,HOLDLOCK) ORDER BY Id DESC"
    ).fetchone()
    before = previous[0] if previous else "0" * 64
    when = datetime.now(timezone.utc).replace(tzinfo=None)
    session_id = user.get("PhienId")
    digest = audit_hash(
        before, user["Id"], action, object_type, object_id, note, when, session_id
    )
    cursor.execute(
        "INSERT NHATKYTHAOTAC(NguoiDungId,HanhDong,DoiTuong,MaDoiTuong,NoiDung,ThoiGian,HashTruoc,HashDong,PhienId) VALUES(?,?,?,?,?,?,?,?,?)",
        user["Id"],
        action,
        object_type,
        object_id,
        note,
        when,
        before,
        digest,
        session_id,
    )
    local_hour = (when + timedelta(hours=7)).hour
    if action not in ("LOGIN", "LOGOUT", "VIEW_BIODATA") and not 6 <= local_hour < 22:
        cursor.execute(
            "INSERT SUKIENGIAMSAT(NguoiDungId,LoaiSuKien,MucDo,NoiDung) VALUES(?,N'Thao tác ngoài giờ',2,?)",
            user["Id"],
            f"{action} trên {object_type} {object_id}"[:500],
        )


def verify_audit(cursor) -> dict:
    records = cursor.execute(
        "SELECT Id,NguoiDungId,HanhDong,DoiTuong,MaDoiTuong,NoiDung,ThoiGian,HashTruoc,HashDong,PhienId FROM NHATKYTHAOTAC ORDER BY Id"
    ).fetchall()
    before = "0" * 64
    for record in records:
        (
            identity,
            actor,
            action,
            object_type,
            object_id,
            note,
            when,
            prev,
            digest,
            session_id,
        ) = record
        if (
            prev != before
            or audit_hash(
                before, actor, action, object_type, object_id, note, when, session_id
            )
            != digest
        ):
            return {"valid": False, "first_bad_id": identity, "checked": len(records)}
        before = digest
    return {"valid": True, "checked": len(records)}


def require_step(cursor, code: str, user: dict):
    step = STEP_BY_CODE.get(code)
    if not step:
        fail("Chức năng không tồn tại", 404)
    if user["MaNhom"] != step["role"]:
        fail("Tài khoản không có quyền thực hiện chức năng này", 403)
    if not cursor.execute(
        "SELECT 1 FROM PHANQUYEN WHERE MaNhom=? AND MaQuyen=?",
        user["MaNhom"],
        "STEP:" + code,
    ).fetchone():
        fail("Quyền thao tác đã bị thu hồi", 403)
    return step


def perform(cursor, code: str, data: dict, user: dict) -> dict:
    step = require_step(cursor, code, user)
    for item in step["fields"]:
        if item["required"]:
            value(data, item["name"])
    if code == "1.2":
        return create_source(cursor, data, user)
    if code == "1.3":
        return approve_source(cursor, data, user)
    student = value(data, "MaHV")
    person = student_row(cursor, student, user)
    try:
        result = perform_student(cursor, code, data, user, person)
    except Exception as error:
        if isinstance(error, HTTPException):
            raise
        if "UNIQUE KEY" in str(error) or "duplicate key" in str(error):
            fail("Bước này đã được ghi nhận cho học viên")
        raise
    audit(cursor, user, code, "HOCVIEN", student)
    return result or {"ok": True, "student": student, "step": code}


def create_source(cursor, data: dict, user: dict) -> dict:
    unit = text(data, "DonVi", 40)
    if unit != user["PhamViDonVi"]:
        fail("Chỉ được lập danh sách cho đơn vị của mình", 403)
    codes = [
        student_code(item.strip())
        for item in text(data, "MaHVList", 20000).split(",")
        if item.strip()
    ]
    if not codes or len(set(codes)) != len(codes):
        fail("Danh sách mã học viên phải có ít nhất một mã và không trùng")
    year = school_year(text(data, "NamHoc", 9))
    semester = as_int({"HocKy": data.get("HocKyXet", 1)}, "HocKy")
    if semester not in (1, 2):
        fail("Học kỳ xét phải là 1 hoặc 2")
    day = as_date(data, "NgayLap", future=False)
    if not date(int(year[:4]), 9, 1) <= day <= date(int(year[5:]), 8, 31):
        fail("Ngày lập phải thuộc năm học đã chọn")
    validate_source_candidates(cursor, codes, year, user, semester)
    name = text(data, "TenDot", 100)
    if cursor.execute(
        "SELECT 1 FROM DSNGUON WHERE DonVi=? AND NamHoc=? AND TenDot=?",
        unit,
        year,
        name,
    ).fetchone():
        fail("Tên đợt đã tồn tại trong đơn vị và năm học này", 409)
    cursor.execute(
        "INSERT DSNGUON(TenDot,DonVi,NamHoc,NgayLap,HocKyXet,NguoiTao) OUTPUT inserted.Id VALUES(?,?,?,?,?,?)",
        name,
        unit,
        year,
        day,
        semester,
        user["TenDangNhap"],
    )
    list_id = cursor.fetchone()[0]
    cursor.executemany(
        "INSERT CT_DSNGUON(DsNguonId,MaHV) VALUES(?,?)",
        [(list_id, code) for code in codes],
    )
    audit(cursor, user, "1.2", "DSNGUON", str(list_id), f"{len(codes)} học viên")
    return {"ok": True, "list_id": list_id, "count": len(codes)}


def validate_source_candidates(
    cursor, codes: list[str], year: str, user: dict, semester=1
):
    from .source import assess

    result = assess(cursor, year, user, semester=semester)
    by_code = {item["MaHV"]: item for item in result["items"]}
    for code in codes:
        if code not in by_code:
            fail("Học viên ngoài đơn vị", 403)
        if not by_code[code]["eligible"]:
            fail(f"{code}: {by_code[code]['LyDo']}")
        if by_code[code]["TrongNguon"]:
            fail(f"{code}: đã thuộc nguồn đã duyệt")


def approve_source(cursor, data: dict, user: dict) -> dict:
    list_id = as_int(data, "DsNguonId")
    record = row(
        cursor, "SELECT Id,DonVi,TrangThaiDuyet FROM DSNGUON WHERE Id=?", list_id
    )
    if not record:
        fail("Không tìm thấy danh sách nguồn", 404)
    if record["DonVi"] != user["PhamViDonVi"]:
        fail("Danh sách ngoài phạm vi đơn vị", 403)
    if record["TrangThaiDuyet"] == 3:
        fail("Danh sách đã thông qua và bị khóa")
    if value(data, "KetQua") not in ("Thông qua", "Yêu cầu điều chỉnh"):
        fail("Kết quả xét danh sách nguồn không hợp lệ")
    status = 3 if value(data, "KetQua") == "Thông qua" else 2
    if status == 3:
        codes = [
            r[0]
            for r in cursor.execute(
                "SELECT MaHV FROM CT_DSNGUON WHERE DsNguonId=?", list_id
            ).fetchall()
        ]
        period = row(cursor, "SELECT NamHoc,HocKyXet FROM DSNGUON WHERE Id=?", list_id)
        validate_source_candidates(
            cursor, codes, period["NamHoc"], user, period["HocKyXet"]
        )
    opinion = text(data, "YKien", 1000, False)
    if status == 2 and not opinion:
        fail("Cần nêu lý do điều chỉnh")
    cursor.execute(
        "UPDATE DSNGUON SET TrangThaiDuyet=?, YKien=?, NgayDuyet=? WHERE Id=?",
        status,
        opinion,
        date.today(),
        list_id,
    )
    audit(
        cursor,
        user,
        "1.3",
        "DSNGUON",
        str(list_id),
        "Thông qua" if status == 3 else "Yêu cầu điều chỉnh",
    )
    return {"ok": True, "list_id": list_id, "status": status}


def perform_student(
    cursor, code: str, data: dict, user: dict, person: dict
) -> dict | None:
    student = person["MaHV"]
    actor = user["TenDangNhap"]
    if code == "1.1":
        save_result(cursor, student, checked_result(data))
    elif code == "1.4":
        source_member(cursor, student)
        number = text(data, "SoGiay", 80)
        day = as_date(data, "NgayCap", future=False)
        first = cursor.execute(
            "SELECT MIN(d.NgayDuyet) FROM CT_DSNGUON c JOIN DSNGUON d ON d.Id=c.DsNguonId WHERE c.MaHV=? AND d.TrangThaiDuyet=3",
            student,
        ).fetchval()
        if first and day < first:
            fail("Ngày cấp giấy phải từ ngày danh sách nguồn được thông qua")
        if cursor.execute("SELECT 1 FROM GIAYCNBD WHERE SoGiay=?", number).fetchone():
            fail("Số giấy chứng nhận đã tồn tại", 409)
        insert(
            cursor,
            "GIAYCNBD",
            ["MaHV", "SoGiay", "NgayCap", "TepDinhKem", "NguoiTao"],
            [
                student,
                number,
                day,
                None,
                actor,
            ],
        )
    else:
        fail("Chức năng không tồn tại", 404)
    return None


def save_result(cursor, student, data):
    if int(data["NamHoc"][:4]) < int(student[:4]):
        fail("Năm học không được trước năm nhập học của học viên")
    existing = row(
        cursor,
        "SELECT Id FROM KETQUAHTRL WITH (UPDLOCK,HOLDLOCK) WHERE MaHV=? AND NamHoc=? AND HocKy=?",
        student,
        data["NamHoc"],
        data["HocKy"],
    )
    if existing and (data["NamHoc"], data["HocKy"]) in used_periods(
        cursor, student, True
    ):
        fail("Kết quả đã dùng để thông qua danh sách nguồn, không sửa trực tiếp", 409)
    columns = ["DiemTB", "XepLoaiHT", "XepLoaiRL"]
    columns += [
        key
        for key in ("DiemChiHuy", "KyLuatDen", "HinhThucKyLuat")
        if key in data and (key != "HinhThucKyLuat" or data[key] is not None)
    ]
    values = []
    for key in columns:
        values.append(data[key])
        if key == "HinhThucKyLuat":
            values.append(student)
    expressions = [ENCRYPT if key == "HinhThucKyLuat" else "?" for key in columns]
    cursor.execute("OPEN SYMMETRIC KEY HoSoAES DECRYPTION BY CERTIFICATE HoSoCert")
    try:
        if existing:
            updates = ",".join(
                f"{key}={expression}" for key, expression in zip(columns, expressions)
            )
            cursor.execute(
                f"UPDATE KETQUAHTRL SET {updates} WHERE Id=?", *values, existing["Id"]
            )
        else:
            cursor.execute(
                f"INSERT KETQUAHTRL(MaHV,NamHoc,HocKy,{','.join(columns)}) VALUES(?,?,?,{','.join(expressions)})",
                student,
                data["NamHoc"],
                data["HocKy"],
                *values,
            )
    finally:
        cursor.execute("CLOSE SYMMETRIC KEY HoSoAES")


def used_periods(cursor, student, approved_only=False):
    from .source import period_window

    query = "SELECT d.NamHoc,d.HocKyXet FROM DSNGUON d JOIN CT_DSNGUON c ON c.DsNguonId=d.Id WHERE c.MaHV=?"
    if approved_only:
        query += " AND d.TrangThaiDuyet=3"
    return {
        (period["NamHoc"], period["HocKy"])
        for row in cursor.execute(query, student).fetchall()
        for period in period_window(row[0], row[1])
    }
