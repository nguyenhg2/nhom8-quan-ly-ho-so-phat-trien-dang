from __future__ import annotations
import re
from fastapi import Depends
from ..repositories.database import (
    all_rows,
    connect,
    one_row,
    transaction,
    vietnamese_name_order,
)
from ..services.validation import account_details, text, school_year, as_int
from ..services.security import password_hash
from ..services.workflow import audit, fail, verify_audit, student_row
from fastapi import APIRouter
from .auth import account_active, csrf, role, session

router = APIRouter()


@router.get("/api/academic-period")
def academic_period(user: dict = Depends(session)):
    role(user, "quantri")
    with connect() as connection:
        year, semester = (
            connection.cursor()
            .execute("SELECT NamHoc,HocKy FROM HOCKYHIENTAI WHERE Id=1")
            .fetchone()
        )
    return dict(NamHoc=year, HocKy=semester)


@router.put("/api/academic-period")
def change_academic_period(data: dict, user: dict = Depends(csrf)):
    role(user, "quantri")
    year = school_year(text(data, "NamHoc", 9))
    semester = as_int(data, "HocKy")
    if semester not in (1, 2):
        fail("Học kỳ phải là 1 hoặc 2")
    with transaction() as connection:
        cursor = connection.cursor()
        old_year, old_semester = cursor.execute(
            "SELECT NamHoc,HocKy FROM HOCKYHIENTAI WITH (UPDLOCK,HOLDLOCK) WHERE Id=1"
        ).fetchone()
        position = int(year[:4]) * 2 + semester
        previous = int(old_year[:4]) * 2 + old_semester
        if position not in (previous, previous + 1):
            fail("Chỉ được giữ kỳ hiện tại hoặc mở học kỳ liền sau")
        if position != previous:
            cursor.execute(
                "UPDATE HOCKYHIENTAI SET NamHoc=?,HocKy=? WHERE Id=1", year, semester
            )
            audit(cursor, user, "UPDATE", "HOCKYHIENTAI", year, f"Học kỳ {semester}")
    return dict(NamHoc=year, HocKy=semester)


@router.get("/api/audit/users/{identity}/sessions")
def audit_sessions(identity: int, user: dict = Depends(session)):
    role(user, "quantri", "kiemtra")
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
    role(user, "quantri", "kiemtra")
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
    role(user, "quantri", "kiemtra")
    with connect() as connection:
        return verify_audit(connection.cursor())


@router.get("/api/logins")
def login_history(user: dict = Depends(session)):
    role(user, "quantri", "kiemtra")
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                "SELECT TOP 200 Id,TenDangNhap,ThanhCong,DiaChiIP,ThoiGian FROM LICHSUDANGNHAP ORDER BY Id DESC"
            )
        )


@router.get("/api/users")
def users(user: dict = Depends(session)):
    role(user, "quantri")
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                "SELECT Id,TenDangNhap,MaNhom,HoTen,PhamViDonVi,MaHV,HetHanTaiKhoan,HoatDong,SaiLienTiep,KhoaDen FROM NGUOIDUNG "
                f"ORDER BY {vietnamese_name_order('HoTen')}, Id"
            )
        )


@router.get("/api/audit/users")
def audit_users(user: dict = Depends(session)):
    role(user, "quantri", "kiemtra")
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                f"SELECT Id,TenDangNhap,HoTen FROM NGUOIDUNG ORDER BY {vietnamese_name_order('HoTen')},Id"
            )
        )


def check_account_links(cursor, unit, student):
    if (
        unit
        and not cursor.execute("SELECT 1 FROM HOCVIEN WHERE DonVi=?", unit).fetchone()
    ):
        fail("Đơn vị quản lý không tồn tại")
    if (
        student
        and not cursor.execute("SELECT 1 FROM HOCVIEN WHERE MaHV=?", student).fetchone()
    ):
        fail("Mã học viên không tồn tại")


@router.patch("/api/users/{identity}")
def edit_user(identity: int, data: dict, user: dict = Depends(csrf)):
    role(user, "quantri")
    if identity == user["Id"]:
        fail("Không thể tự sửa vai trò hoặc phạm vi của tài khoản đang đăng nhập")
    name, group, unit, student, expires, password = account_details(data)
    with transaction() as connection:
        cursor = connection.cursor()
        if not cursor.execute(
            "SELECT 1 FROM NGUOIDUNG WHERE Id=?", identity
        ).fetchone():
            fail("Không tìm thấy tài khoản", 404)
        check_account_links(cursor, unit, student)
        cursor.execute(
            "UPDATE NGUOIDUNG SET HoTen=?,MaNhom=?,PhamViDonVi=?,MaHV=?,HetHanTaiKhoan=? WHERE Id=?",
            name,
            group,
            unit,
            student,
            expires,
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
    query = "SELECT r.Id,r.MaHV,r.BangDuLieu,r.KhoaBanGhi,r.TruongDuLieu,r.NoiDungDeNghi,r.LyDo,r.LyDoXuLy,r.TrangThai,r.NguoiYeuCau,r.NgayTao,r.NgayDuyet,h.HoTen,h.DonVi FROM YEUCAUDIEUCHINH r JOIN HOCVIEN h ON h.MaHV=r.MaHV WHERE r.LoaiYeuCau=N'Điều chỉnh'"
    params = []
    if user["MaNhom"] == "hocvien":
        query += " AND r.MaHV=? AND r.NguoiYeuCau=?"
        params.extend([user["MaHV"], user["Id"]])
    elif user["MaNhom"] in ("canbo", "chiuy"):
        query += " AND h.DonVi=? AND r.BangDuLieu IN (N'HOCVIEN',N'DSNGUON')"
        params.append(user["PhamViDonVi"])
    elif user["MaNhom"] != "tochuc":
        fail("Không có quyền xem yêu cầu", 403)
    query += " ORDER BY r.Id DESC"
    with connect() as connection:
        return all_rows(connection.cursor().execute(query, *params))


@router.get("/api/correction-targets")
def correction_targets(student: str, user: dict = Depends(session)):
    role(user, "hocvien", "canbo", "chiuy", "tochuc")
    with connect() as connection:
        cursor = connection.cursor()
        person = student_row(cursor, student, user)
        sources = all_rows(
            cursor.execute(
                "SELECT d.Id,d.TenDot,d.YKien FROM DSNGUON d JOIN CT_DSNGUON c ON c.DsNguonId=d.Id "
                "WHERE c.MaHV=? AND d.TrangThaiDuyet=3 ORDER BY d.Id DESC",
                student,
            )
        )
        return dict(student=person, sources=sources)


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
    role(user, "tochuc")
    from ..services.corrections import decide

    with transaction() as connection:
        return decide(connection.cursor(), identity, data, user)


@router.post("/api/users")
def add_user(data: dict, user: dict = Depends(csrf)):
    role(user, "quantri")
    username = text(data, "TenDangNhap", 80)
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{3,80}", username):
        fail(
            "Tên đăng nhập gồm 3–80 ký tự chữ, số, dấu chấm, gạch ngang hoặc gạch dưới"
        )
    name, group, unit, student, expires, password = account_details(data, creating=True)
    with transaction() as connection:
        cursor = connection.cursor()
        if cursor.execute(
            "SELECT 1 FROM NGUOIDUNG WHERE TenDangNhap=?", username
        ).fetchone():
            fail("Tên đăng nhập đã tồn tại", 409)
        check_account_links(cursor, unit, student)
        cursor.execute(
            "INSERT NGUOIDUNG(TenDangNhap,MatKhauHash,MaNhom,HoTen,PhamViDonVi,MaHV,HetHanTaiKhoan) OUTPUT inserted.Id VALUES(?,?,?,?,?,?,?)",
            username,
            password_hash(password),
            group,
            name,
            unit,
            student,
            expires,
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
        account = one_row(
            cursor.execute(
                "SELECT MaNhom,PhamViDonVi,MaHV,HetHanTaiKhoan,CAST(1 AS bit) AS HoatDong FROM NGUOIDUNG WHERE Id=?",
                identity,
            )
        )
        if not account:
            fail("Không tìm thấy tài khoản", 404)
        if active and not account_active(account):
            fail(
                "Cần vai trò, phạm vi hợp lệ và ngày hết hạn còn hiệu lực trước khi kích hoạt"
            )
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
