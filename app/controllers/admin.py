"""Audit, backup, user administration, and reviewed corrections."""

from __future__ import annotations
import re
from fastapi import Depends
from ..services.backup import create_backup, restore_test
from ..repositories.database import (
    all_rows,
    connect,
    transaction,
    vietnamese_name_order,
)
from ..services.security import password_hash
from ..services.workflow import audit, fail, verify_audit
from fastapi import APIRouter
from .auth import csrf, role, session

router = APIRouter()


@router.get("/api/audit/users/{identity}/sessions")
def audit_sessions(identity: int, user: dict = Depends(session)):
    role(user, "quantri")
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                "SELECT PhienId,MIN(ThoiGian) AS BatDau,MAX(ThoiGian) AS GanNhat,"
                "COUNT(*) AS SoThaoTac,MAX(CASE WHEN HanhDong=N'LOGOUT' THEN 1 ELSE 0 END) AS DaDangXuat "
                "FROM NHATKYTHAOTAC WHERE NguoiDungId=? GROUP BY PhienId ORDER BY MAX(Id) DESC",
                identity,
            )
        )


@router.get("/api/audit/users/{identity}/entries")
def audit_entries(
    identity: int,
    phien: str,
    before: int | None = None,
    user: dict = Depends(session),
):
    role(user, "quantri")
    if phien != "legacy" and not re.fullmatch(r"[0-9a-f]{64}", phien):
        fail("Mã phiên không hợp lệ")
    if before is not None and before < 1:
        fail("Mã bản ghi không hợp lệ")
    query = (
        "SELECT TOP 101 Id,HanhDong,DoiTuong,MaDoiTuong,NoiDung,ThoiGian "
        "FROM NHATKYTHAOTAC WHERE NguoiDungId=? AND "
        + ("PhienId IS NULL" if phien == "legacy" else "PhienId=?")
    )
    params = [identity]
    if phien != "legacy":
        params.append(phien)
    if before is not None:
        query += " AND Id<?"
        params.append(before)
    query += " ORDER BY Id DESC"
    with connect() as connection:
        rows = all_rows(connection.cursor().execute(query, *params))
    page = rows[:100]
    return {
        "rows": page,
        "has_more": len(rows) > 100,
        "next_before": page[-1]["Id"] if page else None,
    }


@router.get("/api/audit/verify")
def audit_verify(user: dict = Depends(session)):
    role(user, "quantri")
    with connect() as connection:
        return verify_audit(connection.cursor())


@router.get("/api/logins")
def login_history(user: dict = Depends(session)):
    role(user, "quantri")
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                "SELECT TOP 200 Id,TenDangNhap,ThanhCong,DiaChiIP,ThoiGian FROM LICHSUDANGNHAP ORDER BY Id DESC"
            )
        )


@router.get("/api/events")
def surveillance_events(user: dict = Depends(session)):
    role(user, "quantri", "tochuc")
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                "SELECT TOP 200 e.Id,e.LoaiSuKien,e.MucDo,e.NoiDung,e.ThoiGian,u.TenDangNhap FROM SUKIENGIAMSAT e LEFT JOIN NGUOIDUNG u ON u.Id=e.NguoiDungId ORDER BY e.Id DESC"
            )
        )


@router.get("/api/users")
def users(user: dict = Depends(session)):
    role(user, "quantri")
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                "SELECT Id,TenDangNhap,MaNhom,HoTen,PhamViDonVi,MaHV,HoatDong,SaiLienTiep,KhoaDen FROM NGUOIDUNG "
                f"ORDER BY {vietnamese_name_order('HoTen')}, Id"
            )
        )


@router.get("/api/backups")
def backups(user: dict = Depends(session)):
    role(user, "quantri")
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                "SELECT TOP 50 Id,LoaiSaoLuu,TepSaoLuu,MaBamTep,KetQua,NgayThuPhucHoi,ThoiGian FROM NHATKYSAOLUU ORDER BY Id DESC"
            )
        )


@router.post("/api/backups")
def backup_now(user: dict = Depends(csrf)):
    role(user, "quantri")
    return create_backup(user)


@router.post("/api/backups/{identity}/restore-test")
def test_restore(identity: int, user: dict = Depends(csrf)):
    role(user, "quantri")
    return restore_test(identity, user)


@router.post("/api/users")
def add_user(data: dict, user: dict = Depends(csrf)):
    role(user, "quantri")
    username = str(data.get("TenDangNhap", "")).strip()
    password = str(data.get("MatKhau", ""))
    group = data.get("MaNhom")
    name = str(data.get("HoTen") or username).strip()
    unit = str(data.get("PhamViDonVi") or "").strip() or None
    student = str(data.get("MaHV") or "").strip() or None
    if (
        not re.fullmatch(r"[a-zA-Z0-9_.-]{3,80}", username)
        or len(password) < 12
        or group not in ("canbo", "chiuy", "tochuc", "hocvien", "quantri")
        or not name
        or len(name) > 100
    ):
        fail("Tên đăng nhập, họ tên, mật khẩu hoặc vai trò không hợp lệ")
    if group in ("canbo", "chiuy") and (not unit or len(unit) > 40):
        fail("Cần đơn vị quản lý hợp lệ")
    if group == "hocvien" and not student:
        fail("Cần đơn vị hoặc mã học viên theo vai trò")
    unit = unit if group in ("canbo", "chiuy") else None
    student = student if group == "hocvien" else None
    with transaction() as connection:
        cursor = connection.cursor()
        if cursor.execute(
            "SELECT 1 FROM NGUOIDUNG WHERE TenDangNhap=?", username
        ).fetchone():
            fail("Tên đăng nhập đã tồn tại", 409)
        if (
            student
            and not cursor.execute(
                "SELECT 1 FROM HOCVIEN WHERE MaHV=?", student
            ).fetchone()
        ):
            fail("Mã học viên không tồn tại")
        cursor.execute(
            "INSERT NGUOIDUNG(TenDangNhap,MatKhauHash,MaNhom,HoTen,PhamViDonVi,MaHV) OUTPUT inserted.Id VALUES(?,?,?,?,?,?)",
            username,
            password_hash(password),
            group,
            name,
            unit,
            student,
        )
        identity = cursor.fetchone()[0]
        audit(cursor, user, "CREATE", "NGUOIDUNG", str(identity))
    return {"ok": True, "id": identity}


@router.patch("/api/users/{identity}/active")
def set_user_active(identity: int, data: dict, user: dict = Depends(csrf)):
    role(user, "quantri")
    if not isinstance(data.get("active"), bool):
        fail("Trạng thái tài khoản phải là đúng hoặc sai")
    active = data["active"]
    if identity == user["Id"] and not active:
        fail("Không thể tự vô hiệu hóa tài khoản đang dùng")
    with transaction() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE NGUOIDUNG SET HoatDong=? WHERE Id=?", int(active), identity
        )
        if cursor.rowcount != 1:
            fail("Không tìm thấy tài khoản", 404)
        if not active:
            cursor.execute("DELETE PHIENDANGNHAP WHERE NguoiDungId=?", identity)
        audit(
            cursor,
            user,
            "UPDATE",
            "NGUOIDUNG",
            str(identity),
            "Bật" if active else "Tắt",
        )
    return {"ok": True}


@router.patch("/api/users/{identity}")
def edit_user(identity: int, data: dict, user: dict = Depends(csrf)):
    role(user, "quantri")
    if identity == user["Id"]:
        fail("Không thể tự sửa vai trò hoặc phạm vi của tài khoản đang đăng nhập")
    name = str(data.get("HoTen") or "").strip()
    group = data.get("MaNhom")
    unit = str(data.get("PhamViDonVi") or "").strip() or None
    student = str(data.get("MaHV") or "").strip() or None
    password = str(data.get("MatKhau") or "")
    if (
        not name
        or len(name) > 100
        or group not in ("canbo", "chiuy", "tochuc", "hocvien", "quantri")
    ):
        fail("Họ tên hoặc vai trò không hợp lệ")
    if group in ("canbo", "chiuy") and (not unit or len(unit) > 40):
        fail("Cán bộ và chi ủy cần đơn vị quản lý hợp lệ")
    if group == "hocvien" and not student:
        fail("Tài khoản học viên cần mã học viên")
    if password and len(password) < 12:
        fail("Mật khẩu mới cần ít nhất 12 ký tự")
    unit = unit if group in ("canbo", "chiuy") else None
    student = student if group == "hocvien" else None
    with transaction() as connection:
        cursor = connection.cursor()
        if not cursor.execute(
            "SELECT 1 FROM NGUOIDUNG WHERE Id=?", identity
        ).fetchone():
            fail("Không tìm thấy tài khoản", 404)
        if (
            student
            and not cursor.execute(
                "SELECT 1 FROM HOCVIEN WHERE MaHV=?", student
            ).fetchone()
        ):
            fail("Mã học viên không tồn tại")
        cursor.execute(
            "UPDATE NGUOIDUNG SET HoTen=?,MaNhom=?,PhamViDonVi=?,MaHV=? WHERE Id=?",
            name,
            group,
            unit,
            student,
            identity,
        )
        if password:
            cursor.execute(
                "UPDATE NGUOIDUNG SET MatKhauHash=?,PhaiDoiMatKhau=1 WHERE Id=?",
                password_hash(password),
                identity,
            )
        cursor.execute("DELETE PHIENDANGNHAP WHERE NguoiDungId=?", identity)
        audit(cursor, user, "UPDATE", "NGUOIDUNG", str(identity))
    return {"ok": True}


@router.get("/api/corrections")
def corrections(user: dict = Depends(session)):
    query = "SELECT r.Id,r.MaHV,r.BangDuLieu,r.KhoaBanGhi,r.TruongDuLieu,r.NoiDungDeNghi,r.LyDo,r.LyDoXuLy,r.TrangThai,r.NgayTao,r.NgayDuyet,h.HoTen,h.DonVi FROM YEUCAUDIEUCHINH r JOIN HOCVIEN h ON h.MaHV=r.MaHV WHERE r.LoaiYeuCau=N'Điều chỉnh'"
    params = []
    if user["MaNhom"] == "hocvien":
        query += " AND r.MaHV=?"
        params.append(user["MaHV"])
    elif user["MaNhom"] == "canbo":
        query += " AND h.DonVi=? AND r.BangDuLieu IN (N'HOCVIEN',N'DSNGUON')"
        params.append(user["PhamViDonVi"])
    elif user["MaNhom"] == "chiuy":
        query += " AND h.DonVi=?"
        params.append(user["PhamViDonVi"])
    elif user["MaNhom"] != "tochuc":
        fail("Không có quyền xem yêu cầu", 403)
    query += " ORDER BY r.Id DESC"
    with connect() as connection:
        return all_rows(connection.cursor().execute(query, *params))


@router.post("/api/corrections")
def request_correction(data: dict, user: dict = Depends(csrf)):
    role(user, "hocvien", "canbo", "chiuy", "tochuc")
    from ..services.corrections import submit

    if user["MaNhom"] == "hocvien" and not data.get("MaHV"):
        data = {**data, "MaHV": user["MaHV"]}
    with transaction() as connection:
        return submit(connection.cursor(), data, user)


@router.patch("/api/corrections/{identity}")
def decide_correction(identity: int, data: dict, user: dict = Depends(csrf)):
    role(user, "chiuy", "tochuc")
    from ..services.corrections import decide

    with transaction() as connection:
        return decide(connection.cursor(), identity, data, user)
