from __future__ import annotations
import re
from html import escape
import pyodbc
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from ..repositories.database import (
    all_rows,
    connect,
    one_row,
    transaction,
    vietnamese_name_order,
)
from ..services.workflow import (
    audit,
    fail,
    perform,
    require_step,
    as_int,
    value,
    student_row,
    validate_source_candidates,
    save_result,
    used_periods,
)
from .auth import csrf, role, session

from ..services.validation import (
    student_details,
    student_code,
    text,
    checked_result,
    checked_unit,
    checked_class,
    completed_period,
)

router = APIRouter()


@router.post("/api/students/bulk")
def bulk_students(data: dict, user: dict = Depends(csrf)):
    role(user, "canbo")
    records = data.get("rows")
    if not isinstance(records, list) or not 1 <= len(records) <= 1000:
        fail("CSV cần từ 1 đến 1.000 dòng")
    prepared, errors, seen = [], [], set()
    with transaction() as connection:
        cursor = connection.cursor()
        existing = {
            row[0] for row in cursor.execute("SELECT MaHV FROM HOCVIEN").fetchall()
        }
        for number, item in enumerate(records, 1):
            try:
                if not isinstance(item, dict):
                    fail("Dòng dữ liệu không hợp lệ")
                code = student_code(text(item, "MaHV", 9))
                details = student_details(item)
                unit = text(
                    {"DonVi": item.get("DonVi") or user["PhamViDonVi"]}, "DonVi", 40
                )
                if unit != user["PhamViDonVi"]:
                    fail("Học viên nằm ngoài đơn vị quản lý")
                checked_unit(unit, details[2])
                if code in existing or code in seen:
                    fail("Mã học viên đã tồn tại hoặc bị trùng trong tệp")
                school_class = checked_class(cursor, unit, details[2], details[1])
                prepared.append((code, details[0], unit, school_class, *details[2:]))
                seen.add(code)
            except HTTPException as error:
                errors.append(
                    dict(
                        row=number,
                        MaHV=item.get("MaHV", "") if isinstance(item, dict) else "",
                        error=error.detail,
                    )
                )
        if prepared:
            cursor.executemany(
                "INSERT HOCVIEN(MaHV,HoTen,DonVi,Lop,KhoaHoc,NgaySinh,Email) VALUES(?,?,?,?,?,?,?)",
                prepared,
            )
        audit(
            cursor,
            user,
            "BULK_STUDENTS",
            "HOCVIEN",
            str(len(prepared)),
            f"{len(errors)} dòng lỗi",
        )
    return dict(saved=len(prepared), errors=errors)


@router.post("/api/results/bulk")
def bulk_results(data: dict, user: dict = Depends(csrf)):
    role(user, "canbo")
    records = data.get("rows")
    if not isinstance(records, list) or not 1 <= len(records) <= 1000:
        fail("CSV cần từ 1 đến 1.000 dòng")
    prepared, errors, seen = [], [], set()
    with transaction() as connection:
        cursor = connection.cursor()
        require_step(cursor, "1.1", user)
        allowed = {
            row[0]
            for row in cursor.execute(
                "SELECT MaHV FROM HOCVIEN WHERE DonVi=?", user["PhamViDonVi"]
            ).fetchall()
        }
        latest = completed_period()
        for number, item in enumerate(records, 1):
            try:
                if not isinstance(item, dict):
                    fail("Dòng dữ liệu không hợp lệ")
                code = student_code(text(item, "MaHV", 9))
                result = checked_result(item, latest)
                if code not in allowed:
                    fail("Không tìm thấy học viên trong đơn vị")
                if int(result["NamHoc"][:4]) < int(code[:4]):
                    fail("Năm học trước năm nhập học")
                key = (code, result["NamHoc"], result["HocKy"])
                if (result["NamHoc"], result["HocKy"]) in used_periods(
                    cursor, code, True
                ):
                    fail(
                        "Điểm đã dùng trong danh sách nguồn được thông qua, không ghi đè"
                    )
                if key in seen:
                    fail("Trùng học viên và học kỳ trong tệp")
                prepared.append((code, result))
                seen.add(key)
            except HTTPException as error:
                errors.append(
                    dict(
                        row=number,
                        MaHV=item.get("MaHV", "") if isinstance(item, dict) else "",
                        error=error.detail,
                    )
                )
        for code, result in prepared:
            save_result(cursor, code, result)
        audit(
            cursor,
            user,
            "BULK_RESULTS",
            "KETQUAHTRL",
            str(len(prepared)),
            f"{len(errors)} dòng lỗi",
        )
    return dict(saved=len(prepared), errors=errors)


@router.get("/api/classes")
def classes(user: dict = Depends(session)):
    query = "SELECT l.DonVi,l.KhoaHoc,l.Lop FROM DANHMUCLOP l"
    args = []
    if user["MaNhom"] in ("canbo", "chiuy"):
        query += " WHERE l.DonVi=?"
        args.append(user["PhamViDonVi"])
    elif user["MaNhom"] == "hocvien":
        query += " WHERE EXISTS(SELECT 1 FROM HOCVIEN h WHERE h.MaHV=? AND h.DonVi=l.DonVi AND h.KhoaHoc=l.KhoaHoc)"
        args.append(user["MaHV"])
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                query + " ORDER BY l.DonVi,l.KhoaHoc,l.Lop", *args
            )
        )


@router.get("/api/units")
def units(user: dict = Depends(session)):
    query = "SELECT DISTINCT DonVi FROM HOCVIEN"
    args = []
    if user["MaNhom"] in ("canbo", "chiuy"):
        query += " WHERE DonVi=?"
        args.append(user["PhamViDonVi"])
    elif user["MaNhom"] == "hocvien":
        query += " WHERE MaHV=?"
        args.append(user["MaHV"])
    with connect() as connection:
        return [
            row[0]
            for row in connection.cursor()
            .execute(query + " ORDER BY DonVi", *args)
            .fetchall()
        ]


@router.get("/api/certificates")
def certificates(user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc", "kiemtra")
    query = "SELECT g.MaHV,h.HoTen,h.DonVi,g.SoGiay,g.NgayCap FROM GIAYCNBD g JOIN HOCVIEN h ON h.MaHV=g.MaHV"
    args = []
    if user["MaNhom"] in ("canbo", "chiuy"):
        query += " WHERE h.DonVi=?"
        args.append(user["PhamViDonVi"])
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(query + " ORDER BY g.NgayCap DESC", *args)
        )


@router.get("/api/my-profile")
def my_profile(user: dict = Depends(session)):
    role(user, "hocvien")
    with connect() as connection:
        cursor = connection.cursor()
        person = student_row(cursor, user["MaHV"], user)
        sources = all_rows(
            cursor.execute(
                "SELECT d.Id,d.TenDot,d.NamHoc,d.NgayDuyet FROM DSNGUON d "
                "JOIN CT_DSNGUON c ON c.DsNguonId=d.Id WHERE c.MaHV=? AND d.TrangThaiDuyet=3 ORDER BY d.Id DESC",
                user["MaHV"],
            )
        )
        certificate = one_row(
            cursor.execute(
                "SELECT SoGiay,NgayCap FROM GIAYCNBD WHERE MaHV=?", user["MaHV"]
            )
        )
    return dict(
        student=person,
        sources=sources,
        certificate=certificate,
        progress="Đã bồi dưỡng"
        if certificate
        else "Đã vào nguồn"
        if sources
        else "Chưa vào nguồn",
    )


@router.get("/api/students/{code}/results")
def student_results(code: str, user: dict = Depends(session)):
    with transaction() as connection:
        cursor = connection.cursor()
        student_row(cursor, code, user)
        rows = all_rows(
            cursor.execute(
                "SELECT Id,MaHV,NamHoc,HocKy,DiemTB,DiemChiHuy,XepLoaiHT,XepLoaiRL,KyLuatDen FROM KETQUAHTRL WHERE MaHV=? ORDER BY NamHoc DESC,HocKy DESC",
                code,
            )
        )
        locked = used_periods(cursor, code, True)
        referenced = used_periods(cursor, code)
        latest = completed_period()
        for record in rows:
            period = (record["NamHoc"], record["HocKy"])
            record["KyDaKetThuc"] = period <= (latest["NamHoc"], latest["HocKy"])
            record["DaKhoa"] = period in locked or not record["KyDaKetThuc"]
            record["ChoPhepXoa"] = period not in referenced
        audit(cursor, user, "VIEW_RESULTS", "HOCVIEN", code)
        return rows


@router.post("/api/students/{code}/results")
def add_student_result(code: str, data: dict, user: dict = Depends(csrf)):
    with transaction() as connection:
        cursor = connection.cursor()
        require_step(cursor, "1.1", user)
        student_row(cursor, code, user)
        if "MaHV" in data and data["MaHV"] != code:
            fail("Học viên không khớp với đối tượng đang nhập", 409)
        year = value(data, "NamHoc")
        semester = as_int(data, "HocKy")
        if cursor.execute(
            "SELECT 1 FROM KETQUAHTRL WITH (UPDLOCK,HOLDLOCK) WHERE MaHV=? AND NamHoc=? AND HocKy=?",
            code,
            year,
            semester,
        ).fetchone():
            fail("Đã có kết quả học kỳ này. Hãy chọn Sửa ở bản ghi đã có.", 409)
        return perform(cursor, "1.1", {**data, "MaHV": code}, user)


@router.patch("/api/results/{identity}")
def edit_result(identity: int, data: dict, user: dict = Depends(csrf)):
    with transaction() as connection:
        cursor = connection.cursor()
        require_step(cursor, "1.1", user)
        result = one_row(
            cursor.execute(
                "SELECT MaHV,NamHoc,HocKy FROM KETQUAHTRL WITH (UPDLOCK,HOLDLOCK) WHERE Id=?",
                identity,
            )
        )
        if not result:
            fail("Không tìm thấy kết quả học tập", 404)
        student_row(cursor, result["MaHV"], user)
        for key in ("MaHV", "NamHoc", "HocKy"):
            if key in data and str(data[key]).strip() != str(result[key]):
                fail(
                    "Không thể chuyển kết quả đang sửa sang học viên hoặc học kỳ khác",
                    409,
                )
        return perform(cursor, "1.1", {**data, **result}, user)


@router.get("/api/students")
def students(
    q: str = "",
    sort: str = "HoTen",
    direction: str = "asc",
    cohort: str = "",
    unit: str = "",
    user: dict = Depends(session),
):
    columns = ("MaHV", "HoTen", "NgaySinh", "DonVi", "Lop", "KhoaHoc", "TrangThai")
    if sort not in columns or direction not in ("asc", "desc"):
        fail("Tiêu chí sắp xếp không hợp lệ")
    query = "SELECT MaHV,HoTen,NgaySinh,DonVi,Lop,KhoaHoc,Email,TrangThai FROM HOCVIEN WHERE (MaHV LIKE ? OR HoTen LIKE ?)"
    params: list = [f"%{q[:60]}%", f"%{q[:60]}%"]
    if user["MaNhom"] in ("canbo", "chiuy"):
        query += " AND DonVi=?"
        params.append(user["PhamViDonVi"])
    elif user["MaNhom"] == "hocvien":
        query += " AND MaHV=?"
        params.append(user["MaHV"])
    if cohort:
        if not re.fullmatch(r"K[0-9]{2}", cohort):
            fail("Khóa học không hợp lệ")
        query += " AND KhoaHoc=?"
        params.append(cohort)
    if unit:
        query += " AND DonVi=?"
        params.append(text({"DonVi": unit}, "DonVi", 40))
    order = (
        vietnamese_name_order("HoTen", direction.upper())
        if sort == "HoTen"
        else f"{sort} {direction.upper()}"
    )
    query += f" ORDER BY {order}"
    if sort != "MaHV":
        query += ", MaHV"
    with connect() as connection:
        return all_rows(connection.cursor().execute(query, *params))


@router.post("/api/students")
def create_student(data: dict, user: dict = Depends(csrf)):
    role(user, "canbo")
    code = student_code(text(data, "MaHV", 9))
    name, school_class, course, birthday, email = student_details(data)
    unit = user["PhamViDonVi"]
    if not unit or len(unit) > 40:
        fail("Cần đơn vị quản lý hợp lệ")
    checked_unit(unit, course)
    if data.get("DonVi") and data["DonVi"] != unit:
        fail("Chỉ thêm học viên trong đơn vị quản lý", 403)
    with transaction() as connection:
        cursor = connection.cursor()
        school_class = checked_class(cursor, unit, course, school_class)
        if cursor.execute("SELECT 1 FROM HOCVIEN WHERE MaHV=?", code).fetchone():
            fail("Mã học viên đã tồn tại", 409)
        cursor.execute(
            "INSERT HOCVIEN(MaHV,HoTen,DonVi,Lop,KhoaHoc,NgaySinh,Email) VALUES(?,?,?,?,?,?,?)",
            code,
            name,
            unit,
            school_class,
            course,
            birthday,
            email,
        )
        audit(cursor, user, "CREATE", "HOCVIEN", code)
    return {"ok": True, "MaHV": code}


@router.patch("/api/students/{code}")
def edit_student(code: str, data: dict, user: dict = Depends(csrf)):
    role(user, "canbo")
    if "MaHV" in data and data["MaHV"] != code:
        fail("Không thể đổi mã của học viên đang sửa", 409)
    with transaction() as connection:
        cursor = connection.cursor()
        current = student_row(cursor, code, user)
        name, school_class, course, birthday, email = student_details(
            {**data, "MaHV": code}, current
        )
        unit = current["DonVi"]
        checked_unit(unit, course)
        if data.get("DonVi") and data["DonVi"] != unit:
            fail("Không được đổi đơn vị quản lý của học viên", 403)
        school_class = checked_class(cursor, unit, course, school_class)
        cursor.execute(
            "UPDATE HOCVIEN SET HoTen=?,DonVi=?,Lop=?,KhoaHoc=?,NgaySinh=?,Email=? WHERE MaHV=?",
            name,
            unit,
            school_class,
            course,
            birthday,
            email,
            code,
        )
        audit(cursor, user, "UPDATE", "HOCVIEN", code)
    return {"ok": True}


@router.delete("/api/students/{code}")
def delete_student(code: str, user: dict = Depends(csrf)):
    role(user, "canbo")
    try:
        with transaction() as connection:
            cursor = connection.cursor()
            student_row(cursor, code, user)
            cursor.execute("DELETE HOCVIEN WHERE MaHV=?", code)
            audit(cursor, user, "DELETE", "HOCVIEN", code)
    except pyodbc.IntegrityError:
        fail("Học viên đã có dữ liệu liên quan; không thể xóa", 409)
    return {"ok": True}


@router.delete("/api/results/{identity}")
def delete_result(identity: int, user: dict = Depends(csrf)):
    role(user, "canbo")
    with transaction() as connection:
        cursor = connection.cursor()
        require_step(cursor, "1.1", user)
        result = one_row(
            cursor.execute(
                "SELECT k.MaHV,k.NamHoc,k.HocKy,h.DonVi FROM KETQUAHTRL k WITH (UPDLOCK) "
                "JOIN HOCVIEN h ON h.MaHV=k.MaHV WHERE k.Id=?",
                identity,
            )
        )
        if not result or result["DonVi"] != user["PhamViDonVi"]:
            fail("Không tìm thấy kết quả trong đơn vị", 404)
        if (result["NamHoc"], result["HocKy"]) in used_periods(cursor, result["MaHV"]):
            fail("Kết quả đã dùng trong danh sách nguồn, không thể xóa", 409)
        cursor.execute("DELETE KETQUAHTRL WHERE Id=?", identity)
        audit(cursor, user, "DELETE", "KETQUAHTRL", str(identity), result["MaHV"])
    return {"ok": True}


@router.get("/api/source-lists")
def source_lists(user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc", "kiemtra")
    query = "SELECT d.Id,d.TenDot,d.DonVi,d.NamHoc,d.NgayLap,d.HocKyXet,d.NamHocKetQua,d.HocKyKetQua,d.TrangThaiDuyet,d.YKien,d.PhienBan,COUNT(c.Id) AS SoHocVien,STRING_AGG(CONVERT(NVARCHAR(MAX),c.MaHV),N',') AS MaHVList FROM DSNGUON d LEFT JOIN CT_DSNGUON c ON c.DsNguonId=d.Id"
    params = []
    if user["MaNhom"] in ("canbo", "chiuy"):
        query += " WHERE d.DonVi=?"
        params.append(user["PhamViDonVi"])
    elif user["MaNhom"] == "kiemtra":
        query += " WHERE d.TrangThaiDuyet=3"
    query += " GROUP BY d.Id,d.TenDot,d.DonVi,d.NamHoc,d.NgayLap,d.HocKyXet,d.NamHocKetQua,d.HocKyKetQua,d.TrangThaiDuyet,d.YKien,d.PhienBan ORDER BY d.Id DESC"
    with connect() as connection:
        return all_rows(connection.cursor().execute(query, *params))


@router.get("/api/source-lists/{identity}/print", response_class=HTMLResponse)
def print_source_list(identity: int, user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc", "kiemtra")
    with transaction() as connection:
        cursor = connection.cursor()
        source = one_row(
            cursor.execute(
                "SELECT TenDot,DonVi,NamHoc,HocKyXet,NgayLap,NgayDuyet,TrangThaiDuyet,YKien "
                "FROM DSNGUON WHERE Id=?",
                identity,
            )
        )
        if (
            not source
            or (user["MaNhom"] == "kiemtra" and source["TrangThaiDuyet"] != 3)
            or (
                user["MaNhom"] in ("canbo", "chiuy")
                and source["DonVi"] != user["PhamViDonVi"]
            )
        ):
            fail("Không tìm thấy danh sách trong phạm vi được xem", 404)
        students = all_rows(
            cursor.execute(
                "SELECT h.MaHV,h.HoTen,h.Lop FROM CT_DSNGUON c "
                "JOIN HOCVIEN h ON h.MaHV=c.MaHV WHERE c.DsNguonId=? ORDER BY h.MaHV",
                identity,
            )
        )
        audit(cursor, user, "PRINT_DOC", "DSNGUON", str(identity))
    status = {0: "Chờ xét", 2: "Yêu cầu điều chỉnh", 3: "Đã thông qua"}.get(
        source["TrangThaiDuyet"], "Chờ xét"
    )
    rows = "".join(
        f"<tr><td>{index}</td><td>{escape(item['MaHV'])}</td>"
        f"<td>{escape(item['HoTen'])}</td><td>{escape(item['Lop'] or '')}</td></tr>"
        for index, item in enumerate(students, 1)
    )
    note = f"<p>Ý kiến Chi ủy: {escape(source['YKien'])}</p>" if source["YKien"] else ""
    approved = (
        f" · Ngày xét: {escape(str(source['NgayDuyet']))}"
        if source["NgayDuyet"]
        else ""
    )
    return HTMLResponse(
        "<!doctype html><html lang='vi'><meta charset='utf-8'>"
        "<title>Danh sách nguồn phát triển Đảng</title>"
        "<style>body{font:16px Arial;max-width:900px;margin:36px auto;line-height:1.5}"
        "h1{text-align:center;font-size:22px}table{width:100%;border-collapse:collapse}"
        "th,td{border:1px solid #bbb;padding:8px;text-align:left}"
        ".sign{display:flex;justify-content:space-between;margin-top:55px}"
        "@media print{button{display:none}}</style><body>"
        "<h1>DANH SÁCH NGUỒN PHÁT TRIỂN ĐẢNG</h1>"
        f"<p>Đợt: {escape(source['TenDot'])} · Đơn vị: {escape(source['DonVi'])}"
        f" · Năm học: {escape(source['NamHoc'])}</p>"
        f"<p>Ngày lập: {escape(str(source['NgayLap']))} · Trạng thái: {status}{approved}</p>"
        "<table><thead><tr><th>STT</th><th>Mã học viên</th><th>Họ tên</th><th>Lớp</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>{note}"
        "<div class='sign'><span>Người lập<br><em>(Ký, ghi rõ họ tên)</em></span>"
        "<span>Chi ủy<br><em>(Ký, ghi rõ họ tên)</em></span></div>"
        "<p><button onclick='window.print()'>In danh sách</button></p></body></html>",
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'",
        },
    )


@router.patch("/api/source-lists/{identity}")
def edit_source_list(identity: int, data: dict, user: dict = Depends(csrf)):
    role(user, "canbo")
    with transaction() as connection:
        cursor = connection.cursor()
        require_step(cursor, "1.2", user)
        codes = [
            student_code(code.strip())
            for code in text(data, "MaHVList", 20000).split(",")
            if code.strip()
        ]
        if not codes or len(set(codes)) != len(codes):
            fail("Danh sách cần mã học viên không trùng")
        version_hex = data.get("PhienBan")
        if not isinstance(version_hex, str) or not re.fullmatch(
            r"[0-9a-f]{16}", version_hex
        ):
            fail("Thiếu phiên bản danh sách")
        version = bytes.fromhex(version_hex)
        current = one_row(
            cursor.execute(
                "SELECT DonVi,NamHoc,HocKyXet,NamHocKetQua,HocKyKetQua,TrangThaiDuyet,PhienBan FROM DSNGUON WITH (UPDLOCK) WHERE Id=?",
                identity,
            )
        )
        if not current or current["DonVi"] != user["PhamViDonVi"]:
            fail("Không tìm thấy danh sách trong đơn vị", 404)
        if current["TrangThaiDuyet"] == 3:
            fail("Danh sách đã duyệt không thể sửa")
        if current["PhienBan"] != version_hex:
            fail("Danh sách đã được người khác cập nhật; hãy tải lại", 409)
        frozen = (
            (current["NamHocKetQua"], current["HocKyKetQua"])
            if current["NamHocKetQua"]
            else None
        )
        assessment = validate_source_candidates(
            cursor, codes, current["NamHoc"], user, current["HocKyXet"], frozen
        )
        ending = assessment["periods"][0]
        cursor.execute("DELETE CT_DSNGUON WHERE DsNguonId=?", identity)
        cursor.executemany(
            "INSERT CT_DSNGUON(DsNguonId,MaHV) VALUES(?,?)",
            [(identity, code) for code in codes],
        )
        cursor.execute(
            "UPDATE DSNGUON SET TrangThaiDuyet=0,YKien=NULL,NgayDuyet=NULL,NamHocKetQua=?,HocKyKetQua=? WHERE Id=? AND PhienBan=?",
            ending["NamHoc"],
            ending["HocKy"],
            identity,
            version,
        )
        if cursor.rowcount != 1:
            fail("Danh sách đã được người khác cập nhật; hãy tải lại", 409)
        audit(
            cursor, user, "UPDATE", "DSNGUON", str(identity), f"{len(codes)} học viên"
        )
        return {"ok": True, "count": len(codes)}


@router.delete("/api/source-lists/{identity}")
def delete_source_list(identity: int, data: dict, user: dict = Depends(csrf)):
    role(user, "canbo")
    version = data.get("PhienBan")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9a-f]{16}", version):
        fail("Thiếu phiên bản danh sách")
    with transaction() as connection:
        cursor = connection.cursor()
        require_step(cursor, "1.2", user)
        source = one_row(
            cursor.execute(
                "SELECT DonVi,TrangThaiDuyet,PhienBan FROM DSNGUON WITH (UPDLOCK,HOLDLOCK) WHERE Id=?",
                identity,
            )
        )
        if not source or source["DonVi"] != user["PhamViDonVi"]:
            fail("Không tìm thấy danh sách trong đơn vị", 404)
        if source["TrangThaiDuyet"] == 3:
            fail("Danh sách đã duyệt không thể xóa", 409)
        if source["PhienBan"] != version:
            fail("Danh sách đã được người khác cập nhật; hãy tải lại", 409)
        cursor.execute("DELETE CT_DSNGUON WHERE DsNguonId=?", identity)
        cursor.execute(
            "DELETE DSNGUON WHERE Id=? AND PhienBan=?", identity, bytes.fromhex(version)
        )
        if cursor.rowcount != 1:
            fail("Danh sách đã được người khác cập nhật; hãy tải lại", 409)
        audit(cursor, user, "DELETE", "DSNGUON", str(identity))
    return {"ok": True}


@router.get("/api/candidates")
def candidates(
    year: str,
    unit: str | None = None,
    semester: int = 1,
    source: int | None = None,
    user: dict = Depends(session),
):
    role(user, "canbo", "chiuy", "tochuc")
    from ..services.source import assess

    with connect() as connection:
        cursor = connection.cursor()
        frozen = None
        if source is not None:
            record = one_row(
                cursor.execute(
                    "SELECT NamHoc,HocKyXet,DonVi,NamHocKetQua,HocKyKetQua FROM DSNGUON WHERE Id=?",
                    source,
                )
            )
            if (
                not record
                or user["MaNhom"] in ("canbo", "chiuy")
                and record["DonVi"] != user["PhamViDonVi"]
            ):
                fail("Không tìm thấy danh sách trong đơn vị", 404)
            year, semester, unit = record["NamHoc"], record["HocKyXet"], record["DonVi"]
            if record["NamHocKetQua"]:
                frozen = (record["NamHocKetQua"], record["HocKyKetQua"])
        return assess(cursor, year, user, unit, semester, frozen)


@router.post("/api/actions/{code}")
def run_action(code: str, data: dict, user: dict = Depends(csrf)):
    with transaction() as connection:
        return perform(connection.cursor(), code, data, user)
