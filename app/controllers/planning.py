"""Criteria, plans, alerts, reports, and exports."""

from __future__ import annotations
import csv
import hashlib
import hmac
import io
import json
from datetime import date
from html import escape
from fastapi import Depends, Response
from fastapi.responses import HTMLResponse
from ..config import ensure_secret
from ..repositories.database import all_rows, connect, one_row, transaction
from ..services.workflow import add_months, audit, business_days, fail
from fastapi import APIRouter
from .auth import csrf, role, session

router = APIRouter()


@router.get("/api/dashboard")
def dashboard(user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc", "hocvien")
    with connect() as connection:
        cursor = connection.cursor()
        if user["MaNhom"] == "hocvien":
            scope, args = "h.MaHV=?", [user["MaHV"]]
        elif user["MaNhom"] in ("canbo", "chiuy"):
            scope, args = "h.DonVi=?", [user["PhamViDonVi"]]
        else:
            scope, args = "1=1", []
        counts = {}
        for name, join in {
            "hoc_vien": "",
            "trong_nguon": "JOIN CT_DSNGUON c ON c.MaHV=h.MaHV JOIN DSNGUON d ON d.Id=c.DsNguonId AND d.TrangThaiDuyet=3",
            "da_nop_don": "JOIN DONXIN x ON x.MaHV=h.MaHV",
            "da_ket_nap": "JOIN QUYETDINH x ON x.MaHV=h.MaHV AND x.Loai=N'Kết nạp'",
            "chinh_thuc": "JOIN QUYETDINH x ON x.MaHV=h.MaHV AND x.Loai=N'Chính thức'",
        }.items():
            counts[name] = cursor.execute(
                f"SELECT COUNT(DISTINCT h.MaHV) FROM HOCVIEN h {join} WHERE {scope}",
                *args,
            ).fetchval()
        recent = (
            all_rows(
                cursor.execute(
                    "SELECT TOP 8 a.Id,a.HanhDong,a.DoiTuong,a.MaDoiTuong,a.ThoiGian,u.HoTen AS NguoiThucHien "
                    "FROM NHATKYTHAOTAC a LEFT JOIN NGUOIDUNG u ON u.Id=a.NguoiDungId "
                    "ORDER BY a.Id DESC"
                )
            )
            if user["MaNhom"] == "tochuc"
            else []
        )
    return {"counts": counts, "recent": recent}


@router.get("/api/criteria")
def criteria(user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc")
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                "SELECT Id,TenDot,NamHoc,DiemToiThieu,DiemChiHuyToiThieu,XepLoaiRLToiThieu,BieuThuc,TrangThaiDuyet,NguoiTao FROM TIEUCHIXET ORDER BY Id DESC"
            )
        )


@router.post("/api/criteria")
def add_criteria(data: dict, user: dict = Depends(csrf)):
    role(user, "tochuc")
    fields = checked_criteria(data)
    with transaction() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "INSERT TIEUCHIXET(TenDot,NamHoc,DiemToiThieu,DiemChiHuyToiThieu,XepLoaiRLToiThieu,BieuThuc,NguoiTao) OUTPUT inserted.Id VALUES(?,?,?,?,?,?,?)",
            *fields,
            user["TenDangNhap"],
        )
        identity = cursor.fetchone()[0]
        audit(cursor, user, "CREATE", "TIEUCHIXET", str(identity))
    return {"ok": True, "id": identity}


def checked_criteria(data: dict) -> tuple:
    try:
        score = float(data.get("DiemToiThieu"))
        command_score = float(data.get("DiemChiHuyToiThieu", 0) or 0)
    except (TypeError, ValueError):
        fail("Điểm tối thiểu không hợp lệ")
    if not 0 <= score <= 10 or not 0 <= command_score <= 10:
        fail("Điểm phải trong khoảng 0–10")
    if (
        not data.get("TenDot")
        or not data.get("NamHoc")
        or data.get("XepLoaiRLToiThieu")
        not in ("Yếu", "Trung bình", "Khá", "Tốt", "Xuất sắc")
    ):
        fail("Cần đủ tên đợt, năm học và mức rèn luyện")
    expression = f"DiemTB >= {score:g} AND DiemNLCH >= {command_score:g} AND XepLoaiRL >= {data['XepLoaiRLToiThieu']} AND khong_ky_luat"
    return (
        data["TenDot"],
        data["NamHoc"],
        score,
        command_score,
        data["XepLoaiRLToiThieu"],
        expression,
    )


@router.patch("/api/criteria/{identity}")
def edit_criteria(identity: int, data: dict, user: dict = Depends(csrf)):
    role(user, "tochuc")
    fields = checked_criteria(data)
    with transaction() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE TIEUCHIXET SET TenDot=?,NamHoc=?,DiemToiThieu=?,DiemChiHuyToiThieu=?,XepLoaiRLToiThieu=?,BieuThuc=? WHERE Id=? AND TrangThaiDuyet<>3",
            *fields,
            identity,
        )
        if cursor.rowcount != 1:
            fail("Chỉ được sửa tiêu chí chưa duyệt", 409)
        audit(cursor, user, "UPDATE", "TIEUCHIXET", str(identity))
    return {"ok": True}


@router.delete("/api/criteria/{identity}")
def delete_criteria(identity: int, user: dict = Depends(csrf)):
    role(user, "tochuc")
    with transaction() as connection:
        cursor = connection.cursor()
        cursor.execute("DELETE TIEUCHIXET WHERE Id=? AND TrangThaiDuyet<>3", identity)
        if cursor.rowcount != 1:
            fail("Chỉ được xóa tiêu chí chưa duyệt", 409)
        audit(cursor, user, "DELETE", "TIEUCHIXET", str(identity))
    return {"ok": True}


@router.patch("/api/criteria/{identity}/approve")
def approve_criteria(identity: int, user: dict = Depends(csrf)):
    role(user, "chiuy")
    with transaction() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE TIEUCHIXET SET TrangThaiDuyet=3 WHERE Id=? AND TrangThaiDuyet<>3",
            identity,
        )
        if cursor.rowcount != 1:
            fail("Không tìm thấy tiêu chí chờ duyệt")
        audit(cursor, user, "APPROVE", "TIEUCHIXET", str(identity))
    return {"ok": True}


@router.get("/api/plans")
def plans(user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc")
    query = "SELECT p.Id,p.TenKeHoach,p.NamHoc,p.DonVi,p.ChiTieuNguon,p.ChiTieuKetNap,p.TrangThaiDuyet,COUNT(c.Id) AS SoMoc FROM KEHOACHPTD p LEFT JOIN CT_KEHOACHPTD c ON c.KeHoachId=p.Id"
    params = []
    if user["MaNhom"] in ("canbo", "chiuy"):
        query += " WHERE p.DonVi=?"
        params.append(user["PhamViDonVi"])
    query += " GROUP BY p.Id,p.TenKeHoach,p.NamHoc,p.DonVi,p.ChiTieuNguon,p.ChiTieuKetNap,p.TrangThaiDuyet ORDER BY p.Id DESC"
    with connect() as connection:
        return all_rows(connection.cursor().execute(query, *params))


@router.post("/api/plans")
def add_plan(data: dict, user: dict = Depends(csrf)):
    role(user, "tochuc")
    fields = checked_plan(data)
    with transaction() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "INSERT KEHOACHPTD(TenKeHoach,NamHoc,DonVi,ChiTieuNguon,ChiTieuKetNap,NguoiTao) OUTPUT inserted.Id VALUES(?,?,?,?,?,?)",
            *fields,
            user["TenDangNhap"],
        )
        identity = cursor.fetchone()[0]
        audit(cursor, user, "CREATE", "KEHOACHPTD", str(identity))
    return {"ok": True, "id": identity}


def checked_plan(data: dict) -> tuple:
    try:
        target_source = int(data.get("ChiTieuNguon"))
        target_join = int(data.get("ChiTieuKetNap"))
    except (TypeError, ValueError):
        fail("Chỉ tiêu phải là số nguyên")
    if min(target_source, target_join) < 0 or not all(
        data.get(key) for key in ("TenKeHoach", "NamHoc", "DonVi")
    ):
        fail("Kế hoạch thiếu thông tin hoặc chỉ tiêu âm")
    return data["TenKeHoach"], data["NamHoc"], data["DonVi"], target_source, target_join


@router.patch("/api/plans/{identity}")
def edit_plan(identity: int, data: dict, user: dict = Depends(csrf)):
    role(user, "tochuc")
    fields = checked_plan(data)
    with transaction() as connection:
        cursor = connection.cursor()
        current = one_row(
            cursor.execute(
                "SELECT DonVi,TrangThaiDuyet FROM KEHOACHPTD WITH (UPDLOCK) WHERE Id=?",
                identity,
            )
        )
        if not current or current["TrangThaiDuyet"] == 3:
            fail("Chỉ được sửa kế hoạch chưa duyệt", 409)
        if (
            current["DonVi"] != fields[2]
            and cursor.execute(
                "SELECT 1 FROM CT_KEHOACHPTD WHERE KeHoachId=?", identity
            ).fetchone()
        ):
            fail("Không thể đổi đơn vị khi kế hoạch đã có mốc", 409)
        cursor.execute(
            "UPDATE KEHOACHPTD SET TenKeHoach=?,NamHoc=?,DonVi=?,ChiTieuNguon=?,ChiTieuKetNap=? WHERE Id=? AND TrangThaiDuyet<>3",
            *fields,
            identity,
        )
        audit(cursor, user, "UPDATE", "KEHOACHPTD", str(identity))
    return {"ok": True}


@router.delete("/api/plans/{identity}")
def delete_plan(identity: int, user: dict = Depends(csrf)):
    role(user, "tochuc")
    with transaction() as connection:
        cursor = connection.cursor()
        current = one_row(
            cursor.execute(
                "SELECT TrangThaiDuyet FROM KEHOACHPTD WITH (UPDLOCK) WHERE Id=?",
                identity,
            )
        )
        if not current or current["TrangThaiDuyet"] == 3:
            fail("Chỉ được xóa kế hoạch chưa duyệt", 409)
        cursor.execute("DELETE CT_KEHOACHPTD WHERE KeHoachId=?", identity)
        cursor.execute("DELETE KEHOACHPTD WHERE Id=? AND TrangThaiDuyet<>3", identity)
        audit(cursor, user, "DELETE", "KEHOACHPTD", str(identity))
    return {"ok": True}


@router.patch("/api/plans/{identity}/approve")
def approve_plan(identity: int, user: dict = Depends(csrf)):
    role(user, "chiuy")
    with transaction() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE KEHOACHPTD SET TrangThaiDuyet=3 WHERE Id=? AND DonVi=? AND TrangThaiDuyet<>3",
            identity,
            user["PhamViDonVi"],
        )
        if cursor.rowcount != 1:
            fail("Không tìm thấy kế hoạch chờ duyệt trong đơn vị")
        audit(cursor, user, "APPROVE", "KEHOACHPTD", str(identity))
    return {"ok": True}


@router.post("/api/plans/{identity}/milestones")
def add_milestone(identity: int, data: dict, user: dict = Depends(csrf)):
    role(user, "tochuc")
    if data.get("CongDoan") not in (
        "Bồi dưỡng",
        "Nộp đơn",
        "Thẩm tra",
        "Xét kết nạp",
        "Quyết định",
        "Công nhận",
    ):
        fail("Công đoạn không hợp lệ")
    try:
        day = date.fromisoformat(data["MocKeHoach"])
    except (KeyError, ValueError, TypeError):
        fail("Mốc kế hoạch không hợp lệ")
    with transaction() as connection:
        cursor = connection.cursor()
        plan = one_row(
            cursor.execute(
                "SELECT DonVi,TrangThaiDuyet FROM KEHOACHPTD WHERE Id=?", identity
            )
        )
        if not plan or plan["TrangThaiDuyet"] == 3:
            fail("Chỉ được thêm mốc vào kế hoạch chưa duyệt")
        person = one_row(
            cursor.execute("SELECT DonVi FROM HOCVIEN WHERE MaHV=?", data.get("MaHV"))
        )
        if not person or person["DonVi"] != plan["DonVi"]:
            fail("Học viên không thuộc đơn vị của kế hoạch")
        cursor.execute(
            "INSERT CT_KEHOACHPTD(KeHoachId,MaHV,CongDoan,MocKeHoach) VALUES(?,?,?,?)",
            identity,
            data["MaHV"],
            data["CongDoan"],
            day,
        )
        audit(cursor, user, "CREATE", "CT_KEHOACHPTD", f"{identity}:{data['MaHV']}")
    return {"ok": True}


@router.get("/api/deviations")
def deviations(user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc")
    query = "SELECT Id,MaHV,HoTen,DonVi,CongDoan,MocKeHoach,NgayThucTe,DoLech,MucDo,TrangThai FROM V_LECH_KEHOACH"
    params = []
    if user["MaNhom"] in ("canbo", "chiuy"):
        query += " WHERE DonVi=?"
        params.append(user["PhamViDonVi"])
    query += " ORDER BY MocKeHoach,MaHV"
    with connect() as connection:
        return all_rows(connection.cursor().execute(query, *params))


@router.get("/api/source-indicators")
def source_indicators(user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc")
    query = "SELECT DonVi,NamHoc,SoHocVien,SoDuDieuKien,SoTrongNguon,ChiTieuNguon,ChiSoNguon FROM V_TONGHOP_NGUON"
    params = []
    if user["MaNhom"] in ("canbo", "chiuy"):
        query += " WHERE DonVi=?"
        params.append(user["PhamViDonVi"])
    query += " ORDER BY NamHoc DESC,DonVi"
    with connect() as connection:
        return all_rows(connection.cursor().execute(query, *params))


def alert_rows(cursor, user: dict) -> list[dict]:
    """Calculate live deadlines; the UI never treats reminders as decisions."""
    today = date.today()
    records = []
    missing = all_rows(
        cursor.execute(
            "SELECT DISTINCT h.MaHV,h.HoTen,h.DonVi FROM HOCVIEN h "
            "JOIN CT_DSNGUON c ON c.MaHV=h.MaHV JOIN DSNGUON d ON d.Id=c.DsNguonId AND d.TrangThaiDuyet=3 "
            "LEFT JOIN LYLICH l ON l.MaHV=h.MaHV WHERE l.Id IS NULL"
        )
    )
    for item in missing:
        if user["MaNhom"] != "chiuy" or item["DonVi"] == user["PhamViDonVi"]:
            records.append(
                {
                    **item,
                    "Loai": "THIEU_HS",
                    "NoiDung": "Thiếu lý lịch",
                    "SoNgayCon": "—",
                    "MucDo": 2,
                }
            )
    deviations = all_rows(
        cursor.execute(
            "SELECT MaHV,HoTen,DonVi,CongDoan,DoLech,MucDo FROM V_LECH_KEHOACH WHERE MucDo>=2"
        )
    )
    for item in deviations:
        if user["MaNhom"] != "chiuy" or item["DonVi"] == user["PhamViDonVi"]:
            records.append(
                {
                    **{key: item[key] for key in ("MaHV", "HoTen", "DonVi")},
                    "Loai": "LECH_KH",
                    "NoiDung": f"{item['CongDoan']} lệch kế hoạch",
                    "SoNgayCon": f"-{item['DoLech']} ngày",
                    "MucDo": item["MucDo"],
                }
            )
    query = "SELECT h.MaHV,h.HoTen,h.DonVi,k.NgayHop AS NghiQuyet,qd.NgayQD AS NgayQuyetDinh FROM HOCVIEN h JOIN NQKETNAP k ON k.MaHV=h.MaHV LEFT JOIN QUYETDINH qd ON qd.MaHV=h.MaHV AND qd.Loai=N'Kết nạp'"
    for item in all_rows(cursor.execute(query)):
        if user["MaNhom"] == "chiuy" and item["DonVi"] != user["PhamViDonVi"]:
            continue
        if item["NgayQuyetDinh"]:
            continue
        days = business_days(cursor, date.fromisoformat(item["NghiQuyet"]), today)
        remaining = 60 - days
        if remaining <= 10:
            records.append(
                {
                    "MaHV": item["MaHV"],
                    "HoTen": item["HoTen"],
                    "DonVi": item["DonVi"],
                    "Loai": "Quyết định kết nạp",
                    "SoNgayCon": remaining,
                    "MucDo": 3 if remaining < 0 else 2,
                }
            )
    query = "SELECT h.MaHV,h.HoTen,h.DonVi,l.NgayLe,n.NgayHop FROM HOCVIEN h JOIN LEKETNAP l ON l.MaHV=h.MaHV LEFT JOIN NQCHINHTHUC n ON n.MaHV=h.MaHV"
    for item in all_rows(cursor.execute(query)):
        if user["MaNhom"] == "chiuy" and item["DonVi"] != user["PhamViDonVi"]:
            continue
        if item["NgayHop"]:
            continue
        end = add_months(date.fromisoformat(item["NgayLe"]), 12)
        days = business_days(cursor, end, today)
        remaining = 30 - days
        if today >= end and remaining <= 10:
            records.append(
                {
                    "MaHV": item["MaHV"],
                    "HoTen": item["HoTen"],
                    "DonVi": item["DonVi"],
                    "Loai": "Chi bộ xét chính thức",
                    "SoNgayCon": remaining,
                    "MucDo": 3 if remaining < 0 else 2,
                }
            )
    query = "SELECT h.MaHV,h.HoTen,h.DonVi,n.NgayHop,qd.NgayQD FROM HOCVIEN h JOIN NQCHINHTHUC n ON n.MaHV=h.MaHV LEFT JOIN QUYETDINH qd ON qd.MaHV=h.MaHV AND qd.Loai=N'Chính thức'"
    for item in all_rows(cursor.execute(query)):
        if user["MaNhom"] == "chiuy" and item["DonVi"] != user["PhamViDonVi"]:
            continue
        if item["NgayQD"]:
            continue
        days = business_days(cursor, date.fromisoformat(item["NgayHop"]), today)
        remaining = 30 - days
        if remaining <= 10:
            records.append(
                {
                    "MaHV": item["MaHV"],
                    "HoTen": item["HoTen"],
                    "DonVi": item["DonVi"],
                    "Loai": "Quyết định chính thức",
                    "SoNgayCon": remaining,
                    "MucDo": 3 if remaining < 0 else 2,
                }
            )
    return sorted(records, key=lambda record: (-record["MucDo"], record["MaHV"]))


@router.get("/api/alerts")
def alerts(user: dict = Depends(session)):
    role(user, "chiuy", "tochuc")
    with transaction() as connection:
        cursor = connection.cursor()
        records = alert_rows(cursor, user)
        for record in records:
            description = record.get("NoiDung") or f"{record['Loai']} cần xử lý"
            existing = cursor.execute(
                "SELECT Id,MucDo,TrangThai FROM CANHBAO WHERE MaHV=? AND LoaiCB=? AND NoiDung=?",
                record["MaHV"],
                record["Loai"],
                description,
            ).fetchone()
            if existing:
                if existing[1] < record["MucDo"]:
                    cursor.execute(
                        "UPDATE CANHBAO SET MucDo=?,TrangThai=N'Mới',MaNDXuLy=NULL WHERE Id=?",
                        record["MucDo"],
                        existing[0],
                    )
                record["Id"] = existing[0]
                record["TrangThai"] = (
                    "Mới" if existing[1] < record["MucDo"] else existing[2]
                )
            else:
                cursor.execute(
                    "INSERT CANHBAO(MaHV,LoaiCB,NoiDung,MucDo) OUTPUT inserted.Id VALUES(?,?,?,?)",
                    record["MaHV"],
                    record["Loai"],
                    description,
                    record["MucDo"],
                )
                record["Id"] = cursor.fetchone()[0]
                record["TrangThai"] = "Mới"
        return records


@router.patch("/api/alerts/{identity}/seen")
def mark_alert_seen(identity: int, user: dict = Depends(csrf)):
    role(user, "chiuy", "tochuc")
    with transaction() as connection:
        cursor = connection.cursor()
        if user["MaNhom"] == "chiuy":
            cursor.execute(
                "UPDATE c SET c.TrangThai=N'Đã xem',c.MaNDXuLy=? FROM CANHBAO c JOIN HOCVIEN h ON h.MaHV=c.MaHV WHERE c.Id=? AND h.DonVi=? AND c.TrangThai=N'Mới'",
                user["Id"],
                identity,
                user["PhamViDonVi"],
            )
        else:
            cursor.execute(
                "UPDATE CANHBAO SET TrangThai=N'Đã xem',MaNDXuLy=? WHERE Id=? AND TrangThai=N'Mới'",
                user["Id"],
                identity,
            )
        if cursor.rowcount != 1:
            fail("Không tìm thấy cảnh báo", 404)
        audit(cursor, user, "SEEN", "CANHBAO", str(identity))
    return {"ok": True}


@router.get("/api/reports")
def reports(user: dict = Depends(session)):
    role(user, "tochuc")
    with connect() as connection:
        records = all_rows(
            connection.cursor().execute(
                "SELECT Id,TuNgay,DenNgay,DonVi,NoiDung,NguoiTao,NgayTao FROM BAOCAOPTD ORDER BY Id DESC"
            )
        )
    for record in records:
        record["ThongKe"] = json.loads(record.pop("NoiDung"))
    return records


def csv_response(filename: str, headers: list[str], records: list[list]) -> Response:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(headers)
    for record in records:
        writer.writerow(
            [
                (
                    "'" + item
                    if isinstance(item, str) and item[:1] in ("=", "+", "-", "@")
                    else item
                )
                for item in record
            ]
        )
    return Response(
        content="\ufeff" + output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/api/reports/{identity}/csv")
def report_csv(identity: int, user: dict = Depends(session)):
    record = stored_report(identity, user, "EXPORT")
    stats = json.loads(record["NoiDung"])
    return csv_response(
        f"bao-cao-{identity}.csv",
        [
            "Từ ngày",
            "Đến ngày",
            "Đơn vị",
            "Chỉ tiêu",
            "Trong nguồn",
            "Bồi dưỡng",
            "Nộp đơn",
            "Kết nạp",
            "Chính thức",
        ],
        [
            [
                record["TuNgay"],
                record["DenNgay"],
                record["DonVi"] or "Toàn Học viện",
                stats["chi_tieu_ket_nap"],
                stats["nguon"],
                stats["boi_duong"],
                stats["nop_don"],
                stats["ket_nap"],
                stats["chinh_thuc"],
            ]
        ],
    )


def stored_report(identity: int, user: dict, action: str) -> dict:
    role(user, "tochuc")
    with transaction() as connection:
        cursor = connection.cursor()
        record = one_row(
            cursor.execute(
                "SELECT TuNgay,DenNgay,DonVi,NoiDung,NguoiTao,NgayTao FROM BAOCAOPTD WHERE Id=?",
                identity,
            )
        )
        if record:
            audit(cursor, user, action, "BAOCAOPTD", str(identity))
    if not record:
        fail("Không tìm thấy báo cáo", 404)
    return record


@router.get("/api/reports/{identity}/print", response_class=HTMLResponse)
def print_report(identity: int, user: dict = Depends(session)):
    record = stored_report(identity, user, "PRINT_DOC")
    stats = json.loads(record["NoiDung"])
    labels = (
        ("chi_tieu_ket_nap", "Chỉ tiêu kết nạp"),
        ("nguon", "Trong nguồn"),
        ("boi_duong", "Đã bồi dưỡng"),
        ("nop_don", "Đã nộp đơn"),
        ("ket_nap", "Đã kết nạp"),
        ("chinh_thuc", "Đã công nhận chính thức"),
    )
    rows = "".join(
        f"<tr><th>{escape(label)}</th><td>{escape(str(stats[key]))}</td></tr>"
        for key, label in labels
    )
    return HTMLResponse(
        "<!doctype html><html lang='vi'><meta charset='utf-8'>"
        f"<title>Báo cáo phát triển Đảng #{identity}</title>"
        "<style>body{font:16px Arial;max-width:800px;margin:36px auto;line-height:1.5}"
        "h1{text-align:center;font-size:22px}table{width:100%;border-collapse:collapse}"
        "th,td{border:1px solid #bbb;padding:8px;text-align:left}th{width:65%}"
        ".sign{text-align:right;margin-top:55px}@media print{button{display:none}}</style><body>"
        "<h1>BÁO CÁO KẾT QUẢ PHÁT TRIỂN ĐẢNG</h1>"
        f"<p>Đơn vị: {escape(record['DonVi'] or 'Toàn Học viện')} · "
        f"Từ ngày: {escape(str(record['TuNgay']))} · Đến ngày: {escape(str(record['DenNgay']))}</p>"
        f"<table>{rows}</table><p>Người lập: {escape(record['NguoiTao'])} · "
        f"Lưu lúc: {escape(str(record['NgayTao']))}</p>"
        "<div class='sign'>Người có thẩm quyền<br><em>(Ký, ghi rõ họ tên)</em></div>"
        "<p><button onclick='window.print()'>In báo cáo</button></p></body></html>",
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'",
        },
    )


@router.get("/api/exports/admitted.csv")
def admitted_export(user: dict = Depends(session)):
    role(user, "tochuc")
    with transaction() as connection:
        cursor = connection.cursor()
        records = all_rows(
            cursor.execute(
                "SELECT h.MaHV,h.HoTen,h.DonVi,q.SoQD,q.NgayQD,l.NgayLe,d.MaDV FROM QUYETDINH q JOIN HOCVIEN h ON h.MaHV=q.MaHV LEFT JOIN LEKETNAP l ON l.MaHV=h.MaHV LEFT JOIN DANGVIEN d ON d.MaHV=h.MaHV WHERE q.Loai=N'Kết nạp' ORDER BY q.NgayQD,h.MaHV"
            )
        )
        audit(cursor, user, "EXPORT", "QUYETDINH", "Kết nạp", f"{len(records)} dòng")
    return csv_response(
        "dang-vien-moi-ket-nap.csv",
        [
            "Mã học viên",
            "Họ tên",
            "Đơn vị",
            "Số quyết định",
            "Ngày quyết định",
            "Ngày lễ",
            "Mã đảng viên",
        ],
        [
            [
                r["MaHV"],
                r["HoTen"],
                r["DonVi"],
                r["SoQD"],
                r["NgayQD"],
                r["NgayLe"],
                r["MaDV"],
            ]
            for r in records
        ],
    )


@router.get("/api/exports/pseudonymized.csv")
def pseudonymized_export(user: dict = Depends(session)):
    role(user, "tochuc")
    secret = ensure_secret("HTTT_EXPORT_KEY").encode("utf-8")
    with transaction() as connection:
        cursor = connection.cursor()
        records = all_rows(
            cursor.execute(
                "SELECT h.MaHV,h.DonVi,CASE WHEN qc.Id IS NOT NULL THEN N'Chính thức' WHEN qk.Id IS NOT NULL THEN N'Kết nạp' WHEN s.MaHV IS NOT NULL THEN N'Trong nguồn' ELSE N'Chưa vào nguồn' END AS GiaiDoan FROM HOCVIEN h LEFT JOIN (SELECT DISTINCT c.MaHV FROM CT_DSNGUON c JOIN DSNGUON d ON d.Id=c.DsNguonId AND d.TrangThaiDuyet=3) s ON s.MaHV=h.MaHV LEFT JOIN QUYETDINH qk ON qk.MaHV=h.MaHV AND qk.Loai=N'Kết nạp' LEFT JOIN QUYETDINH qc ON qc.MaHV=h.MaHV AND qc.Loai=N'Chính thức' ORDER BY h.MaHV"
            )
        )
        audit(
            cursor, user, "EXPORT", "HOCVIEN", "PSEUDONYMIZED", f"{len(records)} dòng"
        )
    return csv_response(
        "thong-ke-gia-danh.csv",
        ["Mã giả danh", "Đơn vị", "Giai đoạn"],
        [
            [
                hmac.new(secret, r["MaHV"].encode("utf-8"), hashlib.sha256).hexdigest()[
                    :16
                ],
                r["DonVi"],
                r["GiaiDoan"],
            ]
            for r in records
        ],
    )
