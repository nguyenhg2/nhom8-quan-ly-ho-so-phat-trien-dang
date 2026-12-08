"""Students, members, results, source lists, and workflow entry points."""

from __future__ import annotations
import re
from datetime import date
from html import escape
import pyodbc
from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from ..repositories.biodata import ENCRYPT
from ..repositories.database import (
    all_rows,
    connect,
    one_row,
    transaction,
    vietnamese_name_order,
)
from ..services.workflow import (
    REVIEW_RANK,
    audit,
    fail,
    perform,
    source_eligible,
    student_row,
    validate_source_candidates,
)
from .auth import csrf, role, session

router = APIRouter()


def submitted_codes(records: list) -> list[str]:
    return sorted(
        {
            str(item.get("MaHV", "")).strip()
            for item in records
            if isinstance(item, dict)
        }
    )


def student_details(data: dict, current: dict | None = None) -> tuple:
    """Validate editable identity fields; omitted fields retain their values."""
    current = current or {}
    name = str(data.get("HoTen", current.get("HoTen")) or "").strip()

    def optional(key: str) -> str | None:
        value = data.get(key, current.get(key))
        if value is None:
            return None
        return str(value).strip() or None

    school_class = optional("Lop")
    course = optional("KhoaHoc")
    email = optional("Email")
    birth = optional("NgaySinh")
    try:
        birthday = date.fromisoformat(birth) if birth else None
    except ValueError:
        fail("Ngày sinh không hợp lệ")
    if (
        not name
        or len(name) > 100
        or school_class
        and len(school_class) > 40
        or course
        and len(course) > 20
        or email
        and (len(email) > 150 or "@" not in email)
        or birthday
        and birthday > date.today()
    ):
        fail("Thông tin học viên không hợp lệ")
    return name, school_class, course, birthday, email


@router.get("/api/students")
def students(
    q: str = "",
    sort: str = "HoTen",
    direction: str = "asc",
    user: dict = Depends(session),
):
    columns = {
        key: key
        for key in ("MaHV", "HoTen", "NgaySinh", "DonVi", "Lop", "KhoaHoc", "TrangThai")
    }
    if sort not in columns or direction not in ("asc", "desc"):
        fail("Tiêu chí sắp xếp không hợp lệ")
    query = "SELECT TOP 200 MaHV,HoTen,NgaySinh,DonVi,Lop,KhoaHoc,Email,TrangThai FROM HOCVIEN WHERE (MaHV LIKE ? OR HoTen LIKE ?)"
    params: list = [f"%{q[:60]}%", f"%{q[:60]}%"]
    if user["MaNhom"] in ("canbo", "chiuy"):
        query += " AND DonVi=?"
        params.append(user["PhamViDonVi"])
    if user["MaNhom"] == "hocvien":
        query += " AND MaHV=?"
        params.append(user["MaHV"])
    order = (
        vietnamese_name_order("HoTen", direction.upper())
        if sort == "HoTen"
        else f"{columns[sort]} {direction.upper()}"
    )
    query += f" ORDER BY {order}"
    if sort != "MaHV":
        query += ", MaHV"
    with connect() as connection:
        return all_rows(connection.cursor().execute(query, *params))


@router.post("/api/students")
def create_student(data: dict, user: dict = Depends(csrf)):
    role(user, "canbo", "quantri")
    code = str(data.get("MaHV", "")).strip()
    if not re.fullmatch(r"202[0-9]{6}", code):
        fail("Mã học viên phải có 9 chữ số và bắt đầu bằng 202")
    name, school_class, course, birthday, email = student_details(data)
    unit = (
        user["PhamViDonVi"]
        if user["MaNhom"] == "canbo"
        else str(data.get("DonVi") or "").strip()
    )
    if not unit or len(unit) > 40:
        fail("Cần đơn vị quản lý hợp lệ")
    with transaction() as connection:
        cursor = connection.cursor()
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


@router.post("/api/students/bulk")
def bulk_students(data: dict, user: dict = Depends(csrf)):
    role(user, "canbo")
    records = data.get("rows")
    if not isinstance(records, list) or not 1 <= len(records) <= 1000:
        fail("Tệp cần từ 1 đến 1.000 dòng")
    prepared, errors, seen = [], [], set()
    with transaction() as connection:
        cursor = connection.cursor()
        codes = submitted_codes(records) or [""]
        existing = {
            row[0]
            for row in cursor.execute(
                f"SELECT MaHV FROM HOCVIEN WITH (UPDLOCK,HOLDLOCK) WHERE MaHV IN ({','.join('?' for _ in codes)})",
                *codes,
            )
        }
        for number, item in enumerate(records, 1):
            try:
                if not isinstance(item, dict):
                    raise TypeError
                code = str(item["MaHV"]).strip()
                name = str(item["HoTen"]).strip()
                unit = str(item.get("DonVi") or user["PhamViDonVi"]).strip()
                school_class = str(item.get("Lop") or "").strip() or None
                year = str(item.get("KhoaHoc") or "").strip() or None
                email = str(item.get("Email") or "").strip() or None
                birthday = (
                    date.fromisoformat(item["NgaySinh"])
                    if item.get("NgaySinh")
                    else None
                )
                if (
                    not re.fullmatch(r"202[0-9]{6}", code)
                    or not name
                    or len(name) > 100
                    or unit != user["PhamViDonVi"]
                    or school_class
                    and len(school_class) > 40
                    or year
                    and len(year) > 20
                    or email
                    and (len(email) > 150 or "@" not in email)
                    or birthday
                    and birthday > date.today()
                    or code in seen
                    or code in existing
                ):
                    raise ValueError
                prepared.append(
                    (
                        code,
                        name,
                        user["PhamViDonVi"],
                        school_class,
                        year,
                        birthday,
                        email,
                    )
                )
                seen.add(code)
            except (KeyError, TypeError, ValueError):
                errors.append(
                    {
                        "row": number,
                        "MaHV": item.get("MaHV", "") if isinstance(item, dict) else "",
                        "error": "Dữ liệu sai hoặc mã học viên đã tồn tại",
                    }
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
    return {"saved": len(prepared), "errors": errors}


@router.patch("/api/students/{code}")
def edit_student(code: str, data: dict, user: dict = Depends(csrf)):
    role(user, "canbo", "quantri")
    with transaction() as connection:
        cursor = connection.cursor()
        if user["MaNhom"] == "canbo":
            current = student_row(cursor, code, user)
        else:
            current = one_row(
                cursor.execute(
                    "SELECT HoTen,NgaySinh,DonVi,Lop,KhoaHoc,Email FROM HOCVIEN WITH (UPDLOCK) WHERE MaHV=?",
                    code,
                )
            )
            if not current:
                fail("Không tìm thấy học viên", 404)
        name, school_class, course, birthday, email = student_details(data, current)
        unit = (
            current["DonVi"]
            if user["MaNhom"] == "canbo"
            else str(data.get("DonVi", current["DonVi"]) or "").strip()
        )
        if not unit or len(unit) > 40:
            fail("Cần đơn vị quản lý hợp lệ")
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
    role(user, "canbo", "quantri")
    try:
        with transaction() as connection:
            cursor = connection.cursor()
            if user["MaNhom"] == "canbo":
                student_row(cursor, code, user)
            elif not cursor.execute(
                "SELECT 1 FROM HOCVIEN WHERE MaHV=?", code
            ).fetchone():
                fail("Không tìm thấy học viên", 404)
            cursor.execute("DELETE HOCVIEN WHERE MaHV=?", code)
            audit(cursor, user, "DELETE", "HOCVIEN", code)
    except pyodbc.IntegrityError:
        fail("Học viên đã có dữ liệu liên quan; không thể xóa", 409)
    return {"ok": True}


@router.get("/api/members")
def members(
    q: str = "",
    sort: str = "HoTen",
    direction: str = "asc",
    user: dict = Depends(session),
):
    role(user, "canbo", "chiuy", "tochuc", "quantri")
    columns = {
        key: key for key in ("MaDV", "HoTen", "DonVi", "TrangThai", "NgayChinhThuc")
    }
    if sort not in columns or direction not in ("asc", "desc"):
        fail("Tiêu chí sắp xếp không hợp lệ")
    query = (
        "SELECT TOP 200 MaDV,HoTen,DonVi,TrangThai,NgayChinhThuc,NgayBatDauCungHoc "
        "FROM DANGVIEN WHERE (MaDV LIKE ? OR HoTen LIKE ?)"
    )
    params = [f"%{q[:60]}%", f"%{q[:60]}%"]
    if user["MaNhom"] in ("canbo", "chiuy"):
        query += " AND DonVi=?"
        params.append(user["PhamViDonVi"])
    order = (
        vietnamese_name_order("HoTen", direction.upper())
        if sort == "HoTen"
        else f"{columns[sort]} {direction.upper()}"
    )
    query += f" ORDER BY {order}"
    if sort != "MaDV":
        query += ", MaDV"
    with connect() as connection:
        return all_rows(connection.cursor().execute(query, *params))


@router.post("/api/members")
def create_member(data: dict, user: dict = Depends(csrf)):
    role(user, "chiuy", "quantri")
    code = str(data.get("MaDV", "")).strip()
    name = str(data.get("HoTen", "")).strip()
    if not re.fullmatch(r"[A-Z0-9-]{3,20}", code) or not name:
        fail("Cần mã đảng viên hợp lệ và họ tên")
    try:
        official = date.fromisoformat(data["NgayChinhThuc"])
        together = date.fromisoformat(data["NgayBatDauCungHoc"])
    except (KeyError, TypeError, ValueError):
        fail("Cần ngày chính thức và ngày bắt đầu cùng học tập")
    unit = (
        user["PhamViDonVi"]
        if user["MaNhom"] == "chiuy"
        else str(data.get("DonVi") or "").strip()
    )
    if not unit or len(unit) > 40:
        fail("Cần đơn vị quản lý hợp lệ")
    with transaction() as connection:
        cursor = connection.cursor()
        if cursor.execute("SELECT 1 FROM DANGVIEN WHERE MaDV=?", code).fetchone():
            fail("Mã đảng viên đã tồn tại", 409)
        cursor.execute(
            "INSERT DANGVIEN(MaDV,HoTen,DonVi,NgayChinhThuc,NgayBatDauCungHoc,TrangThai) VALUES(?,?,?,?,?,N'Chính thức')",
            code,
            name,
            unit,
            official,
            together,
        )
        audit(cursor, user, "CREATE", "DANGVIEN", code)
    return {"ok": True, "MaDV": code}


@router.patch("/api/members/{code}")
def edit_member(code: str, data: dict, user: dict = Depends(csrf)):
    role(user, "chiuy", "quantri")
    name = str(data.get("HoTen", "")).strip()
    if not name:
        fail("Họ tên không được để trống")
    with transaction() as connection:
        cursor = connection.cursor()
        current = one_row(
            cursor.execute(
                "SELECT DonVi,NgayChinhThuc,NgayBatDauCungHoc FROM DANGVIEN WHERE MaDV=?",
                code,
            )
        )
        if not current or (
            user["MaNhom"] == "chiuy" and current["DonVi"] != user["PhamViDonVi"]
        ):
            fail("Không tìm thấy đảng viên trong phạm vi được sửa", 404)
        try:
            official = date.fromisoformat(
                data.get("NgayChinhThuc") or current["NgayChinhThuc"]
            )
            together = date.fromisoformat(
                data.get("NgayBatDauCungHoc") or current["NgayBatDauCungHoc"]
            )
        except (TypeError, ValueError):
            fail("Ngày chính thức hoặc ngày cùng học tập không hợp lệ")
        unit = (
            current["DonVi"]
            if user["MaNhom"] == "chiuy"
            else str(data.get("DonVi", current["DonVi"]) or "").strip()
        )
        if not unit or len(unit) > 40:
            fail("Cần đơn vị quản lý hợp lệ")
        cursor.execute(
            "UPDATE DANGVIEN SET HoTen=?,DonVi=?,NgayChinhThuc=?,NgayBatDauCungHoc=? WHERE MaDV=?",
            name,
            unit,
            official,
            together,
            code,
        )
        if cursor.rowcount != 1:
            fail("Không tìm thấy đảng viên trong đơn vị", 404)
        audit(cursor, user, "UPDATE", "DANGVIEN", code)
    return {"ok": True}


@router.delete("/api/members/{code}")
def delete_member(code: str, user: dict = Depends(csrf)):
    role(user, "chiuy", "quantri")
    try:
        with transaction() as connection:
            cursor = connection.cursor()
            member = one_row(
                cursor.execute(
                    "SELECT MaHV,DonVi FROM DANGVIEN WHERE MaDV=?",
                    code,
                )
            )
            if not member or (
                user["MaNhom"] == "chiuy" and member["DonVi"] != user["PhamViDonVi"]
            ):
                fail("Không tìm thấy đảng viên trong đơn vị", 404)
            if member["MaHV"]:
                fail("Đảng viên đã gắn hồ sơ kết nạp; không thể xóa", 409)
            cursor.execute("DELETE DANGVIEN WHERE MaDV=?", code)
            audit(cursor, user, "DELETE", "DANGVIEN", code)
    except pyodbc.IntegrityError:
        fail("Đảng viên đã được ghi trong hồ sơ; không thể xóa", 409)
    return {"ok": True}


@router.post("/api/results/bulk")
def bulk_results(data: dict, user: dict = Depends(csrf)):
    role(user, "canbo")
    records = data.get("rows")
    if not isinstance(records, list) or not 1 <= len(records) <= 1000:
        fail("Tệp cần từ 1 đến 1.000 dòng")
    prepared, errors, seen = [], [], set()
    with transaction() as connection:
        cursor = connection.cursor()
        codes = submitted_codes(records) or [""]
        allowed = {
            row[0]: bool(row[1])
            for row in cursor.execute(
                "SELECT h.MaHV,c.MaHV FROM HOCVIEN h "
                "LEFT JOIN HOSOKETTHUC c ON c.MaHV=h.MaHV "
                f"WHERE h.DonVi=? AND h.MaHV IN ({','.join('?' for _ in codes)})",
                user["PhamViDonVi"],
                *codes,
            )
        }
        for number, item in enumerate(records, 1):
            try:
                student = str(item["MaHV"]).strip()
                year = str(item["NamHoc"]).strip()
                semester = int(item["HocKy"])
                score = float(item["DiemTB"])
                training = str(item["XepLoaiRL"]).strip()
                academic = str(item["XepLoaiHT"]).strip()
                discipline = (
                    date.fromisoformat(item["KyLuatDen"])
                    if item.get("KyLuatDen")
                    else None
                )
                has_due = "KyLuatDen" in item
                has_discipline = "HinhThucKyLuat" in item
                discipline_text = str(item.get("HinhThucKyLuat") or "").strip() or None
                key = (student, year, semester)
                if (
                    not student
                    or not year
                    or semester not in (1, 2)
                    or not 0 <= score <= 10
                    or not academic
                    or training not in ("Yếu", "Trung bình", "Khá", "Tốt", "Xuất sắc")
                    or discipline_text is not None
                    and len(discipline_text) > 300
                    or key in seen
                ):
                    raise ValueError
                if student not in allowed:
                    raise ValueError
                if (discipline_text or discipline) and allowed[student]:
                    raise ValueError
                prepared.append(
                    (
                        student,
                        year,
                        semester,
                        score,
                        academic,
                        training,
                        discipline,
                        discipline_text,
                        has_due,
                        has_discipline,
                    )
                )
                seen.add(key)
            except (KeyError, TypeError, ValueError):
                errors.append(
                    {
                        "row": number,
                        "MaHV": (
                            str(item.get("MaHV", "")) if isinstance(item, dict) else ""
                        ),
                        "error": "Dữ liệu sai, trùng hoặc học viên ngoài đơn vị",
                    }
                )
        cursor.execute("OPEN SYMMETRIC KEY HoSoAES DECRYPTION BY CERTIFICATE HoSoCert")
        try:
            for (
                student,
                year,
                semester,
                score,
                academic,
                training,
                discipline,
                discipline_text,
                has_due,
                has_discipline,
            ) in prepared:
                existing = cursor.execute(
                    "SELECT Id FROM KETQUAHTRL WHERE MaHV=? AND NamHoc=? AND HocKy=?",
                    student,
                    year,
                    semester,
                ).fetchone()
                if existing:
                    updates = ["DiemTB=?", "XepLoaiHT=?", "XepLoaiRL=?"]
                    params = [score, academic, training]
                    if has_due:
                        updates.append("KyLuatDen=?")
                        params.append(discipline)
                    if has_discipline:
                        updates.append(f"HinhThucKyLuat={ENCRYPT}")
                        params.extend((discipline_text, student))
                    cursor.execute(
                        f"UPDATE KETQUAHTRL SET {','.join(updates)} WHERE Id=?",
                        *params,
                        existing[0],
                    )
                else:
                    cursor.execute(
                        f"INSERT KETQUAHTRL(MaHV,NamHoc,HocKy,DiemTB,XepLoaiHT,XepLoaiRL,KyLuatDen,HinhThucKyLuat) VALUES(?,?,?,?,?,?,?,{ENCRYPT})",
                        student,
                        year,
                        semester,
                        score,
                        academic,
                        training,
                        discipline,
                        discipline_text,
                        student,
                    )
        finally:
            cursor.execute("CLOSE SYMMETRIC KEY HoSoAES")
        audit(
            cursor,
            user,
            "BULK_RESULTS",
            "KETQUAHTRL",
            str(len(prepared)),
            f"{len(errors)} dòng lỗi",
        )
        if errors:
            cursor.execute(
                "INSERT SUKIENGIAMSAT(NguoiDungId,LoaiSuKien,MucDo,NoiDung) VALUES(?,N'Dữ liệu nhập lỗi',1,?)",
                user["Id"],
                f"Nhập kết quả theo lô có {len(errors)} dòng sai",
            )
    return {"saved": len(prepared), "errors": errors}


@router.delete("/api/results/{identity}")
def delete_result(identity: int, user: dict = Depends(csrf)):
    role(user, "canbo")
    with transaction() as connection:
        cursor = connection.cursor()
        result = one_row(
            cursor.execute(
                "SELECT k.MaHV,k.NamHoc,h.DonVi FROM KETQUAHTRL k WITH (UPDLOCK) "
                "JOIN HOCVIEN h ON h.MaHV=k.MaHV WHERE k.Id=?",
                identity,
            )
        )
        if not result or result["DonVi"] != user["PhamViDonVi"]:
            fail("Không tìm thấy kết quả trong đơn vị", 404)
        if cursor.execute(
            "SELECT 1 FROM HOSOKETTHUC WHERE MaHV=?", result["MaHV"]
        ).fetchone():
            fail("Hồ sơ đã đóng; không thể xóa kết quả học tập", 409)
        if (
            cursor.execute(
                "SELECT 1 FROM CT_DSNGUON c JOIN DSNGUON d ON d.Id=c.DsNguonId "
                "WHERE c.MaHV=? AND d.NamHoc=?",
                result["MaHV"],
                result["NamHoc"],
            ).fetchone()
            or cursor.execute(
                "SELECT 1 FROM YEUCAUDIEUCHINH WHERE BangKetQua=N'KETQUAHTRL' AND KhoaKetQua=?",
                identity,
            ).fetchone()
        ):
            fail("Kết quả đã dùng trong danh sách nguồn hoặc yêu cầu thu thập", 409)
        cursor.execute("DELETE KETQUAHTRL WHERE Id=?", identity)
        audit(cursor, user, "DELETE", "KETQUAHTRL", str(identity), result["MaHV"])
    return {"ok": True}


@router.get("/api/source-lists")
def source_lists(user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc")
    query = "SELECT d.Id,d.TenDot,d.DonVi,d.NamHoc,d.NgayLap,d.TrangThaiDuyet,d.YKien,d.PhienBan,COUNT(c.Id) AS SoHocVien,STRING_AGG(CONVERT(NVARCHAR(MAX),c.MaHV),N',') AS MaHVList FROM DSNGUON d LEFT JOIN CT_DSNGUON c ON c.DsNguonId=d.Id"
    params = []
    if user["MaNhom"] != "tochuc":
        query += " WHERE d.DonVi=?"
        params.append(user["PhamViDonVi"])
    query += " GROUP BY d.Id,d.TenDot,d.DonVi,d.NamHoc,d.NgayLap,d.TrangThaiDuyet,d.YKien,d.PhienBan ORDER BY d.Id DESC"
    with connect() as connection:
        return all_rows(connection.cursor().execute(query, *params))


@router.get("/api/source-lists/{identity}/print", response_class=HTMLResponse)
def print_source_list(identity: int, user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc")
    with transaction() as connection:
        cursor = connection.cursor()
        source = one_row(
            cursor.execute(
                "SELECT TenDot,DonVi,NamHoc,NgayLap,NgayDuyet,TrangThaiDuyet,YKien "
                "FROM DSNGUON WHERE Id=?",
                identity,
            )
        )
        if not source or (
            user["MaNhom"] != "tochuc" and source["DonVi"] != user["PhamViDonVi"]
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
    note = f"<p>Ý kiến chi ủy: {escape(source['YKien'])}</p>" if source["YKien"] else ""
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
    with transaction() as connection:
        return update_source_list(connection.cursor(), identity, data, user)


def update_source_list(cursor, identity: int, data: dict, user: dict):
    role(user, "canbo")
    codes = [
        code.strip()
        for code in str(data.get("MaHVList", "")).split(",")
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
            "SELECT DonVi,NamHoc,TrangThaiDuyet,PhienBan FROM DSNGUON WITH (UPDLOCK) WHERE Id=?",
            identity,
        )
    )
    if not current or current["DonVi"] != user["PhamViDonVi"]:
        fail("Không tìm thấy danh sách trong đơn vị", 404)
    if current["TrangThaiDuyet"] == 3:
        fail("Danh sách đã duyệt không thể sửa")
    if current["PhienBan"] != version_hex:
        fail("Danh sách đã được người khác cập nhật; hãy tải lại", 409)
    validate_source_candidates(cursor, codes, current["NamHoc"], user)
    cursor.execute("DELETE CT_DSNGUON WHERE DsNguonId=?", identity)
    cursor.executemany(
        "INSERT CT_DSNGUON(DsNguonId,MaHV) VALUES(?,?)",
        [(identity, code) for code in codes],
    )
    cursor.execute(
        "UPDATE DSNGUON SET TrangThaiDuyet=0,YKien=NULL,NgayDuyet=NULL WHERE Id=? AND PhienBan=?",
        identity,
        version,
    )
    if cursor.rowcount != 1:
        fail("Danh sách đã được người khác cập nhật; hãy tải lại", 409)
    audit(cursor, user, "UPDATE", "DSNGUON", str(identity), f"{len(codes)} học viên")
    return {"ok": True, "count": len(codes)}


@router.delete("/api/source-lists/{identity}")
def delete_source_list(identity: int, data: dict, user: dict = Depends(csrf)):
    role(user, "canbo")
    version = data.get("PhienBan")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9a-f]{16}", version):
        fail("Thiếu phiên bản danh sách")
    with transaction() as connection:
        cursor = connection.cursor()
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
def candidates(year: str, user: dict = Depends(session)):
    role(user, "canbo")
    with connect() as connection:
        cursor = connection.cursor()
        criteria = one_row(
            cursor.execute(
                "SELECT TOP 1 DiemToiThieu,DiemChiHuyToiThieu,XepLoaiRLToiThieu,BieuThuc FROM TIEUCHIXET WHERE NamHoc=? AND TrangThaiDuyet=3 ORDER BY Id DESC",
                year,
            )
        )
        if not criteria:
            return {"criteria": None, "items": []}
        records = all_rows(
            cursor.execute(
                "SELECT h.MaHV,h.HoTen,h.DonVi,k.DiemTB,k.DiemChiHuy,k.XepLoaiRL,k.KyLuatDen "
                "FROM HOCVIEN h JOIN KETQUAHTRL k ON k.MaHV=h.MaHV "
                "LEFT JOIN HOSOKETTHUC closed ON closed.MaHV=h.MaHV "
                "WHERE closed.MaHV IS NULL AND h.DonVi=? AND k.NamHoc=? "
                "AND k.HocKy=(SELECT MAX(k2.HocKy) FROM KETQUAHTRL k2 WHERE k2.MaHV=h.MaHV AND k2.NamHoc=k.NamHoc) "
                "ORDER BY k.DiemTB DESC",
                user["PhamViDonVi"],
                year,
            )
        )
    for record in records:
        record["eligible"] = source_eligible(record, criteria)
    records.sort(
        key=lambda item: (
            -item["DiemTB"],
            -(item["DiemChiHuy"] or 0),
            -REVIEW_RANK.get(item["XepLoaiRL"], -1),
            item["MaHV"],
        )
    )
    return {"criteria": criteria, "items": records}


@router.post("/api/actions/{code}")
def run_action(code: str, data: dict, user: dict = Depends(csrf)):
    with transaction() as connection:
        return perform(connection.cursor(), code, data, user)
