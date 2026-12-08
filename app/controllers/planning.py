"""Criteria, plans, alerts, reports, and exports."""

from __future__ import annotations
from fastapi import Depends
from ..repositories.database import all_rows, connect, one_row, transaction
from ..services.workflow import audit, fail
from fastapi import APIRouter
from .auth import csrf, role, session

router = APIRouter()


@router.get("/api/reports")
def report(year: str, unit: str | None = None, user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc")
    from ..services.source import assess

    with connect() as connection:
        result = assess(connection.cursor(), year, user, unit)
    return result["summary"]


@router.get("/api/reports/export")
def export_report(year: str, user: dict = Depends(session)):
    import csv, io
    from fastapi import Response

    rows = report(year, None, user)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Đơn vị",
            "Học viên",
            "Đủ điều kiện",
            "Trong nguồn",
            "Đã bồi dưỡng",
            "Chỉ tiêu",
            "Còn thiếu",
            "Có thể đề xuất",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row[key]
                for key in (
                    "DonVi",
                    "SoHocVien",
                    "DuDieuKien",
                    "TrongNguon",
                    "DaBoiDuong",
                    "ChiTieu",
                    "ConThieu",
                    "DeXuat",
                )
            ]
        )
    return Response(
        "\ufeff" + output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=bao-cao-nguon.csv"},
    )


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
    query = "SELECT p.Id,p.TenKeHoach,p.NamHoc,p.DonVi,p.ChiTieuNguon,p.TrangThaiDuyet FROM KEHOACHPTD p"
    params = []
    if user["MaNhom"] in ("canbo", "chiuy"):
        query += " WHERE p.DonVi=?"
        params.append(user["PhamViDonVi"])
    query += " ORDER BY p.Id DESC"
    with connect() as connection:
        return all_rows(connection.cursor().execute(query, *params))


@router.post("/api/plans")
def add_plan(data: dict, user: dict = Depends(csrf)):
    role(user, "tochuc")
    fields = checked_plan(data)
    with transaction() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "INSERT KEHOACHPTD(TenKeHoach,NamHoc,DonVi,ChiTieuNguon,NguoiTao) OUTPUT inserted.Id VALUES(?,?,?,?,?)",
            *fields,
            user["TenDangNhap"],
        )
        identity = cursor.fetchone()[0]
        audit(cursor, user, "CREATE", "KEHOACHPTD", str(identity))
    return {"ok": True, "id": identity}


def checked_plan(data: dict) -> tuple:
    try:
        target_source = int(data.get("ChiTieuNguon"))
    except (TypeError, ValueError):
        fail("Chỉ tiêu phải là số nguyên")
    if target_source < 0 or not all(
        data.get(key) for key in ("TenKeHoach", "NamHoc", "DonVi")
    ):
        fail("Kế hoạch thiếu thông tin hoặc chỉ tiêu âm")
    return data["TenKeHoach"], data["NamHoc"], data["DonVi"], target_source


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
        cursor.execute(
            "UPDATE KEHOACHPTD SET TenKeHoach=?,NamHoc=?,DonVi=?,ChiTieuNguon=? WHERE Id=? AND TrangThaiDuyet<>3",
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
