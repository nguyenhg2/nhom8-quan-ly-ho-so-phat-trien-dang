from __future__ import annotations

import hashlib
import json
from datetime import date

from ..repositories.database import one_row
from .workflow import audit, fail, student_row
from .validation import text, as_date, student_details, checked_unit, as_int

TABLES = {
    "HOCVIEN": {
        "key": "MaHV",
        "approver": "chiuy",
        "fields": {
            "HoTen": ("text", 100),
            "Lop": ("text", 40),
            "KhoaHoc": ("text", 20),
            "NgaySinh": ("date", 0),
        },
    },
    "DSNGUON": {
        "key": "Id",
        "approver": "chiuy",
        "fields": {"TenDot": ("text", 100), "YKien": ("text", 500)},
    },
}


def proposal(cursor, table, field, raw, record):
    kind, maximum = TABLES[table]["fields"][field]
    proposed = (
        as_date({field: raw}, field, future=False)
        if kind == "date"
        else text({field: raw}, field, maximum)
    )
    if table == "HOCVIEN":
        candidate = {field: str(proposed)}
        values = student_details(candidate, record)
        checked_unit(record["DonVi"], values[2])
        proposed = values[{"HoTen": 0, "Lop": 1, "KhoaHoc": 2, "NgaySinh": 3}[field]]
    elif (
        field == "TenDot"
        and cursor.execute(
            "SELECT 1 FROM DSNGUON WHERE DonVi=? AND NamHoc=? AND TenDot=? AND Id<>?",
            record["DonVi"],
            record["NamHoc"],
            proposed,
            record["Id"],
        ).fetchone()
    ):
        fail("Tên đợt đã tồn tại trong đơn vị và năm học này", 409)
    return proposed


def target_row(cursor, table: str, key: str, student: str, lock: bool = False) -> dict:
    if table not in TABLES:
        fail("Bảng điều chỉnh không được phép")
    hint = " WITH (UPDLOCK,HOLDLOCK)" if lock else ""
    if table == "DSNGUON":
        try:
            identity = int(key)
        except (TypeError, ValueError):
            fail("Mã danh sách nguồn không hợp lệ")
        record = one_row(
            cursor.execute(f"SELECT * FROM DSNGUON{hint} WHERE Id=?", identity)
        )
        if (
            record
            and not cursor.execute(
                "SELECT 1 FROM CT_DSNGUON WHERE DsNguonId=? AND MaHV=?",
                identity,
                student,
            ).fetchone()
        ):
            fail("Học viên không thuộc danh sách nguồn này", 403)
    else:
        if key != student:
            fail("Mã bản ghi phải trùng mã học viên")
        record = one_row(
            cursor.execute(f"SELECT * FROM {table}{hint} WHERE MaHV=?", student)
        )
    if not record:
        fail("Không tìm thấy bản ghi cần điều chỉnh", 404)
    if table != "HOCVIEN" and record["TrangThaiDuyet"] != 3:
        fail("Chỉ điều chỉnh bản ghi đã duyệt theo quy trình này")
    return record


def submit(cursor, data: dict, user: dict) -> dict:
    student = text(data, "MaHV", 9)
    student_row(cursor, student, user)
    table = text(data, "BangDuLieu", 80)
    key = text(data, "KhoaBanGhi", 30)
    field = text(data, "TruongDuLieu", 30)
    raw = text(data, "NoiDungDeNghi", 500)
    reason = text(data, "LyDo", 1000)
    if table not in TABLES or field not in TABLES[table]["fields"]:
        fail("Bảng hoặc trường điều chỉnh không được phép")
    if user["MaNhom"] == "canbo" and table not in ("HOCVIEN", "DSNGUON"):
        fail("Không có quyền điều chỉnh bảng này", 403)
    record = target_row(cursor, table, key, student)
    proposed = proposal(cursor, table, field, raw, record)
    old = record[field]
    if str(old) == str(proposed) or old is None and proposed == "":
        fail("Giá trị đề nghị không thay đổi dữ liệu hiện tại")
    cursor.execute(
        "INSERT YEUCAUDIEUCHINH(MaHV,BangDuLieu,KhoaBanGhi,TruongDuLieu,NoiDungDeNghi,LyDo,GiaTriCu,NguoiYeuCau,NguonYeuCau) OUTPUT inserted.Id VALUES(?,?,?,?,?,?,?,?,?)",
        student,
        table,
        key,
        field,
        str(proposed),
        reason,
        str(old) if old is not None else None,
        user["Id"],
        "Học viên" if user["MaNhom"] == "hocvien" else "Cán bộ",
    )
    identity = cursor.fetchone()[0]
    audit(
        cursor,
        user,
        "REQUEST_CORRECTION",
        "YEUCAUDIEUCHINH",
        str(identity),
        f"{table}.{field}",
    )
    return {"ok": True, "id": identity}


def decide(cursor, identity: int, data: dict, user: dict) -> dict:
    decision = data.get("TrangThai")
    reason = text(data, "LyDoXuLy", 300)
    if decision not in ("Chấp thuận", "Từ chối") or len(reason) > 300:
        fail("Cần kết quả và lý do xử lý hợp lệ")
    request = one_row(
        cursor.execute(
            "SELECT * FROM YEUCAUDIEUCHINH WITH (UPDLOCK,HOLDLOCK) WHERE Id=?", identity
        )
    )
    if (
        not request
        or request["LoaiYeuCau"] != "Điều chỉnh"
        or request["TrangThai"] != "Chờ duyệt"
    ):
        fail("Yêu cầu không còn chờ duyệt", 409)
    table = request["BangDuLieu"]
    if table not in TABLES or not request["KhoaBanGhi"] or not request["TruongDuLieu"]:
        fail("Yêu cầu cũ không có đủ thông tin bản ghi để áp dụng", 409)
    if user["MaNhom"] != TABLES[table]["approver"]:
        fail("Vai trò này không được duyệt điều chỉnh của bảng", 403)
    if request["NguoiYeuCau"] == user["Id"]:
        fail("Người xử lý phải khác người gửi yêu cầu", 403)
    student_row(cursor, request["MaHV"], user)
    digest = None
    if decision == "Chấp thuận":
        field = request["TruongDuLieu"]
        if field not in TABLES[table]["fields"]:
            fail("Trường điều chỉnh không được phép", 409)
        record = target_row(
            cursor, table, request["KhoaBanGhi"], request["MaHV"], lock=True
        )
        old = str(record[field]) if record[field] is not None else None
        if old != request["GiaTriCu"]:
            fail("Bản ghi đã thay đổi; cần gửi lại yêu cầu", 409)
        proposed = proposal(cursor, table, field, request["NoiDungDeNghi"], record)
        record[field] = proposed.isoformat() if isinstance(proposed, date) else proposed
        business = {name: record[name] for name in TABLES[table]["fields"]}
        digest = hashlib.sha256(
            json.dumps(
                business, sort_keys=True, ensure_ascii=False, default=str
            ).encode("utf-8")
        ).hexdigest()
        cursor.execute(
            "UPDATE YEUCAUDIEUCHINH SET TrangThai=?,NguoiDuyet=?,NgayDuyet=SYSUTCDATETIME(),LyDoXuLy=?,MaKiemTraMoi=? WHERE Id=?",
            decision,
            user["Id"],
            reason,
            digest,
            identity,
        )
        try:
            cursor.execute(
                "EXEC sys.sp_set_session_context @key=N'ApprovedCorrection', @value=?",
                identity,
            )
            key_column = TABLES[table]["key"]
            cursor.execute(
                f"UPDATE {table} SET {field}=?,MaKiemTra=? WHERE {key_column}=?",
                proposed,
                digest,
                request["KhoaBanGhi"],
            )
            if cursor.rowcount != 1:
                fail("Không cập nhật được bản ghi", 409)
        finally:
            cursor.execute(
                "EXEC sys.sp_set_session_context @key=N'ApprovedCorrection', @value=NULL"
            )
    else:
        cursor.execute(
            "UPDATE YEUCAUDIEUCHINH SET TrangThai=?,NguoiDuyet=?,NgayDuyet=SYSUTCDATETIME(),LyDoXuLy=? WHERE Id=?",
            decision,
            user["Id"],
            reason,
            identity,
        )
    audit(
        cursor,
        user,
        "DECIDE_CORRECTION",
        "YEUCAUDIEUCHINH",
        str(identity),
        f"{decision}: {table}.{request['TruongDuLieu']}; {reason}",
    )
    return {"ok": True, "checksum": digest}
