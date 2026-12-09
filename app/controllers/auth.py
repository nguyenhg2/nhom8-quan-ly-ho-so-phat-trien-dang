from __future__ import annotations
import os
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import Depends, Request, Response
from pydantic import BaseModel, Field
from ..repositories.database import (
    connect,
    one_row,
    transaction,
    current_academic_period,
)
from ..services.security import (
    expiry,
    new_token,
    password_hash,
    token_hash,
    verify_password,
)
from ..models.steps import STEP_BY_CODE, STEPS
from ..services.workflow import audit, fail
from ..services.validation import USER_ROLES, completed_period
from fastapi import APIRouter

router = APIRouter()


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class PasswordBody(BaseModel):
    old_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=12, max_length=200)


def now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def account_active(user):
    if not user or not user["HoatDong"] or user["MaNhom"] not in USER_ROLES:
        return False
    if user["MaNhom"] in ("canbo", "chiuy") and not user["PhamViDonVi"]:
        return False
    if user["MaNhom"] == "hocvien" and not user["MaHV"]:
        return False
    return user["MaNhom"] != "kiemtra" or bool(
        user["HetHanTaiKhoan"]
        and user["HetHanTaiKhoan"]
        >= (now_utc() + timedelta(hours=7)).date().isoformat()
    )


def session(request: Request) -> dict:
    token = request.cookies.get("httt_session")
    if not token:
        fail("Vui lòng đăng nhập", 401)
    with connect() as connection:
        user = one_row(
            connection.cursor().execute(
                "SELECT u.Id,u.TenDangNhap,u.MaNhom,u.HoTen,u.PhamViDonVi,u.MaHV,u.HetHanTaiKhoan,u.HoatDong,u.PhaiDoiMatKhau,s.CsrfToken,s.TokenHash AS PhienId "
                "FROM PHIENDANGNHAP s JOIN NGUOIDUNG u ON u.Id=s.NguoiDungId "
                "WHERE s.TokenHash=? AND s.HetHan>SYSUTCDATETIME()",
                token_hash(token),
            )
        )
    if not account_active(user):
        fail("Phiên đăng nhập đã hết hạn", 401)
    return user


def csrf(request: Request, user: dict = Depends(session)) -> dict:
    if request.headers.get("X-CSRF-Token") != user["CsrfToken"]:
        fail("Mã bảo vệ phiên không hợp lệ", 403)
    return user


def role(user: dict, *allowed: str):
    if user["MaNhom"] not in allowed:
        fail("Không có quyền truy cập chức năng này", 403)


@router.post("/api/login")
def login(body: LoginBody, response: Response, request: Request):
    username = body.username.strip()
    with transaction() as connection:
        cursor = connection.cursor()
        account = one_row(
            cursor.execute(
                "SELECT Id,TenDangNhap,MatKhauHash,SaiLienTiep,KhoaDen,HoatDong,MaNhom,HoTen,PhamViDonVi,MaHV,HetHanTaiKhoan,PhaiDoiMatKhau "
                "FROM NGUOIDUNG WITH (UPDLOCK) WHERE TenDangNhap=?",
                username,
            )
        )
        locked = bool(
            account
            and account["KhoaDen"]
            and datetime.fromisoformat(account["KhoaDen"]) > now_utc()
        )
        valid = bool(
            account_active(account)
            and not locked
            and verify_password(body.password, account["MatKhauHash"])
        )
        cursor.execute(
            "INSERT LICHSUDANGNHAP(NguoiDungId,TenDangNhap,ThanhCong,DiaChiIP) VALUES(?,?,?,?)",
            account["Id"] if account else None,
            username,
            int(valid),
            request.client.host if request.client else None,
        )
        if not valid:
            if account and not locked:
                failures = account["SaiLienTiep"] + 1
                locked = now_utc() + timedelta(minutes=15) if failures >= 5 else None
                cursor.execute(
                    "UPDATE NGUOIDUNG SET SaiLienTiep=?,KhoaDen=? WHERE Id=?",
                    failures,
                    locked,
                    account["Id"],
                )
                if failures >= 5:
                    cursor.execute(
                        "INSERT SUKIENGIAMSAT(NguoiDungId,LoaiSuKien,MucDo,NoiDung) VALUES(?,N'Đăng nhập sai',3,N'Tài khoản bị khóa sau 5 lần sai')",
                        account["Id"],
                    )
        else:
            cursor.execute(
                "UPDATE NGUOIDUNG SET SaiLienTiep=0,KhoaDen=NULL WHERE Id=?",
                account["Id"],
            )
            token, csrf_token = new_token(), secrets.token_hex(32)
            cursor.execute(
                "INSERT PHIENDANGNHAP(TokenHash,NguoiDungId,CsrfToken,HetHan) VALUES(?,?,?,?)",
                token_hash(token),
                account["Id"],
                csrf_token,
                expiry(),
            )
            account["PhienId"] = token_hash(token)
            audit(cursor, account, "LOGIN", "NGUOIDUNG", str(account["Id"]))
    if not valid:
        fail(
            (
                "Tài khoản tạm khóa sau nhiều lần đăng nhập sai"
                if locked
                else "Tên đăng nhập hoặc mật khẩu không đúng"
            ),
            423 if locked else 401,
        )
    response.set_cookie(
        "httt_session",
        token,
        max_age=8 * 3600,
        httponly=True,
        secure=os.getenv("HTTT_HTTPS") == "1",
        samesite="strict",
        path="/",
    )
    return {"user": public_user(account), "csrf": csrf_token}


def public_user(user: dict) -> dict:
    return {
        key: user.get(key)
        for key in (
            "Id",
            "TenDangNhap",
            "MaNhom",
            "HoTen",
            "PhamViDonVi",
            "MaHV",
            "HetHanTaiKhoan",
            "PhaiDoiMatKhau",
        )
    }


@router.get("/api/me")
def me(user: dict = Depends(session)):
    return {"user": public_user(user), "csrf": user["CsrfToken"]}


@router.post("/api/logout")
def logout(response: Response, request: Request, user: dict = Depends(csrf)):
    token = request.cookies.get("httt_session")
    with transaction() as connection:
        cursor = connection.cursor()
        cursor.execute("DELETE PHIENDANGNHAP WHERE TokenHash=?", token_hash(token))
        audit(cursor, user, "LOGOUT", "NGUOIDUNG", str(user["Id"]))
    response.delete_cookie("httt_session", path="/")
    return {"ok": True}


@router.post("/api/change-password")
def change_password(body: PasswordBody, user: dict = Depends(csrf)):
    if len(body.new_password) < 12 or body.new_password == body.old_password:
        fail("Mật khẩu mới cần ít nhất 12 ký tự và khác mật khẩu cũ")
    with transaction() as connection:
        cursor = connection.cursor()
        stored = cursor.execute(
            "SELECT MatKhauHash FROM NGUOIDUNG WHERE Id=?", user["Id"]
        ).fetchval()
        if not verify_password(body.old_password, stored):
            fail("Mật khẩu cũ không đúng", 403)
        cursor.execute(
            "UPDATE NGUOIDUNG SET MatKhauHash=?,PhaiDoiMatKhau=0 WHERE Id=?",
            password_hash(body.new_password),
            user["Id"],
        )
        audit(cursor, user, "CHANGE_PASSWORD", "NGUOIDUNG", str(user["Id"]))
    return {"ok": True}


@router.get("/api/meta")
def meta(user: dict = Depends(session)):
    with connect() as connection:
        granted = {
            record[0]
            for record in connection.cursor()
            .execute("SELECT MaQuyen FROM PHANQUYEN WHERE MaNhom=?", user["MaNhom"])
            .fetchall()
        }
    period = current_academic_period()
    return {
        "current_period": period,
        "completed_period": completed_period(period),
        "steps": [
            step
            for step in STEPS
            if step["role"] == user["MaNhom"] and "STEP:" + step["code"] in granted
        ],
        "all_steps": [
            {"code": item["code"], "title": item["title"], "role": item["role"]}
            for item in STEPS
        ],
    }


@router.get("/api/permissions")
def permissions(user: dict = Depends(session)):
    role(user, "quantri")
    with connect() as connection:
        granted = {
            tuple(record)
            for record in connection.cursor()
            .execute("SELECT MaNhom,MaQuyen FROM PHANQUYEN")
            .fetchall()
        }
    return [
        {
            "code": step["code"],
            "title": step["title"],
            "role": step["role"],
            "granted": (step["role"], "STEP:" + step["code"]) in granted,
        }
        for step in STEPS
    ]


@router.patch("/api/permissions/{group}/{code}")
def set_permission(group: str, code: str, data: dict, user: dict = Depends(csrf)):
    role(user, "quantri")
    step = STEP_BY_CODE.get(code)
    if not step or step["role"] != group:
        fail("Quyền không thuộc nhóm người dùng này")
    if not isinstance(data.get("granted"), bool):
        fail("Trạng thái quyền phải là đúng hoặc sai")
    grant = data["granted"]
    with transaction() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "DELETE PHANQUYEN WHERE MaNhom=? AND MaQuyen=?", group, "STEP:" + code
        )
        if grant:
            cursor.execute(
                "INSERT PHANQUYEN(MaNhom,MaQuyen) VALUES(?,?)", group, "STEP:" + code
            )
        audit(
            cursor,
            user,
            "PERMISSION",
            "PHANQUYEN",
            f"{group}:{code}",
            "Cấp" if grant else "Thu hồi",
        )
    return {"ok": True, "granted": grant}


@router.put("/api/permissions/{group}")
def save_permissions(group: str, data: dict, user: dict = Depends(csrf)):
    role(user, "quantri")
    allowed = {step["code"] for step in STEPS if step["role"] == group}
    codes = data.get("codes")
    if (
        not allowed
        or not isinstance(codes, list)
        or any(not isinstance(code, str) or code not in allowed for code in codes)
        or len(codes) != len(set(codes))
    ):
        fail("Danh sách quyền không hợp lệ hoặc không thuộc vai trò đã chọn")
    selected = set(codes)
    with transaction() as connection:
        cursor = connection.cursor()
        current = {
            record[0][5:]
            for record in cursor.execute(
                "SELECT MaQuyen FROM PHANQUYEN WITH (UPDLOCK,HOLDLOCK) "
                "WHERE MaNhom=? AND MaQuyen LIKE N'STEP:%'",
                group,
            ).fetchall()
        }
        for code in sorted(current - selected):
            cursor.execute(
                "DELETE PHANQUYEN WHERE MaNhom=? AND MaQuyen=?",
                group,
                "STEP:" + code,
            )
        for code in sorted(selected - current):
            cursor.execute(
                "INSERT PHANQUYEN(MaNhom,MaQuyen) VALUES(?,?)",
                group,
                "STEP:" + code,
            )
        if selected != current:
            audit(
                cursor,
                user,
                "PERMISSION",
                "PHANQUYEN",
                group,
                f"Cấp: {', '.join(sorted(selected - current)) or 'không'}; "
                f"thu hồi: {', '.join(sorted(current - selected)) or 'không'}",
            )
    return {"ok": True, "codes": sorted(selected)}
