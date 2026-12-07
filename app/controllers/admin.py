"""Audit, backup, user administration, and reviewed corrections."""

from __future__ import annotations
import re
from fastapi import Depends
from ..services.backup import create_backup, restore_test
from ..repositories.database import all_rows, connect, transaction
from ..services.security import password_hash
from ..services.workflow import audit, fail, verify_audit
from fastapi import APIRouter
from .auth import csrf, role, session

router = APIRouter()


@router.get("/api/audit")
def audit_log(user: dict = Depends(session)):
    role(user, "quantri")
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                "SELECT TOP 200 a.Id,a.HanhDong,a.DoiTuong,a.MaDoiTuong,a.NoiDung,a.ThoiGian,u.TenDangNhap FROM NHATKYTHAOTAC a LEFT JOIN NGUOIDUNG u ON u.Id=a.NguoiDungId ORDER BY a.Id DESC"
            )
        )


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
                "SELECT Id,TenDangNhap,MaNhom,HoTen,PhamViDonVi,MaHV,HoatDong,SaiLienTiep,KhoaDen FROM NGUOIDUNG ORDER BY Id"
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
    if (
        not re.fullmatch(r"[a-zA-Z0-9_.-]{3,80}", username)
        or len(password) < 12
        or group not in ("canbo", "chiuy", "tochuc", "hocvien", "quantri")
    ):
        fail("Tên đăng nhập, mật khẩu hoặc vai trò không hợp lệ")
    if (
        group in ("canbo", "chiuy")
        and not data.get("PhamViDonVi")
        or group == "hocvien"
        and not data.get("MaHV")
    ):
        fail("Cần đơn vị hoặc mã học viên theo vai trò")
    with transaction() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "INSERT NGUOIDUNG(TenDangNhap,MatKhauHash,MaNhom,HoTen,PhamViDonVi,MaHV) OUTPUT inserted.Id VALUES(?,?,?,?,?,?)",
            username,
            password_hash(password),
            group,
            data.get("HoTen") or username,
            data.get("PhamViDonVi"),
            data.get("MaHV"),
        )
        identity = cursor.fetchone()[0]
        audit(cursor, user, "CREATE", "NGUOIDUNG", str(identity))
    return {"ok": True, "id": identity}


@router.patch("/api/users/{identity}/active")
def set_user_active(identity: int, data: dict, user: dict = Depends(csrf)):
    role(user, "quantri")
    active = bool(data.get("active"))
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
