"""Source development rules and audit integrity."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException

from ..repositories.database import one_row
from ..models.steps import STEP_BY_CODE

ENCRYPT = "ENCRYPTBYKEY(KEY_GUID('HoSoAES'),CONVERT(NVARCHAR(MAX),?),1,CONVERT(VARBINARY(128),?))"


def fail(message: str, status: int = 400):
    raise HTTPException(status_code=status, detail=message)


def value(data: dict, key: str, required: bool = True):
    item = data.get(key)
    if item is None or isinstance(item, str) and not item.strip():
        if required:
            fail(f"Thiếu trường {key}")
        return None
    return item.strip() if isinstance(item, str) else item


def as_date(data: dict, key: str, required: bool = True) -> date | None:
    item = value(data, key, required)
    if item is None:
        return None
    try:
        return date.fromisoformat(item)
    except (TypeError, ValueError):
        fail(f"Ngày {key} không hợp lệ")


def as_int(data: dict, key: str) -> int:
    try:
        number = int(value(data, key))
        if str(number) != str(value(data, key)).strip():
            raise ValueError
        return number
    except (ValueError, TypeError):
        fail(f"{key} phải là số nguyên")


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
    unit = value(data, "DonVi")
    if unit != user["PhamViDonVi"]:
        fail("Chỉ được lập danh sách cho đơn vị của mình", 403)
    codes = [
        item.strip() for item in value(data, "MaHVList").split(",") if item.strip()
    ]
    if not codes or len(set(codes)) != len(codes):
        fail("Danh sách mã học viên phải có ít nhất một mã và không trùng")
    year = value(data, "NamHoc")
    validate_source_candidates(cursor, codes, year, user)
    cursor.execute(
        "INSERT DSNGUON(TenDot,DonVi,NamHoc,NgayLap,NguoiTao) OUTPUT inserted.Id VALUES(?,?,?,?,?)",
        value(data, "TenDot"),
        unit,
        year,
        as_date(data, "NgayLap"),
        user["TenDangNhap"],
    )
    list_id = cursor.fetchone()[0]
    cursor.executemany(
        "INSERT CT_DSNGUON(DsNguonId,MaHV) VALUES(?,?)",
        [(list_id, code) for code in codes],
    )
    audit(cursor, user, "1.2", "DSNGUON", str(list_id), f"{len(codes)} học viên")
    return {"ok": True, "list_id": list_id, "count": len(codes)}


REVIEW_RANK = {"Yếu": 0, "Trung bình": 1, "Khá": 2, "Tốt": 3, "Xuất sắc": 4}


def validate_source_candidates(cursor, codes: list[str], year: str, user: dict):
    from .source import assess

    result = assess(cursor, year, user)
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
        year = cursor.execute(
            "SELECT NamHoc FROM DSNGUON WHERE Id=?", list_id
        ).fetchval()
        validate_source_candidates(cursor, codes, year, user)
    if status == 2 and not value(data, "YKien", False):
        fail("Cần nêu lý do điều chỉnh")
    cursor.execute(
        "UPDATE DSNGUON SET TrangThaiDuyet=?, YKien=?, NgayDuyet=? WHERE Id=?",
        status,
        value(data, "YKien", False),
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
        try:
            score = float(value(data, "DiemTB"))
            command_score = value(data, "DiemChiHuy", False)
            command_score = float(command_score) if command_score is not None else None
        except (TypeError, ValueError):
            fail("Điểm phải là số")
        if (
            not 0 <= score <= 10
            or command_score is not None
            and not 0 <= command_score <= 10
        ):
            fail("Điểm phải trong khoảng 0–10")
        semester = as_int(data, "HocKy")
        if semester not in (1, 2):
            fail("Học kỳ phải là 1 hoặc 2")
        existing = row(
            cursor,
            "SELECT Id FROM KETQUAHTRL WHERE MaHV=? AND NamHoc=? AND HocKy=?",
            student,
            value(data, "NamHoc"),
            semester,
        )
        academic = value(data, "XepLoaiHT")
        training = value(data, "XepLoaiRL")
        if training not in REVIEW_RANK or len(academic) > 30:
            fail("Xếp loại học tập hoặc rèn luyện không hợp lệ")
        discipline_until = as_date(data, "KyLuatDen", False)
        values = (
            score,
            academic,
            training,
            command_score,
            discipline_until,
        )
        discipline_text = value(data, "HinhThucKyLuat", False)
        if discipline_text is not None and (
            not isinstance(discipline_text, str) or len(discipline_text) > 300
        ):
            fail("Hình thức kỷ luật tối đa 300 ký tự")
        cursor.execute("OPEN SYMMETRIC KEY HoSoAES DECRYPTION BY CERTIFICATE HoSoCert")
        try:
            if existing:
                updates = ["DiemTB=?", "XepLoaiHT=?", "XepLoaiRL=?"]
                params = [score, academic, training]
                if command_score is not None:
                    updates.append("DiemChiHuy=?")
                    params.append(command_score)
                if discipline_until is not None:
                    updates.append("KyLuatDen=?")
                    params.append(discipline_until)
                if discipline_text is not None:
                    updates.append(f"HinhThucKyLuat={ENCRYPT}")
                    params.extend((discipline_text, student))
                cursor.execute(
                    f"UPDATE KETQUAHTRL SET {','.join(updates)} WHERE Id=?",
                    *params,
                    existing["Id"],
                )
            else:
                cursor.execute(
                    f"INSERT KETQUAHTRL(MaHV,NamHoc,HocKy,DiemTB,XepLoaiHT,XepLoaiRL,DiemChiHuy,KyLuatDen,HinhThucKyLuat) VALUES(?,?,?,?,?,?,?,?,{ENCRYPT})",
                    student,
                    value(data, "NamHoc"),
                    semester,
                    *values,
                    discipline_text,
                    student,
                )
        finally:
            cursor.execute("CLOSE SYMMETRIC KEY HoSoAES")
    elif code == "1.4":
        source_member(cursor, student)
        insert(
            cursor,
            "GIAYCNBD",
            ["MaHV", "SoGiay", "NgayCap", "TepDinhKem", "NguoiTao"],
            [
                student,
                value(data, "SoGiay"),
                as_date(data, "NgayCap"),
                None,
                actor,
            ],
        )
    else:
        fail("Chức năng không tồn tại", 404)
    return None
