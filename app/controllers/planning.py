from __future__ import annotations
import html
from fastapi import APIRouter, Depends, Response
from ..repositories.database import all_rows, connect, one_row, transaction
from ..services.source import build_report_data
from ..services.workflow import audit, fail
from ..services.validation import text, school_year, score, as_int, REVIEW_RANK
from .auth import csrf, role, session

router = APIRouter()


def _vn_date(value: str | None) -> str:
    if not value:
        return "—"
    parts = value[:10].split("-")
    return f"{parts[2]}/{parts[1]}/{parts[0]}" if len(parts) == 3 else value


def _pct_text(value: float) -> str:
    return f"{value:.1f}%"


def _criteria_summary(criteria: dict | None) -> str:
    if not criteria:
        return "Chưa có tiêu chí đã thông qua"
    return (
        f"{criteria['TenDot']} (Kết quả học tập (thang 4) >= {criteria['DiemToiThieu']:.2f}; "
        f"Đánh giá 508 (thang 10) >= {criteria['DiemChiHuyToiThieu']:.2f}; "
        f"Rèn luyện >= {criteria['XepLoaiRLToiThieu']})"
    )


def _periods_summary(periods: list[dict]) -> str:
    return "; ".join(f"HK{p['HocKy']} {p['NamHoc']}" for p in periods)


@router.get("/api/reports")
def report(
    year: str, unit: str | None = None, semester: int = 1, user: dict = Depends(session)
):
    role(user, "canbo", "chiuy", "tochuc")
    with connect() as connection:
        data = build_report_data(connection.cursor(), year, user, unit, semester)
    return data["summary"]


@router.get("/api/reports/detail")
def report_detail(
    year: str, unit: str | None = None, semester: int = 1, user: dict = Depends(session)
):
    role(user, "canbo", "chiuy", "tochuc")
    with connect() as connection:
        return build_report_data(connection.cursor(), year, user, unit, semester)


@router.get("/api/reports/export-excel")
def export_report_excel(year: str, semester: int = 1, user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc")
    with connect() as connection:
        data = build_report_data(connection.cursor(), year, user, None, semester)

    meta = data["meta"]
    e = lambda v: html.escape("" if v is None else str(v))

    def html_table(headers, rows, total_row=None, numeric_from=2):
        head = "".join(f"<th>{e(h)}</th>" for h in headers)
        body_rows = []
        for r in rows:
            cells = "".join(
                f'<td class="{"num" if i >= numeric_from else ""}">{e(v)}</td>'
                for i, v in enumerate(r)
            )
            body_rows.append(f"<tr>{cells}</tr>")
        if total_row:
            cells = "".join(
                f'<td class="total {"num" if i >= numeric_from else ""}">{e(v)}</td>'
                for i, v in enumerate(total_row)
            )
            body_rows.append(f"<tr>{cells}</tr>")
        return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>"

    unit_rows = [
        [
            idx,
            r["DonVi"],
            r["SoHocVien"],
            r["DuDieuKien"],
            _pct_text(r["TyLeDuDieuKien"]),
            r["ChuaDuDieuKien"],
            r["DatChuaVaoNguon"],
            r["TrongNguon"],
            r["DaBoiDuong"],
            _pct_text(r["TyLeBoiDuong"]),
            r["ChiTieu"],
            _pct_text(r["TyLeDatChiTieu"]),
            r["ConThieu"],
            r["DeXuat"],
            r["GiamDiem"],
            r["ConKyLuat"],
        ]
        for idx, r in enumerate(data["summary"], start=1)
    ]
    t = data["summary_total"]
    unit_total = [
        "",
        t["DonVi"],
        t["SoHocVien"],
        t["DuDieuKien"],
        _pct_text(t["TyLeDuDieuKien"]),
        t["ChuaDuDieuKien"],
        t["DatChuaVaoNguon"],
        t["TrongNguon"],
        t["DaBoiDuong"],
        _pct_text(t["TyLeBoiDuong"]),
        t["ChiTieu"],
        _pct_text(t["TyLeDatChiTieu"]),
        t["ConThieu"],
        t["DeXuat"],
        t["GiamDiem"],
        t["ConKyLuat"],
    ]

    class_rows = [
        [
            idx,
            r["DonVi"],
            r["KhoaHoc"],
            r["Lop"],
            r["SoHocVien"],
            r["DuDieuKien"],
            _pct_text(r["TyLeDuDieuKien"]),
            r["ChuaDuDieuKien"],
            r["DatChuaVaoNguon"],
            r["TrongNguon"],
            r["DaBoiDuong"],
            r["GiamDiem"],
            r["ConKyLuat"],
        ]
        for idx, r in enumerate(data["by_class"], start=1)
    ]
    ct = data["class_total"]
    class_total = [
        "",
        ct["DonVi"],
        "",
        "",
        ct["SoHocVien"],
        ct["DuDieuKien"],
        _pct_text(ct["TyLeDuDieuKien"]),
        ct["ChuaDuDieuKien"],
        ct["DatChuaVaoNguon"],
        ct["TrongNguon"],
        ct["DaBoiDuong"],
        ct["GiamDiem"],
        ct["ConKyLuat"],
    ]

    list_rows = [
        [
            idx,
            item["TenDot"],
            item["DonVi"],
            f"HK{item['HocKyXet']}",
            _vn_date(item["NgayLap"]),
            item["SoHocVien"],
            item["TrangThaiTen"],
            _vn_date(item["NgayDuyet"]),
            item["YKien"] or "—",
        ]
        for idx, item in enumerate(data["source_lists"], start=1)
    ] or [
        [
            "",
            "Chưa có đợt xét danh sách nguồn nào trong năm học này",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
        ]
    ]

    reason_rows = [
        [idx, item["LyDo"], item["SoHocVien"], _pct_text(item["TyLe"])]
        for idx, item in enumerate(data["failure_reasons"], start=1)
    ] or [["", "Tất cả học viên đều đạt điều kiện", 0, "0.0%"]]

    doc = f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<style>
  body {{ font-family: "Times New Roman", Arial, sans-serif; font-size: 11pt; }}
  h1 {{ font-size: 15pt; margin: 0 0 8px; }}
  h2 {{ font-size: 12pt; margin: 16px 0 6px; color: #16324f; }}
  table {{ border-collapse: collapse; width: 100%; margin-bottom: 12px; }}
  th, td {{ border: 1px solid #6b7d90; padding: 5px 8px; vertical-align: middle; }}
  th {{ background: #e8eef5; font-weight: bold; text-align: center; }}
  td.num {{ text-align: right; }}
  td.total {{ background: #f4f7fa; font-weight: bold; }}
  table.meta td {{ border: none; padding: 2px 8px 2px 0; }}
</style>
</head>
<body>
  <h1>BÁO CÁO THỐNG KÊ NGUỒN PHÁT TRIỂN ĐẢNG</h1>
  <table class="meta">
    <tr><td><b>Năm học:</b></td><td>{e(meta['NamHoc'])}</td><td><b>Học kỳ xét:</b></td><td>Học kỳ {e(meta['HocKyXet'])}</td></tr>
    <tr><td><b>3 học kỳ đánh giá:</b></td><td>{e(_periods_summary(data['periods']))}</td><td><b>Phạm vi đơn vị:</b></td><td>{e(meta['PhamViDonVi'])}</td></tr>
    <tr><td><b>Tiêu chí áp dụng:</b></td><td>{e(_criteria_summary(data['criteria']))}</td><td><b>Ngày xuất:</b></td><td>{e(_vn_date(meta['NgayXuat']))}</td></tr>
    <tr><td><b>Người lập báo cáo:</b></td><td colspan="3">{e(meta['NguoiLap'])}</td></tr>
  </table>

  <h2>I. BẢNG TỔNG HỢP CHỈ TIÊU NGUỒN PHÁT TRIỂN ĐẢNG THEO ĐƠN VỊ</h2>
  {html_table(
      ["STT", "Đơn vị", "Tổng số HV", "Đủ ĐK", "Tỷ lệ đủ ĐK (%)", "Chưa đủ ĐK", "Đạt chưa vào nguồn", "Đã vào nguồn", "Đã bồi dưỡng", "Tỷ lệ BD/nguồn (%)", "Chỉ tiêu", "Tỷ lệ đạt CT (%)", "Còn thiếu", "Có thể bổ sung", "Giảm điểm (>0.5)", "Còn kỷ luật"],
      unit_rows,
      unit_total,
      numeric_from=2,
  )}

  <h2>II. BẢNG THỐNG KÊ CHI TIẾT THEO KHÓA / LỚP</h2>
  {html_table(
      ["STT", "Đơn vị", "Khóa", "Lớp", "Tổng số HV", "Đủ ĐK", "Tỷ lệ đủ ĐK (%)", "Chưa đủ ĐK", "Đạt chưa vào nguồn", "Đã vào nguồn", "Đã bồi dưỡng", "Giảm điểm (>0.5)", "Còn kỷ luật"],
      class_rows,
      class_total,
      numeric_from=4,
  )}

  <h2>III. BẢNG TỔNG HỢP CÁC ĐỢT XÉT DANH SÁCH NGUỒN TRONG NĂM HỌC</h2>
  {html_table(
      ["STT", "Tên đợt", "Đơn vị", "Học kỳ xét", "Ngày lập", "Số học viên", "Trạng thái duyệt", "Ngày duyệt", "Ý kiến chi ủy"],
      list_rows,
      numeric_from=99,
  )}

  <h2>IV. BẢNG PHÂN TÍCH NGUYÊN NHÂN CHƯA ĐỦ ĐIỀU KIỆN</h2>
  {html_table(
      ["STT", "Nguyên nhân chưa đạt", "Số học viên", "Tỷ lệ / tổng chưa đạt (%)"],
      reason_rows,
      numeric_from=2,
  )}
</body>
</html>"""
    filename = f"bao-cao-nguon-{year}-HK{semester}.xls"
    return Response(
        "\ufeff" + doc,
        media_type="application/vnd.ms-excel; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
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
    command = score(data, "DiemChiHuyToiThieu", maximum=10)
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
