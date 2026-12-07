"""Offline queue synchronization and conflict review."""

from __future__ import annotations
import hashlib
import json
import re
from fastapi import APIRouter, Depends, HTTPException
from ..repositories.database import all_rows, connect, one_row, transaction
from ..services.workflow import audit, fail, perform
from .auth import csrf, role, session
from .catalog import update_source_list

router = APIRouter()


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
