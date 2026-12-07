"""Signed requests to collect missing information and link the returned record."""

from __future__ import annotations

from datetime import date
from html import escape

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse

from ..repositories.database import all_rows, connect, one_row, transaction
from ..services.workflow import as_date, as_int, audit, fail, student_row, value
from .auth import csrf, role, session

router = APIRouter()

RESULT_FIELDS = {
    "KETQUAHTRL": {"DiemTB", "XepLoaiHT", "XepLoaiRL", "DiemChiHuy", "KyLuatDen"},
    "CT_PHIEUXACMINH": {"NoiDung", "KetQua"},
}


def request_row(cursor, identity: int, user: dict, lock: bool = False) -> dict:
    hint = " WITH (UPDLOCK)" if lock else ""
    request = one_row(
        cursor.execute(
            f"SELECT r.*,h.HoTen,h.DonVi FROM YEUCAUDIEUCHINH r{hint} "
            "JOIN HOCVIEN h ON h.MaHV=r.MaHV WHERE r.Id=? AND r.LoaiYeuCau=N'Thu thập'",
            identity,
        )
    )
    if not request or (
        user["MaNhom"] == "chiuy" and request["DonVi"] != user["PhamViDonVi"]
    ):
        fail("Không tìm thấy yêu cầu trong phạm vi quản lý", 404)
    return request


@router.get("/api/collection-requests")
def collection_requests(user: dict = Depends(session)):
    role(user, "chiuy", "tochuc")
    scope = " AND h.DonVi=?" if user["MaNhom"] == "chiuy" else ""
    params = [user["PhamViDonVi"]] if scope else []
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                "SELECT r.Id,r.MaHV,r.BangDuLieu,r.TruongDuLieu,r.NoiDungDeNghi,r.LyDo,"
                "r.NguonYeuCau,r.HanTraLoi,r.CanhBaoId,r.SoVanBan,r.BangKetQua,r.KhoaKetQua,"
                "r.LyDoXuLy,r.TrangThai,r.NgayTao,h.HoTen,h.DonVi,"
                "CASE WHEN r.TrangThai=N'Chờ trả lời' AND r.HanTraLoi<CONVERT(date,DATEADD(HOUR,7,SYSUTCDATETIME())) THEN 1 ELSE 0 END AS QuaHan "
                "FROM YEUCAUDIEUCHINH r JOIN HOCVIEN h ON h.MaHV=r.MaHV "
                "WHERE r.LoaiYeuCau=N'Thu thập'" + scope + " ORDER BY r.Id DESC",
                *params,
            )
        )


@router.post("/api/collection-requests")
def create_collection_request(data: dict, user: dict = Depends(csrf)):
    role(user, "chiuy", "tochuc")
    student = value(data, "MaHV")
    table = value(data, "BangDuLieu")
    field = value(data, "TruongDuLieu")
    description = value(data, "NoiDungDeNghi")
    reason = value(data, "LyDo")
    paper = value(data, "SoVanBan")
    deadline = as_date(data, "HanTraLoi")
    if not all(
        isinstance(item, str)
        for item in (student, table, field, description, reason, paper)
    ):
        fail("Nội dung yêu cầu không hợp lệ")
    if table not in RESULT_FIELDS or field not in RESULT_FIELDS[table]:
        fail("Trường cần thu thập không hợp lệ")
    if (
        len(description) > 500
        or len(reason) > 1000
        or len(paper) > 80
        or deadline < date.today()
    ):
        fail("Nội dung, số văn bản hoặc hạn trả lời không hợp lệ")
    warning_id = data.get("CanhBaoId")
    if warning_id not in (None, ""):
        warning_id = as_int(data, "CanhBaoId")
        if warning_id <= 0:
            fail("Mã cảnh báo không hợp lệ")
    else:
        warning_id = None
    with transaction() as connection:
        cursor = connection.cursor()
        student_row(cursor, student, user)
        if cursor.execute("SELECT 1 FROM HOSOKETTHUC WHERE MaHV=?", student).fetchone():
            fail("Hồ sơ không kết nạp đã đóng", 409)
        if warning_id:
            warning = one_row(
                cursor.execute("SELECT MaHV,LoaiCB FROM CANHBAO WHERE Id=?", warning_id)
            )
            if (
                not warning
                or warning["MaHV"] != student
                or warning["LoaiCB"] not in ("THIEU_HS", "LECH_KH")
            ):
                fail("Cảnh báo không phù hợp với yêu cầu", 400)
        cursor.execute(
            "INSERT YEUCAUDIEUCHINH(MaHV,BangDuLieu,KhoaBanGhi,TruongDuLieu,NoiDungDeNghi,LyDo,"
            "TrangThai,NguoiYeuCau,LoaiYeuCau,NguonYeuCau,HanTraLoi,CanhBaoId,SoVanBan) "
            "OUTPUT inserted.Id VALUES(?,?,?,?,?,?,N'Chờ trả lời',?,N'Thu thập',?,?,?,?)",
            student,
            table,
            student,
            field,
            description,
            reason,
            user["Id"],
            "Cảnh báo" if warning_id else "Cán bộ",
            deadline,
            warning_id,
            paper,
        )
        identity = cursor.fetchone()[0]
        audit(cursor, user, "REQUEST_COLLECTION", "YEUCAUDIEUCHINH", str(identity))
    return {"ok": True, "id": identity}


@router.patch("/api/collection-requests/{identity}/result")
def record_collection_result(identity: int, data: dict, user: dict = Depends(csrf)):
    role(user, "chiuy", "tochuc")
    result_id = as_int(data, "KhoaKetQua")
    note = value(data, "LyDoXuLy")
    if result_id <= 0 or not isinstance(note, str) or len(note) > 300:
        fail("Mã kết quả hoặc ghi chú không hợp lệ")
    with transaction() as connection:
        cursor = connection.cursor()
        request = request_row(cursor, identity, user, lock=True)
        if request["TrangThai"] != "Chờ trả lời":
            fail("Yêu cầu đã có kết quả", 409)
        if cursor.execute(
            "SELECT 1 FROM HOSOKETTHUC WHERE MaHV=?", request["MaHV"]
        ).fetchone():
            fail("Hồ sơ không kết nạp đã đóng", 409)
        if request["BangDuLieu"] == "KETQUAHTRL":
            query = "SELECT 1 FROM KETQUAHTRL WHERE Id=? AND MaHV=?"
        else:
            query = (
                "SELECT 1 FROM CT_PHIEUXACMINH x JOIN PHIEUXACMINH p ON p.Id=x.PhieuId "
                "WHERE x.Id=? AND p.MaHV=?"
            )
        if not cursor.execute(query, result_id, request["MaHV"]).fetchone():
            fail("Kết quả không thuộc học viên của yêu cầu", 404)
        cursor.execute(
            "UPDATE YEUCAUDIEUCHINH SET TrangThai=N'Đã nhận',NguoiDuyet=?,NgayDuyet=SYSUTCDATETIME(),"
            "LyDoXuLy=?,BangKetQua=?,KhoaKetQua=? WHERE Id=?",
            user["Id"],
            note,
            request["BangDuLieu"],
            result_id,
            identity,
        )
        audit(cursor, user, "COLLECTION_RESULT", "YEUCAUDIEUCHINH", str(identity), note)
    return {"ok": True}


@router.get("/api/collection-requests/{identity}/results")
def collection_result_options(identity: int, user: dict = Depends(session)):
    role(user, "chiuy", "tochuc")
    with connect() as connection:
        cursor = connection.cursor()
        request = request_row(cursor, identity, user)
        if request["BangDuLieu"] == "KETQUAHTRL":
            rows = all_rows(
                cursor.execute(
                    "SELECT Id,NamHoc,HocKy,DiemTB FROM KETQUAHTRL WHERE MaHV=? ORDER BY Id DESC",
                    request["MaHV"],
                )
            )
            return [
                {
                    "Id": row["Id"],
                    "Label": f"{row['NamHoc']} · HK {row['HocKy']} · {row['DiemTB']} điểm",
                }
                for row in rows
            ]
        rows = all_rows(
            cursor.execute(
                "SELECT x.Id,p.SoPhieu,x.KetQua FROM CT_PHIEUXACMINH x "
                "JOIN PHIEUXACMINH p ON p.Id=x.PhieuId WHERE p.MaHV=? ORDER BY x.Id DESC",
                request["MaHV"],
            )
        )
        return [
            {
                "Id": row["Id"],
                "Label": f"{row['SoPhieu']} · {(row['KetQua'] or '')[:60]}",
            }
            for row in rows
        ]


@router.get("/api/collection-requests/{identity}/print", response_class=HTMLResponse)
def print_collection_request(identity: int, user: dict = Depends(session)):
    role(user, "chiuy", "tochuc")
    with connect() as connection:
        request = request_row(connection.cursor(), identity, user)
    fields = [
        ("Học viên", f"{request['MaHV']} · {request['HoTen']}"),
        ("Đơn vị", request["DonVi"]),
        ("Số văn bản đã ký", request["SoVanBan"]),
        ("Dữ liệu cần xác minh", f"{request['BangDuLieu']}.{request['TruongDuLieu']}"),
        ("Nội dung", request["NoiDungDeNghi"]),
        ("Lý do", request["LyDo"]),
        ("Hạn trả lời", request["HanTraLoi"]),
    ]
    lines = "".join(
        f"<p><strong>{escape(label)}:</strong> {escape(str(text))}</p>"
        for label, text in fields
    )
    return HTMLResponse(
        "<!doctype html><html lang='vi'><meta charset='utf-8'><title>Phiếu đề nghị thu thập</title>"
        "<style>body{font:16px Arial;max-width:780px;margin:40px auto;line-height:1.6}"
        "h1{text-align:center;font-size:22px}.sign{display:flex;justify-content:space-between;margin-top:60px}"
        "@media print{button{display:none}}</style><body>"
        f"<h1>PHIẾU ĐỀ NGHỊ XÁC MINH, BỔ SUNG THÔNG TIN</h1><p>Số yêu cầu: {identity}</p>"
        f"{lines}<p>Phiếu này được chuyển theo văn bản đã ký; hệ thống không tự gửi ra ngoài.</p>"
        "<div class='sign'><span>Người lập<br><em>(Ký, ghi rõ họ tên)</em></span>"
        "<span>Người có thẩm quyền<br><em>(Ký, ghi rõ họ tên)</em></span></div>"
        "<p><button onclick='window.print()'>In phiếu</button></p></body></html>",
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'",
        },
    )
