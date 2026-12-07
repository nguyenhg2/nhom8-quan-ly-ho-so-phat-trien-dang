"""The 23 report functions, with server-side guards for their business order."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import HTTPException

from .biodata import save_biodata
from .config import ROOT
from .db import all_rows, one_row
from .steps import STEPS, STEP_BY_CODE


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


def as_vote(data: dict) -> tuple[int, int, int]:
    total, present, yes = (as_int(data, key) for key in ("TongSo", "CoMat", "TanThanh"))
    if total <= 0 or not 0 <= yes <= present <= total or yes * 3 < total * 2:
        fail("Số phiếu phải hợp lệ và có ít nhất 2/3 tổng số tán thành")
    return total, present, yes


def row(cursor, sql, *args):
    return one_row(cursor.execute(sql, *args))


def exists(cursor, table: str, student: str, extra: str = "") -> bool:
    allowed = {
        "GIAYCNBD",
        "DONXIN",
        "LYLICH",
        "NQGIOITHIEUDOAN",
        "GIAYGT",
        "PHIEUXACMINH",
        "TONGHOPYKIEN",
        "NQKETNAP",
        "THAMDINH",
        "NQDANGUYKN",
        "LEKETNAP",
        "BANTUKD",
        "BANNHANXET",
        "TONGHOPYKIENDB",
        "NQCHINHTHUC",
        "NQDANGUYCT",
    }
    if table not in allowed:
        raise ValueError("Unknown table")
    return bool(
        cursor.execute(
            f"SELECT TOP 1 1 FROM {table} WHERE MaHV=? {extra}", student
        ).fetchone()
    )


def need(cursor, table: str, student: str, label: str, extra: str = ""):
    if not exists(cursor, table, student, extra):
        fail(f"Cần hoàn thành bước {label} trước")


def student_row(cursor, student: str, user: dict):
    record = row(
        cursor, "SELECT MaHV,HoTen,DonVi,Lop FROM HOCVIEN WHERE MaHV=?", student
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


def attachment(data: dict, student: str, required: bool = False):
    filename = value(data, "TepDinhKem", required)
    if not filename:
        return None
    if (
        not isinstance(filename, str)
        or len(filename) > 120
        or not filename.startswith(student + "_")
        or not filename.replace("_", "").replace(".", "").isalnum()
    ):
        fail("Mã tệp đính kèm không hợp lệ")
    if not (ROOT / "data" / "uploads" / filename).is_file():
        fail("Không tìm thấy tệp đính kèm")
    return filename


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


def same_unit_official(cursor, student_record: dict, member_code: str, on_date: date):
    member = row(
        cursor,
        "SELECT MaDV,DonVi,NgayChinhThuc,NgayBatDauCungHoc,TrangThai FROM DANGVIEN WHERE MaDV=?",
        member_code,
    )
    if (
        not member
        or member["DonVi"] != student_record["DonVi"]
        or member["TrangThai"] != "Chính thức"
        or not member["NgayChinhThuc"]
    ):
        fail("Đảng viên giới thiệu/giúp đỡ phải chính thức và cùng đơn vị")
    start = date.fromisoformat(member["NgayBatDauCungHoc"] or member["NgayChinhThuc"])
    if add_months(start, 12) > on_date:
        fail("Đảng viên phải cùng học tập, công tác ít nhất 12 tháng")


def add_months(day: date, months: int) -> date:
    target_year = day.year + (day.month - 1 + months) // 12
    target_month = (day.month - 1 + months) % 12 + 1
    import calendar

    return date(
        target_year,
        target_month,
        min(day.day, calendar.monthrange(target_year, target_month)[1]),
    )


def business_days(cursor, start: date, end: date) -> int:
    if end <= start:
        return 0
    holidays = {
        r[0]
        for r in cursor.execute(
            "SELECT Ngay FROM NGAYNGHI WHERE Ngay>? AND Ngay<=?", start, end
        ).fetchall()
    }
    current, result = start, 0
    while current < end:
        current += timedelta(days=1)
        if current.weekday() < 5 and current not in holidays:
            result += 1
    return result


def audit(
    cursor, user: dict, action: str, object_type: str, object_id: str, note: str = ""
):
    # A table lock keeps the hash chain linear under concurrent writes.
    previous = cursor.execute(
        "SELECT TOP 1 HashDong FROM NHATKYTHAOTAC WITH (TABLOCKX,HOLDLOCK) ORDER BY Id DESC"
    ).fetchone()
    before = previous[0] if previous else "0" * 64
    when = datetime.now(timezone.utc).replace(tzinfo=None)
    payload = json.dumps(
        [before, user["Id"], action, object_type, object_id, note, when.isoformat()],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    cursor.execute(
        "INSERT NHATKYTHAOTAC(NguoiDungId,HanhDong,DoiTuong,MaDoiTuong,NoiDung,ThoiGian,HashTruoc,HashDong) VALUES(?,?,?,?,?,?,?,?)",
        user["Id"],
        action,
        object_type,
        object_id,
        note,
        when,
        before,
        digest,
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
        "SELECT Id,NguoiDungId,HanhDong,DoiTuong,MaDoiTuong,NoiDung,ThoiGian,HashTruoc,HashDong FROM NHATKYTHAOTAC ORDER BY Id"
    ).fetchall()
    before = "0" * 64
    for record in records:
        identity, actor, action, object_type, object_id, note, when, prev, digest = (
            record
        )
        payload = json.dumps(
            [
                before,
                actor,
                action,
                object_type,
                object_id,
                note or "",
                when.isoformat(),
            ],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        if (
            prev != before
            or hashlib.sha256(payload.encode("utf-8")).hexdigest() != digest
        ):
            return {"valid": False, "first_bad_id": identity, "checked": len(records)}
        before = digest
    return {"valid": True, "checked": len(records)}


def perform(cursor, code: str, data: dict, user: dict) -> dict:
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
    for item in step["fields"]:
        if item["required"]:
            value(data, item["name"])
    if code == "1.2":
        return create_source(cursor, data, user)
    if code == "1.3":
        return approve_source(cursor, data, user)
    if code == "3.7":
        return create_report(cursor, data, user)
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


def source_eligible(result: dict | None, criteria: dict) -> bool:
    """The same source rule is used for suggestions and final validation."""
    return bool(
        result
        and result["DiemTB"] >= criteria["DiemToiThieu"]
        and (result["DiemChiHuy"] or 0) >= criteria["DiemChiHuyToiThieu"]
        and REVIEW_RANK.get(result["XepLoaiRL"], -1)
        >= REVIEW_RANK.get(criteria["XepLoaiRLToiThieu"], 99)
        and (
            not result["KyLuatDen"]
            or date.fromisoformat(result["KyLuatDen"]) < date.today()
        )
    )


def validate_source_candidates(cursor, codes: list[str], year: str, user: dict):
    criteria = row(
        cursor,
        "SELECT TOP 1 DiemToiThieu,DiemChiHuyToiThieu,XepLoaiRLToiThieu FROM TIEUCHIXET WHERE NamHoc=? AND TrangThaiDuyet=3 ORDER BY Id DESC",
        year,
    )
    if not criteria:
        fail("Chưa có tiêu chí xét đã duyệt cho năm học")
    for student in codes:
        student_row(cursor, student, user)
        result = row(
            cursor,
            "SELECT TOP 1 DiemTB,DiemChiHuy,XepLoaiRL,KyLuatDen FROM KETQUAHTRL WHERE MaHV=? AND NamHoc=? ORDER BY HocKy DESC",
            student,
            year,
        )
        if (
            result
            and result["KyLuatDen"]
            and date.fromisoformat(result["KyLuatDen"]) >= date.today()
        ):
            fail(f"{student} còn trong thời hạn kỷ luật")
        if not source_eligible(result, criteria):
            fail(f"{student} không đạt tiêu chí xét")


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


def create_report(cursor, data: dict, user: dict) -> dict:
    start, end = as_date(data, "TuNgay"), as_date(data, "DenNgay")
    if end < start:
        fail("Ngày kết thúc phải sau ngày bắt đầu")
    unit = value(data, "DonVi", False)
    params = [start, end, unit, unit]
    stats = {}
    for name, query in {
        "nguon": "SELECT COUNT(DISTINCT c.MaHV) FROM CT_DSNGUON c JOIN DSNGUON d ON d.Id=c.DsNguonId JOIN HOCVIEN h ON h.MaHV=c.MaHV WHERE d.TrangThaiDuyet=3 AND d.NgayLap BETWEEN ? AND ? AND (? IS NULL OR h.DonVi=?)",
        "boi_duong": "SELECT COUNT(DISTINCT g.MaHV) FROM GIAYCNBD g JOIN HOCVIEN h ON h.MaHV=g.MaHV WHERE g.NgayCap BETWEEN ? AND ? AND (? IS NULL OR h.DonVi=?)",
        "nop_don": "SELECT COUNT(DISTINCT d.MaHV) FROM DONXIN d JOIN HOCVIEN h ON h.MaHV=d.MaHV WHERE d.NgayNop BETWEEN ? AND ? AND (? IS NULL OR h.DonVi=?)",
        "ket_nap": "SELECT COUNT(DISTINCT q.MaHV) FROM QUYETDINH q JOIN HOCVIEN h ON h.MaHV=q.MaHV WHERE q.Loai=N'Kết nạp' AND q.NgayQD BETWEEN ? AND ? AND (? IS NULL OR h.DonVi=?)",
        "chinh_thuc": "SELECT COUNT(DISTINCT q.MaHV) FROM QUYETDINH q JOIN HOCVIEN h ON h.MaHV=q.MaHV WHERE q.Loai=N'Chính thức' AND q.NgayQD BETWEEN ? AND ? AND (? IS NULL OR h.DonVi=?)",
    }.items():
        stats[name] = cursor.execute(query, *params).fetchval()
    target = cursor.execute(
        "SELECT COALESCE(SUM(ChiTieuKetNap),0) FROM KEHOACHPTD WHERE (? IS NULL OR DonVi=?)",
        unit,
        unit,
    ).fetchval()
    stats["chi_tieu_ket_nap"] = target
    cursor.execute(
        "INSERT BAOCAOPTD(TuNgay,DenNgay,DonVi,NoiDung,NguoiTao) OUTPUT inserted.Id VALUES(?,?,?,?,?)",
        start,
        end,
        unit,
        json.dumps(stats, ensure_ascii=False),
        user["TenDangNhap"],
    )
    report_id = cursor.fetchone()[0]
    audit(cursor, user, "3.7", "BAOCAOPTD", str(report_id))
    return {"ok": True, "report_id": report_id, "stats": stats}


def perform_student(
    cursor, code: str, data: dict, user: dict, person: dict
) -> dict | None:
    student = person["MaHV"]
    actor = user["TenDangNhap"]
    if code == "1.1":
        try:
            score = float(value(data, "DiemTB"))
            command_score = (
                float(value(data, "DiemChiHuy", False))
                if value(data, "DiemChiHuy", False) is not None
                else None
            )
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
        values = (
            score,
            value(data, "XepLoaiHT"),
            value(data, "XepLoaiRL"),
            command_score,
            as_date(data, "KyLuatDen", False),
        )
        if existing:
            cursor.execute(
                "UPDATE KETQUAHTRL SET DiemTB=?, XepLoaiHT=?, XepLoaiRL=?, DiemChiHuy=?, KyLuatDen=? WHERE Id=?",
                *values,
                existing["Id"],
            )
        else:
            cursor.execute(
                "INSERT KETQUAHTRL(MaHV,NamHoc,HocKy,DiemTB,XepLoaiHT,XepLoaiRL,DiemChiHuy,KyLuatDen) VALUES(?,?,?,?,?,?,?,?)",
                student,
                value(data, "NamHoc"),
                semester,
                *values,
            )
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
                attachment(data, student),
                actor,
            ],
        )
    elif code == "1.5":
        need(cursor, "GIAYCNBD", student, "bồi dưỡng")
        insert(
            cursor,
            "DONXIN",
            ["MaHV", "NgayNop", "NoiDung", "TepDinhKem", "NguoiTao"],
            [
                student,
                as_date(data, "NgayNop"),
                value(data, "NoiDung"),
                attachment(data, student),
                actor,
            ],
        )
    elif code == "1.6":
        need(cursor, "DONXIN", student, "đơn xin vào Đảng")
        relatives = value(data, "ThanNhan", False) or []
        if isinstance(relatives, str):
            try:
                relatives = json.loads(relatives)
            except json.JSONDecodeError:
                fail("Thân nhân phải là mảng JSON hợp lệ")
        if not isinstance(relatives, list):
            fail("Thân nhân phải là mảng JSON")
        save_biodata(cursor, student, as_date(data, "NgayNop"), data, relatives, actor)
    elif code == "1.7":
        need(cursor, "DONXIN", student, "đơn xin vào Đảng")
        insert(
            cursor,
            "NQGIOITHIEUDOAN",
            ["MaHV", "SoNQ", "NgayNQ", "TepDinhKem", "NguoiTao"],
            [
                student,
                value(data, "SoNQ"),
                as_date(data, "NgayNQ"),
                attachment(data, student, True),
                actor,
            ],
        )
    elif code == "1.8":
        need(cursor, "NQGIOITHIEUDOAN", student, "nghị quyết giới thiệu của Đoàn")
        need(cursor, "LYLICH", student, "lý lịch")
        day = as_date(data, "NgayGT")
        same_unit_official(cursor, person, value(data, "MaDV"), day)
        insert(
            cursor,
            "GIAYGT",
            ["MaHV", "MaDV", "NgayGT", "TepDinhKem", "NguoiTao"],
            [student, value(data, "MaDV"), day, attachment(data, student, True), actor],
        )
    elif code == "2.1":
        need(cursor, "GIAYGT", student, "giấy giới thiệu")
        details = value(data, "ChiTietXacMinh", False) or []
        if isinstance(details, str):
            try:
                details = json.loads(details)
            except json.JSONDecodeError:
                fail("Chi tiết xác minh phải là mảng JSON hợp lệ")
        if not isinstance(details, list):
            fail("Chi tiết xác minh phải là mảng JSON")
        cursor.execute(
            "INSERT PHIEUXACMINH(MaHV,SoPhieu,NgayLap,KetQua,TepDinhKem,NguoiTao) OUTPUT inserted.Id VALUES(?,?,?,?,?,?)",
            student,
            value(data, "SoPhieu"),
            as_date(data, "NgayLap"),
            value(data, "KetQua"),
            attachment(data, student),
            actor,
        )
        verification_id = cursor.fetchone()[0]
        for detail in details:
            if not isinstance(detail, dict):
                fail("Mỗi chi tiết xác minh phải là một đối tượng JSON")
            relative_id = detail.get("ThanNhanId")
            if relative_id is not None:
                try:
                    relative_id = int(relative_id)
                except (TypeError, ValueError):
                    fail("Mã thân nhân không hợp lệ")
                if not cursor.execute(
                    "SELECT 1 FROM CT_LYLICH r JOIN LYLICH l ON l.Id=r.LyLichId WHERE r.Id=? AND l.MaHV=?",
                    relative_id,
                    student,
                ).fetchone():
                    fail("Thân nhân không thuộc lý lịch học viên")
            insert(
                cursor,
                "CT_PHIEUXACMINH",
                ["PhieuId", "ThanNhanId", "NoiDung", "KetQua"],
                [
                    verification_id,
                    relative_id,
                    value(detail, "NoiDung"),
                    value(detail, "KetQua"),
                ],
            )
    elif code == "2.2":
        need(cursor, "PHIEUXACMINH", student, "phiếu thẩm tra")
        verification = row(
            cursor, "SELECT NgayLap FROM PHIEUXACMINH WHERE MaHV=?", student
        )
        if as_date(data, "NgayThamTra") < date.fromisoformat(verification["NgayLap"]):
            fail("Ngày kết luận không thể trước ngày lập phiếu xác minh")
        cursor.execute(
            "UPDATE LYLICH SET KetLuanThamTra=?, NgayThamTra=? WHERE MaHV=?",
            value(data, "KetLuan"),
            as_date(data, "NgayThamTra"),
            student,
        )
    elif code == "2.3":
        bio = row(cursor, "SELECT NgayThamTra FROM LYLICH WHERE MaHV=?", student)
        if not bio or not bio["NgayThamTra"]:
            fail("Cần kết luận thẩm tra lý lịch trước")
        insert(
            cursor,
            "TONGHOPYKIEN",
            ["MaHV", "NgayLap", "YKienDoan", "YKienCuTru", "KetLuan", "NguoiTao"],
            [
                student,
                as_date(data, "NgayLap"),
                value(data, "YKienDoan"),
                value(data, "YKienCuTru"),
                value(data, "KetLuan", False),
                actor,
            ],
        )
    elif code == "2.4":
        for table, label in [
            ("GIAYCNBD", "giấy chứng nhận"),
            ("DONXIN", "đơn xin"),
            ("LYLICH", "lý lịch"),
            ("NQGIOITHIEUDOAN", "nghị quyết Đoàn"),
            ("GIAYGT", "giấy giới thiệu"),
            ("PHIEUXACMINH", "phiếu thẩm tra"),
            ("TONGHOPYKIEN", "tổng hợp ý kiến"),
        ]:
            need(cursor, table, student, label)
        bio = row(cursor, "SELECT NgayThamTra FROM LYLICH WHERE MaHV=?", student)
        if not bio["NgayThamTra"]:
            fail("Cần kết luận thẩm tra lý lịch trước")
        total, present, yes = as_vote(data)
        insert(
            cursor,
            "NQKETNAP",
            [
                "MaHV",
                "SoNQ",
                "NgayHop",
                "TongSo",
                "CoMat",
                "TanThanh",
                "TrangThaiDuyet",
                "TepDinhKem",
                "NguoiTao",
            ],
            [
                student,
                value(data, "SoNQ"),
                as_date(data, "NgayHop"),
                total,
                present,
                yes,
                3,
                attachment(data, student, True),
                actor,
            ],
        )
    elif code == "2.5":
        need(cursor, "NQKETNAP", student, "nghị quyết chi bộ kết nạp")
        appraisal_day = as_date(data, "NgayThamDinh")
        appraisal_result = value(data, "KetQua")
        if appraisal_result not in ("Đạt", "Bổ sung"):
            fail("Kết quả thẩm định không hợp lệ")
        branch = row(cursor, "SELECT NgayHop FROM NQKETNAP WHERE MaHV=?", student)
        if appraisal_day < date.fromisoformat(branch["NgayHop"]):
            fail("Ngày thẩm định không thể trước nghị quyết chi bộ")
        prior = row(
            cursor, "SELECT Id,NgayThamDinh,KetQua FROM THAMDINH WHERE MaHV=?", student
        )
        if prior and (
            prior["KetQua"] != "Bổ sung"
            or appraisal_day < date.fromisoformat(prior["NgayThamDinh"])
        ):
            fail("Chỉ được thẩm định lại hồ sơ cần bổ sung, theo thứ tự ngày")
        if prior:
            cursor.execute(
                "UPDATE THAMDINH SET NgayThamDinh=?,KetQua=?,GhiChu=?,NguoiTao=? WHERE Id=?",
                appraisal_day,
                appraisal_result,
                value(data, "GhiChu", False),
                actor,
                prior["Id"],
            )
        else:
            insert(
                cursor,
                "THAMDINH",
                ["MaHV", "NgayThamDinh", "KetQua", "GhiChu", "NguoiTao"],
                [
                    student,
                    appraisal_day,
                    appraisal_result,
                    value(data, "GhiChu", False),
                    actor,
                ],
            )
        insert(
            cursor,
            "LICHSUTHAMDINH",
            ["MaHV", "NgayThamDinh", "KetQua", "GhiChu", "NguoiTao"],
            [
                student,
                appraisal_day,
                appraisal_result,
                value(data, "GhiChu", False),
                actor,
            ],
        )
    elif code == "2.6":
        appraisal = row(cursor, "SELECT KetQua FROM THAMDINH WHERE MaHV=?", student)
        if not appraisal or appraisal["KetQua"] != "Đạt":
            fail("Hồ sơ cần được thẩm định đạt trước")
        if as_date(data, "NgayHop") < date.fromisoformat(
            row(cursor, "SELECT NgayThamDinh FROM THAMDINH WHERE MaHV=?", student)[
                "NgayThamDinh"
            ]
        ):
            fail("Ngày nghị quyết đảng ủy không thể trước ngày thẩm định")
        total, present, yes = as_vote(data)
        insert(
            cursor,
            "NQDANGUYKN",
            [
                "MaHV",
                "SoNQ",
                "NgayHop",
                "TongSo",
                "CoMat",
                "TanThanh",
                "TrangThaiDuyet",
                "TepDinhKem",
                "NguoiTao",
            ],
            [
                student,
                value(data, "SoNQ"),
                as_date(data, "NgayHop"),
                total,
                present,
                yes,
                3,
                attachment(data, student, True),
                actor,
            ],
        )
    elif code == "2.7":
        need(cursor, "NQDANGUYKN", student, "nghị quyết đảng ủy kết nạp")
        day = as_date(data, "NgayQD")
        branch = row(cursor, "SELECT NgayHop FROM NQKETNAP WHERE MaHV=?", student)
        if day < date.fromisoformat(branch["NgayHop"]):
            fail("Ngày quyết định không thể trước nghị quyết chi bộ")
        committee = row(cursor, "SELECT NgayHop FROM NQDANGUYKN WHERE MaHV=?", student)
        if day < date.fromisoformat(committee["NgayHop"]):
            fail("Ngày quyết định không thể trước nghị quyết đảng ủy")
        insert(
            cursor,
            "QUYETDINH",
            ["MaHV", "Loai", "SoQD", "NgayQD", "TepDinhKem", "NguoiTao"],
            [
                student,
                "Kết nạp",
                value(data, "SoQD"),
                day,
                attachment(data, student, True),
                actor,
            ],
        )
        days = business_days(cursor, date.fromisoformat(branch["NgayHop"]), day)
        return {
            "ok": True,
            "student": student,
            "business_days": days,
            "late": days > 60,
        }
    elif code == "2.8":
        decision = row(
            cursor,
            "SELECT NgayQD FROM QUYETDINH WHERE MaHV=? AND Loai=N'Kết nạp'",
            student,
        )
        if not decision:
            fail("Cần quyết định kết nạp trước")
        day = as_date(data, "NgayLe")
        if day < date.fromisoformat(decision["NgayQD"]):
            fail("Ngày lễ không thể trước ngày quyết định")
        sponsor = value(data, "MaDVGiupDo")
        same_unit_official(cursor, person, sponsor, day)
        insert(
            cursor,
            "LEKETNAP",
            ["MaHV", "NgayLe", "MaDVGiupDo", "NguoiTao"],
            [student, day, sponsor, actor],
        )
        cursor.execute(
            "INSERT DANGVIEN(MaDV,MaHV,HoTen,DonVi,TrangThai) VALUES(?,?,?,?,N'Dự bị')",
            "DV-" + student,
            student,
            person["HoTen"],
            person["DonVi"],
        )
    elif code == "3.1":
        ceremony = row(cursor, "SELECT NgayLe FROM LEKETNAP WHERE MaHV=?", student)
        if not ceremony or as_date(data, "NgayNop") < add_months(
            date.fromisoformat(ceremony["NgayLe"]), 12
        ):
            fail("Chưa đủ 12 tháng dự bị tính từ ngày lễ kết nạp")
        insert(
            cursor,
            "BANTUKD",
            ["MaHV", "NgayNop", "NoiDung", "TepDinhKem", "NguoiTao"],
            [
                student,
                as_date(data, "NgayNop"),
                value(data, "NoiDung"),
                attachment(data, student),
                actor,
            ],
        )
    elif code == "3.2":
        need(cursor, "BANTUKD", student, "bản tự kiểm điểm")
        ceremony = row(cursor, "SELECT MaDVGiupDo FROM LEKETNAP WHERE MaHV=?", student)
        if value(data, "MaDV") != ceremony["MaDVGiupDo"]:
            fail("Bản nhận xét phải do đảng viên được phân công giúp đỡ")
        insert(
            cursor,
            "BANNHANXET",
            ["MaHV", "MaDV", "NgayLap", "UuDiem", "KhuyetDiem", "DeNghi", "NguoiTao"],
            [
                student,
                value(data, "MaDV"),
                as_date(data, "NgayLap"),
                value(data, "UuDiem"),
                value(data, "KhuyetDiem"),
                value(data, "DeNghi"),
                actor,
            ],
        )
    elif code == "3.3":
        need(cursor, "BANTUKD", student, "bản tự kiểm điểm")
        insert(
            cursor,
            "TONGHOPYKIENDB",
            ["MaHV", "NgayLap", "YKienDoan", "YKienCuTru", "NguoiTao"],
            [
                student,
                as_date(data, "NgayLap"),
                value(data, "YKienDoan"),
                value(data, "YKienCuTru"),
                actor,
            ],
        )
    elif code == "3.4":
        need(cursor, "BANNHANXET", student, "bản nhận xét")
        need(cursor, "TONGHOPYKIENDB", student, "tổng hợp ý kiến dự bị")
        ceremony = row(cursor, "SELECT NgayLe FROM LEKETNAP WHERE MaHV=?", student)
        if as_date(data, "NgayHop") < add_months(
            date.fromisoformat(ceremony["NgayLe"]), 12
        ):
            fail("Chi bộ chỉ xét sau khi đủ 12 tháng dự bị")
        total, present, yes = as_vote(data)
        insert(
            cursor,
            "NQCHINHTHUC",
            [
                "MaHV",
                "SoNQ",
                "NgayHop",
                "TongSo",
                "CoMat",
                "TanThanh",
                "TrangThaiDuyet",
                "TepDinhKem",
                "NguoiTao",
            ],
            [
                student,
                value(data, "SoNQ"),
                as_date(data, "NgayHop"),
                total,
                present,
                yes,
                3,
                attachment(data, student, True),
                actor,
            ],
        )
        days = business_days(
            cursor,
            add_months(date.fromisoformat(ceremony["NgayLe"]), 12),
            as_date(data, "NgayHop"),
        )
        return {
            "ok": True,
            "student": student,
            "business_days": days,
            "late": days > 30,
        }
    elif code == "3.5":
        need(cursor, "NQCHINHTHUC", student, "nghị quyết chi bộ chính thức")
        if as_date(data, "NgayHop") < date.fromisoformat(
            row(cursor, "SELECT NgayHop FROM NQCHINHTHUC WHERE MaHV=?", student)[
                "NgayHop"
            ]
        ):
            fail("Ngày nghị quyết đảng ủy không thể trước nghị quyết chi bộ")
        total, present, yes = as_vote(data)
        insert(
            cursor,
            "NQDANGUYCT",
            [
                "MaHV",
                "SoNQ",
                "NgayHop",
                "TongSo",
                "CoMat",
                "TanThanh",
                "TrangThaiDuyet",
                "TepDinhKem",
                "NguoiTao",
            ],
            [
                student,
                value(data, "SoNQ"),
                as_date(data, "NgayHop"),
                total,
                present,
                yes,
                3,
                attachment(data, student, True),
                actor,
            ],
        )
    elif code == "3.6":
        need(cursor, "NQDANGUYCT", student, "nghị quyết đảng ủy chính thức")
        day = as_date(data, "NgayQD")
        branch = row(cursor, "SELECT NgayHop FROM NQCHINHTHUC WHERE MaHV=?", student)
        if day < date.fromisoformat(branch["NgayHop"]):
            fail("Ngày quyết định không thể trước nghị quyết chi bộ")
        committee = row(cursor, "SELECT NgayHop FROM NQDANGUYCT WHERE MaHV=?", student)
        if day < date.fromisoformat(committee["NgayHop"]):
            fail("Ngày quyết định không thể trước nghị quyết đảng ủy")
        insert(
            cursor,
            "QUYETDINH",
            ["MaHV", "Loai", "SoQD", "NgayQD", "TepDinhKem", "NguoiTao"],
            [
                student,
                "Chính thức",
                value(data, "SoQD"),
                day,
                attachment(data, student, True),
                actor,
            ],
        )
        cursor.execute(
            "UPDATE DANGVIEN SET TrangThai=N'Chính thức', NgayChinhThuc=? WHERE MaHV=?",
            day,
            student,
        )
        days = business_days(cursor, date.fromisoformat(branch["NgayHop"]), day)
        return {
            "ok": True,
            "student": student,
            "business_days": days,
            "late": days > 30,
        }
    else:
        fail("Chức năng chưa được triển khai", 501)
    return None
