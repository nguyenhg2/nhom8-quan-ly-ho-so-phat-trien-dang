from __future__ import annotations
from fastapi import Depends
from ..repositories.database import all_rows, connect, one_row, transaction
from ..services.workflow import audit, fail
from ..services.validation import text, school_year, score, as_int, REVIEW_RANK
from fastapi import APIRouter
from .auth import csrf, role, session

router = APIRouter()


@router.get("/api/reports")
def report(
    year: str, unit: str | None = None, semester: int = 1, user: dict = Depends(session)
):
    role(user, "canbo", "chiuy", "tochuc")
    from ..services.source import assess

    with connect() as connection:
        result = assess(connection.cursor(), year, user, unit, semester)
    return result["summary"]


@router.get("/api/reports/export")
def export_report(year: str, semester: int = 1, user: dict = Depends(session)):
    import csv, io
    from fastapi import Response

    rows = report(year, None, semester, user)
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
        if cursor.execute(
            "SELECT 1 FROM TIEUCHIXET WHERE TenDot=? AND NamHoc=?", fields[0], fields[1]
        ).fetchone():
            fail("Tên tiêu chí đã tồn tại trong năm học này", 409)
        cursor.execute(
            "INSERT TIEUCHIXET(TenDot,NamHoc,DiemToiThieu,DiemChiHuyToiThieu,XepLoaiRLToiThieu,BieuThuc,NguoiTao) OUTPUT inserted.Id VALUES(?,?,?,?,?,?,?)",
            *fields,
            user["TenDangNhap"],
        )
        identity = cursor.fetchone()[0]
        audit(cursor, user, "CREATE", "TIEUCHIXET", str(identity))
    return {"ok": True, "id": identity}


def checked_criteria(data: dict) -> tuple:
    name = text(data, "TenDot", 100)
    year = school_year(text(data, "NamHoc", 9))
    point = score(data, "DiemToiThieu")
    command = score(data, "DiemChiHuyToiThieu")
    training = text(data, "XepLoaiRLToiThieu", 30)
    if training not in REVIEW_RANK:
        fail("Xếp loại rèn luyện không hợp lệ")
    return name, year, point, command, training, None


@router.patch("/api/criteria/{identity}")
def edit_criteria(identity: int, data: dict, user: dict = Depends(csrf)):
    role(user, "tochuc")
    fields = checked_criteria(data)
    with transaction() as connection:
        cursor = connection.cursor()
        if cursor.execute(
            "SELECT 1 FROM TIEUCHIXET WHERE TenDot=? AND NamHoc=? AND Id<>?",
            fields[0],
            fields[1],
            identity,
        ).fetchone():
            fail("Tên tiêu chí đã tồn tại trong năm học này", 409)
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
        validate_plan(cursor, fields)
        cursor.execute(
            "INSERT KEHOACHPTD(TenKeHoach,NamHoc,DonVi,ChiTieuNguon,NguoiTao) OUTPUT inserted.Id VALUES(?,?,?,?,?)",
            *fields,
            user["TenDangNhap"],
        )
        identity = cursor.fetchone()[0]
        audit(cursor, user, "CREATE", "KEHOACHPTD", str(identity))
    return {"ok": True, "id": identity}


def checked_plan(data: dict) -> tuple:
    name = text(data, "TenKeHoach", 100)
    year = school_year(text(data, "NamHoc", 9))
    unit = text(data, "DonVi", 40)
    target = as_int(data, "ChiTieuNguon")
    return name, year, unit, target


def validate_plan(cursor, fields, identity=0):
    if not cursor.execute("SELECT 1 FROM HOCVIEN WHERE DonVi=?", fields[2]).fetchone():
        fail("Đơn vị không tồn tại")
    if cursor.execute(
        "SELECT 1 FROM KEHOACHPTD WHERE NamHoc=? AND DonVi=? AND Id<>?",
        fields[1],
        fields[2],
        identity,
    ).fetchone():
        fail("Đã có kế hoạch cho đơn vị và năm học này", 409)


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
        validate_plan(cursor, fields, identity)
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
