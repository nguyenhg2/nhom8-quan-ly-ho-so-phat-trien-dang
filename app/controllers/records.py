"""Students, dossiers, workflow actions, attachments, and offline sync."""

from __future__ import annotations
import hashlib
import json
import re
import uuid
from datetime import date
from html import escape
import pyodbc
from fastapi import Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from ..repositories.biodata import ENCRYPT, read_biodata
from ..config import ROOT
from ..repositories.database import all_rows, connect, one_row, transaction
from ..services.workflow import (
    REVIEW_RANK,
    audit,
    fail,
    perform,
    source_eligible,
    student_row,
    validate_source_candidates,
)
from fastapi import APIRouter
from .auth import csrf, role, session

router = APIRouter()


@router.get("/api/students")
def students(q: str = "", user: dict = Depends(session)):
    query = "SELECT TOP 200 MaHV,HoTen,DonVi,Lop,KhoaHoc,TrangThai FROM HOCVIEN WHERE (MaHV LIKE ? OR HoTen LIKE ?)"
    params: list = [f"%{q[:60]}%", f"%{q[:60]}%"]
    if user["MaNhom"] in ("canbo", "chiuy"):
        query += " AND DonVi=?"
        params.append(user["PhamViDonVi"])
    if user["MaNhom"] == "hocvien":
        query += " AND MaHV=?"
        params.append(user["MaHV"])
    query += " ORDER BY MaHV"
    with connect() as connection:
        return all_rows(connection.cursor().execute(query, *params))


@router.post("/api/students")
def create_student(data: dict, user: dict = Depends(csrf)):
    role(user, "canbo")
    code = str(data.get("MaHV", "")).strip()
    name = str(data.get("HoTen", "")).strip()
    if not re.fullmatch(r"[A-Z0-9-]{3,20}", code) or not name:
        fail("Cần mã học viên hợp lệ và họ tên")
    with transaction() as connection:
        cursor = connection.cursor()
        if cursor.execute("SELECT 1 FROM HOCVIEN WHERE MaHV=?", code).fetchone():
            fail("Mã học viên đã tồn tại", 409)
        cursor.execute(
            "INSERT HOCVIEN(MaHV,HoTen,DonVi,Lop,KhoaHoc,NgaySinh) VALUES(?,?,?,?,?,?)",
            code,
            name,
            user["PhamViDonVi"],
            data.get("Lop"),
            data.get("KhoaHoc"),
            data.get("NgaySinh"),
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
                    not re.fullmatch(r"[A-Z0-9-]{3,20}", code)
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
                    or cursor.execute(
                        "SELECT 1 FROM HOCVIEN WITH(UPDLOCK,HOLDLOCK) WHERE MaHV=?",
                        code,
                    ).fetchone()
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
    role(user, "canbo")
    with transaction() as connection:
        cursor = connection.cursor()
        student_row(cursor, code, user)
        name = str(data.get("HoTen", "")).strip()
        if not name:
            fail("Họ tên không được để trống")
        cursor.execute(
            "UPDATE HOCVIEN SET HoTen=?,Lop=?,KhoaHoc=? WHERE MaHV=?",
            name,
            data.get("Lop"),
            data.get("KhoaHoc"),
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


@router.get("/api/members")
def members(user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc")
    with connect() as connection:
        if user["MaNhom"] in ("canbo", "chiuy"):
            return all_rows(
                connection.cursor().execute(
                    "SELECT MaDV,HoTen,DonVi,TrangThai,NgayChinhThuc FROM DANGVIEN WHERE DonVi=? ORDER BY MaDV",
                    user["PhamViDonVi"],
                )
            )
        return all_rows(
            connection.cursor().execute(
                "SELECT MaDV,HoTen,DonVi,TrangThai,NgayChinhThuc FROM DANGVIEN ORDER BY MaDV"
            )
        )


@router.post("/api/members")
def create_member(data: dict, user: dict = Depends(csrf)):
    role(user, "chiuy")
    code = str(data.get("MaDV", "")).strip()
    name = str(data.get("HoTen", "")).strip()
    if not re.fullmatch(r"[A-Z0-9-]{3,20}", code) or not name:
        fail("Cần mã đảng viên hợp lệ và họ tên")
    try:
        official = date.fromisoformat(data["NgayChinhThuc"])
        together = date.fromisoformat(data["NgayBatDauCungHoc"])
    except (KeyError, TypeError, ValueError):
        fail("Cần ngày chính thức và ngày bắt đầu cùng học tập")
    with transaction() as connection:
        cursor = connection.cursor()
        if cursor.execute("SELECT 1 FROM DANGVIEN WHERE MaDV=?", code).fetchone():
            fail("Mã đảng viên đã tồn tại", 409)
        cursor.execute(
            "INSERT DANGVIEN(MaDV,HoTen,DonVi,NgayChinhThuc,NgayBatDauCungHoc,TrangThai) VALUES(?,?,?,?,?,N'Chính thức')",
            code,
            name,
            user["PhamViDonVi"],
            official,
            together,
        )
        audit(cursor, user, "CREATE", "DANGVIEN", code)
    return {"ok": True, "MaDV": code}


@router.patch("/api/members/{code}")
def edit_member(code: str, data: dict, user: dict = Depends(csrf)):
    role(user, "chiuy")
    name = str(data.get("HoTen", "")).strip()
    if not name:
        fail("Họ tên không được để trống")
    with transaction() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE DANGVIEN SET HoTen=? WHERE MaDV=? AND DonVi=?",
            name,
            code,
            user["PhamViDonVi"],
        )
        if cursor.rowcount != 1:
            fail("Không tìm thấy đảng viên trong đơn vị", 404)
        audit(cursor, user, "UPDATE", "DANGVIEN", code)
    return {"ok": True}


@router.delete("/api/members/{code}")
def delete_member(code: str, user: dict = Depends(csrf)):
    role(user, "chiuy")
    try:
        with transaction() as connection:
            cursor = connection.cursor()
            member = one_row(
                cursor.execute(
                    "SELECT MaHV FROM DANGVIEN WHERE MaDV=? AND DonVi=?",
                    code,
                    user["PhamViDonVi"],
                )
            )
            if not member:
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
                person = one_row(
                    cursor.execute("SELECT DonVi FROM HOCVIEN WHERE MaHV=?", student)
                )
                if not person or person["DonVi"] != user["PhamViDonVi"]:
                    raise ValueError
                if (discipline_text or discipline) and cursor.execute(
                    "SELECT 1 FROM HOSOKETTHUC WHERE MaHV=?", student
                ).fetchone():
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
                "WHERE h.DonVi=? AND k.NamHoc=? AND k.HocKy=(SELECT MAX(k2.HocKy) FROM KETQUAHTRL k2 WHERE k2.MaHV=h.MaHV AND k2.NamHoc=k.NamHoc) "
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


OFFLINE_STEPS = {
    "1.2",
    "1.4",
    "1.5",
    "1.6",
    "2.1",
    "2.3",
    "2.5",
    "2.8",
    "3.1",
    "3.2",
    "3.3",
}


@router.post("/api/offline-sync")
def offline_sync(packet: dict, user: dict = Depends(csrf)):
    code, client_id, data = packet.get("code"), packet.get("id"), packet.get("data")
    if (
        not isinstance(code, str)
        or code not in OFFLINE_STEPS | {"source-update"}
        or not isinstance(client_id, str)
        or not re.fullmatch(r"[0-9a-f-]{36}", client_id)
        or not isinstance(data, dict)
    ):
        fail("Gói đồng bộ không hợp lệ")
    version = None
    if code == "source-update":
        source_id = data.get("DsNguonId")
        version_hex = data.get("PhienBan")
        if (
            not isinstance(source_id, int)
            or isinstance(source_id, bool)
            or source_id <= 0
            or not isinstance(version_hex, str)
            or not re.fullmatch(r"[0-9a-f]{16}", version_hex)
        ):
            fail("Gói đồng bộ không hợp lệ")
        version = bytes.fromhex(version_hex)
    payload_hash = hashlib.sha256(
        json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    try:
        with transaction() as connection:
            cursor = connection.cursor()
            existing = one_row(
                cursor.execute(
                    "SELECT NguoiDungId,LoaiTacVu,TrangThai,DuLieu,Loi FROM HANGDOIDONGBO WHERE ClientId=?",
                    client_id,
                )
            )
            if existing:
                if (
                    existing["NguoiDungId"] != user["Id"]
                    or existing["LoaiTacVu"] != code
                    or existing["DuLieu"] != payload_hash
                ):
                    fail("Mã thao tác đã được dùng cho nội dung khác", 409)
                if existing["TrangThai"] == "Đã áp dụng":
                    return {"ok": True, "duplicate": True}
                fail(existing["Loi"] or "Thao tác đang xung đột", 409)
            cursor.execute(
                "INSERT HANGDOIDONGBO(NguoiDungId,LoaiTacVu,DuLieu,PhienBanGoc,TrangThai,ClientId) VALUES(?,?,?,?,N'Đang xử lý',?)",
                user["Id"],
                code,
                payload_hash,
                version,
                client_id,
            )
            result = (
                update_source_list(cursor, data["DsNguonId"], data, user)
                if code == "source-update"
                else perform(cursor, code, data, user)
            )
            cursor.execute(
                "UPDATE HANGDOIDONGBO SET TrangThai=N'Đã áp dụng' WHERE ClientId=?",
                client_id,
            )
            return {"ok": True, "result": result}
    except HTTPException as error:
        if error.status_code == 409 and "Mã thao tác" in str(error.detail):
            raise
        with transaction() as connection:
            cursor = connection.cursor()
            if not cursor.execute(
                "SELECT 1 FROM HANGDOIDONGBO WHERE ClientId=?", client_id
            ).fetchone():
                cursor.execute(
                    "INSERT HANGDOIDONGBO(NguoiDungId,LoaiTacVu,DuLieu,PhienBanGoc,TrangThai,ClientId,Loi) VALUES(?,?,?,?,N'Xung đột',?,?)",
                    user["Id"],
                    code,
                    payload_hash,
                    version,
                    client_id,
                    str(error.detail)[:500],
                )
                audit(
                    cursor,
                    user,
                    "SYNC_CONFLICT",
                    "HANGDOIDONGBO",
                    client_id,
                    str(error.detail)[:500],
                )
        fail("Thao tác cần cán bộ xem lại: " + str(error.detail), 409)


@router.get("/api/offline-sync")
def offline_sync_history(user: dict = Depends(session)):
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                "SELECT TOP 100 ClientId,LoaiTacVu,TrangThai,Loi,NgayTao FROM HANGDOIDONGBO WHERE NguoiDungId=? ORDER BY Id DESC",
                user["Id"],
            )
        )


@router.get("/api/offline-conflicts")
def offline_conflicts(user: dict = Depends(session)):
    role(user, "canbo", "tochuc")
    scope = " AND u.PhamViDonVi=?" if user["MaNhom"] == "canbo" else ""
    params = [user["PhamViDonVi"]] if scope else []
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                "SELECT TOP 100 q.ClientId,q.LoaiTacVu,q.Loi,q.NgayTao,u.TenDangNhap "
                "FROM HANGDOIDONGBO q JOIN NGUOIDUNG u ON u.Id=q.NguoiDungId "
                "WHERE q.TrangThai=N'Xung đột'" + scope + " ORDER BY q.Id DESC",
                *params,
            )
        )


@router.post("/api/offline-conflicts/{client_id}/review")
def review_offline_conflict(client_id: str, data: dict, user: dict = Depends(csrf)):
    role(user, "canbo", "tochuc")
    reason = str(data.get("LyDoXuLy", "")).strip()
    if not reason or len(reason) > 500:
        fail("Cần lý do xử lý tối đa 500 ký tự")
    with transaction() as connection:
        cursor = connection.cursor()
        conflict = one_row(
            cursor.execute(
                "SELECT q.TrangThai,u.PhamViDonVi FROM HANGDOIDONGBO q WITH (UPDLOCK) "
                "JOIN NGUOIDUNG u ON u.Id=q.NguoiDungId WHERE q.ClientId=?",
                client_id,
            )
        )
        if not conflict or (
            user["MaNhom"] == "canbo" and conflict["PhamViDonVi"] != user["PhamViDonVi"]
        ):
            fail("Không tìm thấy xung đột trong phạm vi quản lý", 404)
        if conflict["TrangThai"] != "Xung đột":
            fail("Thao tác này đã được xem xét", 409)
        cursor.execute(
            "UPDATE HANGDOIDONGBO SET TrangThai=N'Đã xem xét',MaNDXuLy=? WHERE ClientId=?",
            user["Id"],
            client_id,
        )
        audit(cursor, user, "SYNC_REVIEW", "HANGDOIDONGBO", client_id, reason)
    return {"ok": True}


RESOLUTION_FIELDS = (
    "SoNQ,NgayHop,TongSo,CoMat,TanThanh,TyLeTanThanh,TrangThaiDuyet,TepDinhKem"
)
CASE_FIELDS = {
    "GIAYCNBD": "SoGiay,NgayCap,TepDinhKem",
    "DONXIN": "NgayNop,NoiDung,TepDinhKem",
    "LYLICH": "NgayNop,QueQuan,DanToc,NgayThamTra,KetLuanThamTra",
    "NQGIOITHIEUDOAN": "SoNQ,NgayNQ,TepDinhKem",
    "GIAYGT": "MaDV,NgayGT,TepDinhKem",
    "PHIEUXACMINH": "SoPhieu,NgayLap,KetQua,TepDinhKem",
    "TONGHOPYKIEN": "NgayLap,YKienDoan,YKienCuTru,KetLuan",
    "NQKETNAP": RESOLUTION_FIELDS,
    "THAMDINH": "NgayThamDinh,KetQua,GhiChu",
    "NQDANGUYKN": RESOLUTION_FIELDS,
    "LEKETNAP": "NgayLe,MaDVGiupDo",
    "BANTUKD": "NgayNop,NoiDung,TepDinhKem",
    "BANNHANXET": "NgayLap,MaDV,UuDiem,KhuyetDiem,DeNghi",
    "TONGHOPYKIENDB": "NgayLap,YKienDoan,YKienCuTru",
    "NQCHINHTHUC": RESOLUTION_FIELDS,
    "NQDANGUYCT": RESOLUTION_FIELDS,
}
CASE_READ = {
    "canbo": {"GIAYCNBD"},
    "chiuy": set(CASE_FIELDS) - {"THAMDINH"},
    "tochuc": set(CASE_FIELDS),
    "hocvien": set(CASE_FIELDS)
    - {"PHIEUXACMINH", "THAMDINH", "TONGHOPYKIEN", "BANNHANXET", "TONGHOPYKIENDB"},
}
FILE_TABLES = {table for table, fields in CASE_FIELDS.items() if "TepDinhKem" in fields}


@router.get("/api/cases")
def cases(q: str = "", user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc", "hocvien")
    if user["MaNhom"] == "canbo":
        query = "SELECT TOP 200 MaHV,HoTen,DonVi,Lop,TienTrinh FROM V_TIENTRINH_HOSO WHERE (MaHV LIKE ? OR HoTen LIKE ?)"
    else:
        query = (
            "SELECT TOP 200 v.MaHV,v.HoTen,v.DonVi,v.Lop,"
            "CASE WHEN k.MaHV IS NULL THEN v.TienTrinh ELSE N'Không kết nạp' END AS TienTrinh "
            "FROM V_TIENTRINH_HOSO v LEFT JOIN HOSOKETTHUC k ON k.MaHV=v.MaHV "
            "WHERE (v.MaHV LIKE ? OR v.HoTen LIKE ?)"
        )
    params: list = [f"%{q[:60]}%", f"%{q[:60]}%"]
    if user["MaNhom"] in ("canbo", "chiuy"):
        query += " AND DonVi=?"
        params.append(user["PhamViDonVi"])
    if user["MaNhom"] == "hocvien":
        query += " AND v.MaHV=?"
        params.append(user["MaHV"])
    query += " ORDER BY " + ("MaHV" if user["MaNhom"] == "canbo" else "v.MaHV")
    with connect() as connection:
        return all_rows(connection.cursor().execute(query, *params))


@router.get("/api/cases/{code}")
def case_detail(code: str, user: dict = Depends(session)):
    with transaction() as connection:
        cursor = connection.cursor()
        person = student_row(cursor, code, user)
        source = all_rows(
            cursor.execute(
                "SELECT d.Id,d.TenDot,d.NamHoc,d.TrangThaiDuyet,d.NgayDuyet FROM DSNGUON d JOIN CT_DSNGUON c ON c.DsNguonId=d.Id WHERE c.MaHV=? ORDER BY d.Id DESC",
                code,
            )
        )
        steps = {}
        for table, fields in CASE_FIELDS.items():
            records = (
                all_rows(
                    cursor.execute(
                        f"SELECT Id,{fields} FROM {table} WHERE MaHV=? ORDER BY Id DESC",
                        code,
                    )
                )
                if table in CASE_READ[user["MaNhom"]]
                else []
            )
            if user["MaNhom"] == "hocvien" and table == "LYLICH":
                for record in records:
                    record["KetLuanThamTra"] = None
            steps[table] = records
        decisions = (
            all_rows(
                cursor.execute(
                    "SELECT Id,Loai,SoQD,NgayQD,TepDinhKem FROM QUYETDINH WHERE MaHV=?",
                    code,
                )
            )
            if user["MaNhom"] != "canbo"
            else []
        )
        verification_details = []
        if user["MaNhom"] == "tochuc":
            cursor.execute(
                "OPEN SYMMETRIC KEY HoSoAES DECRYPTION BY CERTIFICATE HoSoCert"
            )
            try:
                verification_details = all_rows(
                    cursor.execute(
                        "SELECT x.PhieuId,x.ThanNhanId,"
                        "CONVERT(NVARCHAR(MAX),DECRYPTBYKEY(x.NoiDung,1,CONVERT(VARBINARY(128),p.MaHV))) AS NoiDung,"
                        "x.KetQua FROM CT_PHIEUXACMINH x JOIN PHIEUXACMINH p ON p.Id=x.PhieuId "
                        "WHERE p.MaHV=? ORDER BY x.Id",
                        code,
                    )
                )
            finally:
                cursor.execute("CLOSE SYMMETRIC KEY HoSoAES")
        appraisal_history = (
            all_rows(
                cursor.execute(
                    "SELECT NgayThamDinh,KetQua,GhiChu,NguoiTao FROM LICHSUTHAMDINH WHERE MaHV=? ORDER BY Id",
                    code,
                )
            )
            if user["MaNhom"] == "tochuc"
            else []
        )
        amendments = all_rows(
            cursor.execute(
                "SELECT Id,BangDuLieu,KhoaBanGhi,TruongDuLieu,GiaTriCu,NoiDungDeNghi,LyDo,LyDoXuLy,NgayDuyet FROM YEUCAUDIEUCHINH WHERE MaHV=? AND TrangThai=N'Chấp thuận' ORDER BY Id DESC",
                code,
            )
        )
        if user["MaNhom"] == "canbo":
            amendments = [
                item
                for item in amendments
                if item["BangDuLieu"] in ("HOCVIEN", "DSNGUON")
            ]
        result_fields = "NamHoc,HocKy,DiemTB,XepLoaiHT,XepLoaiRL,KyLuatDen"
        if user["MaNhom"] == "tochuc":
            result_fields += ",CONVERT(NVARCHAR(MAX),DECRYPTBYKEY(HinhThucKyLuat,1,CONVERT(VARBINARY(128),MaHV))) AS HinhThucKyLuat"
            cursor.execute(
                "OPEN SYMMETRIC KEY HoSoAES DECRYPTION BY CERTIFICATE HoSoCert"
            )
        try:
            results = all_rows(
                cursor.execute(
                    f"SELECT {result_fields} FROM KETQUAHTRL WHERE MaHV=? ORDER BY NamHoc DESC,HocKy DESC",
                    code,
                )
            )
        finally:
            if user["MaNhom"] == "tochuc":
                cursor.execute("CLOSE SYMMETRIC KEY HoSoAES")
        if verification_details or any(x.get("HinhThucKyLuat") for x in results):
            audit(cursor, user, "VIEW_SENSITIVE", "HOCVIEN", code)
        bio, relatives = None, []
        if user["MaNhom"] == "tochuc":
            bio, relatives = read_biodata(cursor, code)
            if bio:
                audit(cursor, user, "VIEW_BIODATA", "LYLICH", code)
                views = cursor.execute(
                    "SELECT COUNT(DISTINCT MaDoiTuong) FROM NHATKYTHAOTAC WHERE NguoiDungId=? AND HanhDong=N'VIEW_BIODATA' AND ThoiGian>DATEADD(MINUTE,-10,SYSUTCDATETIME())",
                    user["Id"],
                ).fetchval()
                if (
                    views >= 10
                    and not cursor.execute(
                        "SELECT 1 FROM SUKIENGIAMSAT WHERE NguoiDungId=? AND LoaiSuKien=N'Xem lý lịch hàng loạt' AND ThoiGian>DATEADD(MINUTE,-10,SYSUTCDATETIME())",
                        user["Id"],
                    ).fetchone()
                ):
                    cursor.execute(
                        "INSERT SUKIENGIAMSAT(NguoiDungId,LoaiSuKien,MucDo,NoiDung) VALUES(?,N'Xem lý lịch hàng loạt',3,?)",
                        user["Id"],
                        f"Đã xem {views} lý lịch trong 10 phút",
                    )
        elif steps["LYLICH"]:
            bio = {
                "QueQuan": steps["LYLICH"][0]["QueQuan"],
                "DanToc": steps["LYLICH"][0]["DanToc"],
                "TonGiao": "••••••",
                "NoiO": "••••••",
                "HoanCanhKinhTe": "••••••",
                "LichSuBanThan": "••••••",
            }
        status = cursor.execute(
            "SELECT TienTrinh FROM V_TIENTRINH_HOSO WHERE MaHV=?", code
        ).fetchval()
        closure = (
            one_row(
                cursor.execute(
                    "SELECT NgayKetThuc,LyDo,NgayXoaNhayCam FROM HOSOKETTHUC WHERE MaHV=?",
                    code,
                )
            )
            if user["MaNhom"] != "canbo"
            else None
        )
        if closure:
            status = "Không kết nạp"
    return {
        "student": person,
        "status": status,
        "source": source,
        "steps": steps,
        "decisions": decisions,
        "results": results,
        "biodata": bio,
        "relatives": relatives,
        "verification_details": verification_details,
        "appraisal_history": appraisal_history,
        "amendments": amendments,
        "closure": closure,
    }


@router.post("/api/cases/{code}/non-admission")
def close_non_admission(code: str, data: dict, user: dict = Depends(csrf)):
    role(user, "tochuc")
    reason = str(data.get("LyDo") or "").strip()
    try:
        day = date.fromisoformat(str(data.get("NgayKetThuc")))
    except ValueError:
        fail("Ngày kết thúc không hợp lệ")
    if not reason or len(reason) > 500 or day > date.today():
        fail("Cần ngày kết thúc không ở tương lai và lý do tối đa 500 ký tự")
    with transaction() as connection:
        cursor = connection.cursor()
        student_row(cursor, code, user)
        if (
            cursor.execute(
                "SELECT 1 FROM QUYETDINH WHERE MaHV=? AND Loai=N'Kết nạp'", code
            ).fetchone()
            or cursor.execute("SELECT 1 FROM LEKETNAP WHERE MaHV=?", code).fetchone()
        ):
            fail("Học viên đã được kết nạp", 409)
        if cursor.execute("SELECT 1 FROM HOSOKETTHUC WHERE MaHV=?", code).fetchone():
            fail("Hồ sơ đã được đóng", 409)
        cursor.execute(
            "INSERT HOSOKETTHUC(MaHV,NgayKetThuc,LyDo,NguoiXacNhan) VALUES(?,?,?,?)",
            code,
            day,
            reason,
            user["Id"],
        )
        audit(cursor, user, "NON_ADMISSION", "HOCVIEN", code, reason)
    return {"ok": True}


DOCUMENT_TITLES = {
    "GIAYCNBD": "Giấy chứng nhận bồi dưỡng",
    "DONXIN": "Đơn xin vào Đảng",
    "LYLICH": "Lý lịch người xin vào Đảng",
    "NQGIOITHIEUDOAN": "Nghị quyết giới thiệu đoàn viên",
    "GIAYGT": "Giấy giới thiệu người vào Đảng",
    "PHIEUXACMINH": "Phiếu thẩm tra xác minh",
    "TONGHOPYKIEN": "Tổng hợp ý kiến nhận xét",
    "NQKETNAP": "Nghị quyết chi bộ đề nghị kết nạp",
    "THAMDINH": "Kết quả thẩm định hồ sơ",
    "NQDANGUYKN": "Nghị quyết đảng ủy đề nghị kết nạp",
    "LEKETNAP": "Ghi nhận lễ kết nạp",
    "BANTUKD": "Bản tự kiểm điểm",
    "BANNHANXET": "Bản nhận xét đảng viên dự bị",
    "TONGHOPYKIENDB": "Tổng hợp ý kiến đảng viên dự bị",
    "NQCHINHTHUC": "Nghị quyết chi bộ công nhận chính thức",
    "NQDANGUYCT": "Nghị quyết đảng ủy công nhận chính thức",
    "QUYETDINH": "Quyết định của Đảng ủy Học viện",
}
DOCUMENT_LABELS = {
    "SoGiay": "Số giấy",
    "SoNQ": "Số nghị quyết",
    "SoPhieu": "Số phiếu",
    "SoQD": "Số quyết định",
    "NgayCap": "Ngày cấp",
    "NgayNop": "Ngày nộp",
    "NgayLap": "Ngày lập",
    "NgayNQ": "Ngày nghị quyết",
    "NgayGT": "Ngày giới thiệu",
    "NgayHop": "Ngày họp",
    "NgayQD": "Ngày quyết định",
    "NgayLe": "Ngày lễ",
    "NgayThamTra": "Ngày thẩm tra",
    "NgayThamDinh": "Ngày thẩm định",
    "KetLuanThamTra": "Kết luận thẩm tra",
    "QueQuan": "Quê quán",
    "DanToc": "Dân tộc",
    "TonGiao": "Tôn giáo",
    "NoiO": "Nơi ở",
    "LichSuBanThan": "Lịch sử bản thân",
    "HoanCanhKinhTe": "Hoàn cảnh kinh tế",
    "NoiDung": "Nội dung",
    "KetQua": "Kết quả",
    "KetLuan": "Kết luận",
    "GhiChu": "Ghi chú",
    "YKienDoan": "Ý kiến Đoàn",
    "YKienCuTru": "Ý kiến nơi cư trú",
    "UuDiem": "Ưu điểm",
    "KhuyetDiem": "Khuyết điểm",
    "DeNghi": "Đề nghị",
    "MaDV": "Đảng viên",
    "MaDVGiupDo": "Đảng viên giúp đỡ",
    "TongSo": "Tổng số",
    "CoMat": "Có mặt",
    "TanThanh": "Tán thành",
    "TyLeTanThanh": "Tỷ lệ tán thành",
    "Loai": "Loại quyết định",
}


@router.get(
    "/api/cases/{code}/documents/{table}/{identity}/print", response_class=HTMLResponse
)
def print_case_document(
    code: str, table: str, identity: int, user: dict = Depends(session)
):
    detail = case_detail(code, user)
    if table == "QUYETDINH" and user["MaNhom"] != "canbo":
        records = detail["decisions"]
    elif table in CASE_READ[user["MaNhom"]]:
        records = detail["steps"][table]
    else:
        records = []
    record = next((item for item in records if item["Id"] == identity), None)
    if not record or table not in DOCUMENT_TITLES:
        fail("Không tìm thấy văn bản trong phạm vi được xem", 404)
    fields = {
        key: value
        for key, value in record.items()
        if key not in ("Id", "TepDinhKem", "PhienBan", "TrangThaiDuyet")
        and value is not None
    }
    if table == "LYLICH" and detail["biodata"]:
        fields.update(detail["biodata"])
    lines = "".join(
        f"<tr><th>{escape(DOCUMENT_LABELS.get(key, key))}</th><td>{escape(f'{float(value)*100:.1f}%' if key == 'TyLeTanThanh' else str(value))}</td></tr>"
        for key, value in fields.items()
    )
    if table == "LYLICH" and user["MaNhom"] == "tochuc":
        lines += "".join(
            f"<tr><th>Thân nhân</th><td>{escape(str(person['QuanHe']))}: {escape(str(person['HoTen']))}</td></tr>"
            for person in detail["relatives"]
        )
    if table == "PHIEUXACMINH" and user["MaNhom"] == "tochuc":
        lines += "".join(
            f"<tr><th>Nội dung xác minh</th><td>{escape(str(item['NoiDung'] or ''))} — {escape(str(item['KetQua'] or ''))}</td></tr>"
            for item in detail["verification_details"]
            if item["PhieuId"] == identity
        )
    with transaction() as connection:
        audit(connection.cursor(), user, "PRINT_DOC", table, str(identity), code)
    title = escape(DOCUMENT_TITLES[table])
    return HTMLResponse(
        "<!doctype html><html lang='vi'><meta charset='utf-8'>"
        f"<title>{title}</title><style>body{{font:16px Arial;max-width:800px;margin:36px auto;line-height:1.5}}"
        "h1{text-align:center;font-size:22px}table{width:100%;border-collapse:collapse}th,td{border:1px solid #bbb;padding:8px;text-align:left;vertical-align:top}th{width:32%}"
        ".sign{display:flex;justify-content:space-between;margin-top:55px}@media print{button{display:none}}</style><body>"
        f"<h1>{title.upper()}</h1><p>Học viên: {escape(detail['student']['HoTen'])} ({escape(code)}) · {escape(detail['student']['DonVi'])}</p>"
        f"<table>{lines}</table><div class='sign'><span>Người lập<br><em>(Ký, ghi rõ họ tên)</em></span><span>Người có thẩm quyền<br><em>(Ký, ghi rõ họ tên)</em></span></div>"
        "<p><button onclick='window.print()'>In văn bản</button></p></body></html>",
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'",
        },
    )


@router.post("/api/files")
async def upload_file(
    ma: str = Form(...), file: UploadFile = File(...), user: dict = Depends(csrf)
):
    role(user, "canbo", "chiuy", "tochuc")
    with connect() as connection:
        student_row(connection.cursor(), ma, user)
    content = await file.read(5_000_001)
    if len(content) > 5_000_000:
        fail("Tệp không được vượt quá 5 MB")
    if content.startswith(b"%PDF-"):
        extension = ".pdf"
    elif content.startswith(b"\x89PNG\r\n\x1a\n"):
        extension = ".png"
    elif content.startswith(b"\xff\xd8\xff"):
        extension = ".jpg"
    else:
        fail("Chỉ hỗ trợ PDF, PNG hoặc JPEG")
    name = f"{ma}_{uuid.uuid4().hex}{extension}"
    (ROOT / "data" / "uploads" / name).write_bytes(content)
    with transaction() as connection:
        audit(connection.cursor(), user, "UPLOAD", "HOCVIEN", ma, name)
    return {"name": name, "size": len(content)}


@router.get("/api/files/{name}")
def download_file(name: str, user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc")
    if not re.fullmatch(r"[A-Z0-9-]{3,20}_[0-9a-f]{32}\.(pdf|png|jpg)", name):
        fail("Tên tệp không hợp lệ", 404)
    student = name.split("_", 1)[0]
    with connect() as connection:
        cursor = connection.cursor()
        student_row(cursor, student, user)
        tables = FILE_TABLES & CASE_READ[user["MaNhom"]]
        if user["MaNhom"] != "canbo":
            tables = tables | {"QUYETDINH"}
        if not any(
            cursor.execute(
                f"SELECT 1 FROM {table} WHERE MaHV=? AND TepDinhKem=?",
                student,
                name,
            ).fetchone()
            for table in tables
        ):
            fail("Không tìm thấy tệp", 404)
    path = ROOT / "data" / "uploads" / name
    if not path.is_file():
        fail("Không tìm thấy tệp", 404)
    media_type = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg"}[
        path.suffix
    ]
    return FileResponse(
        path,
        media_type=media_type,
        filename=name,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )
