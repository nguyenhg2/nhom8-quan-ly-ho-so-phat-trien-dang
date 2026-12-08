"""Dossier viewing, printable records, and attachments."""

from __future__ import annotations
import re
import uuid
from datetime import date
from html import escape
from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from ..config import ROOT
from ..repositories.biodata import read_biodata
from ..repositories.database import (
    all_rows,
    connect,
    one_row,
    transaction,
    vietnamese_name_order,
)
from ..services.workflow import audit, fail, student_row
from .auth import csrf, role, session

router = APIRouter()


RESOLUTION_FIELDS = (
    "SoNQ,NgayHop,TongSo,CoMat,TanThanh,TyLeTanThanh,TrangThaiDuyet,TepDinhKem"
)
CASE_FIELDS = {
    "GIAYCNBD": "SoGiay,NgayCap,TepDinhKem",
    "DONXIN": "NgayNop,NoiDung,TepDinhKem",
    "LYLICH": "NgayNop,QueQuan,DanToc,NgayThamTra,KetLuanThamTra",
    "NQGIOITHIEUDOAN": "SoNQ,NgayNQ,TepDinhKem",
    "GIAYGT": "MaDV,NgayGT,TepDinhKem",
    "PHIEUXACMINH": "SoPhieu,NgayLap,KetQua,TepDinhKem",
    "TONGHOPYKIEN": "NgayLap,YKienDoan,YKienCuTru,KetLuan",
    "NQKETNAP": RESOLUTION_FIELDS,
    "THAMDINH": "NgayThamDinh,KetQua,GhiChu",
    "NQDANGUYKN": RESOLUTION_FIELDS,
    "LEKETNAP": "NgayLe,MaDVGiupDo",
    "BANTUKD": "NgayNop,NoiDung,TepDinhKem",
    "BANNHANXET": "NgayLap,MaDV,UuDiem,KhuyetDiem,DeNghi",
    "TONGHOPYKIENDB": "NgayLap,YKienDoan,YKienCuTru",
    "NQCHINHTHUC": RESOLUTION_FIELDS,
    "NQDANGUYCT": RESOLUTION_FIELDS,
}
CASE_READ = {
    "canbo": {"GIAYCNBD"},
    "chiuy": set(CASE_FIELDS) - {"THAMDINH"},
    "tochuc": set(CASE_FIELDS),
    "hocvien": set(CASE_FIELDS)
    - {"PHIEUXACMINH", "THAMDINH", "TONGHOPYKIEN", "BANNHANXET", "TONGHOPYKIENDB"},
}
FILE_TABLES = {table for table, fields in CASE_FIELDS.items() if "TepDinhKem" in fields}


@router.get("/api/cases")
def cases(
    q: str = "",
    sort: str = "HoTen",
    direction: str = "asc",
    user: dict = Depends(session),
):
    role(user, "canbo", "chiuy", "tochuc", "hocvien")
    columns = {
        "MaHV": "v.MaHV",
        "HoTen": "v.HoTen",
        "DonVi": "v.DonVi",
        "Lop": "v.Lop",
        "TienTrinh": "CASE WHEN k.MaHV IS NULL THEN v.TienTrinh ELSE N'Không kết nạp' END",
    }
    if sort not in columns or direction not in ("asc", "desc"):
        fail("Tiêu chí sắp xếp không hợp lệ")
    query = (
        "SELECT TOP 200 v.MaHV,v.HoTen,v.DonVi,v.Lop,"
        "CASE WHEN k.MaHV IS NULL THEN v.TienTrinh ELSE N'Không kết nạp' END AS TienTrinh "
        "FROM V_TIENTRINH_HOSO v LEFT JOIN HOSOKETTHUC k ON k.MaHV=v.MaHV "
        "WHERE (v.MaHV LIKE ? OR v.HoTen LIKE ?)"
    )
    params: list = [f"%{q[:60]}%", f"%{q[:60]}%"]
    if user["MaNhom"] in ("canbo", "chiuy"):
        query += " AND DonVi=?"
        params.append(user["PhamViDonVi"])
    if user["MaNhom"] == "hocvien":
        query += " AND v.MaHV=?"
        params.append(user["MaHV"])
    order = (
        vietnamese_name_order("v.HoTen", direction.upper())
        if sort == "HoTen"
        else f"{columns[sort]} {direction.upper()}"
    )
    query += f" ORDER BY {order}"
    if sort != "MaHV":
        query += ", v.MaHV"
    with connect() as connection:
        return all_rows(connection.cursor().execute(query, *params))


@router.get("/api/cases/{code}")
def case_detail(code: str, user: dict = Depends(session)):
    with transaction() as connection:
        cursor = connection.cursor()
        person = student_row(cursor, code, user)
        source = all_rows(
            cursor.execute(
                "SELECT d.Id,d.TenDot,d.NamHoc,d.TrangThaiDuyet,d.NgayDuyet FROM DSNGUON d JOIN CT_DSNGUON c ON c.DsNguonId=d.Id WHERE c.MaHV=? ORDER BY d.Id DESC",
                code,
            )
        )
        steps = {}
        for table, fields in CASE_FIELDS.items():
            records = (
                all_rows(
                    cursor.execute(
                        f"SELECT Id,{fields} FROM {table} WHERE MaHV=? ORDER BY Id DESC",
                        code,
                    )
                )
                if table in CASE_READ[user["MaNhom"]]
                else []
            )
            if user["MaNhom"] == "hocvien" and table == "LYLICH":
                for record in records:
                    record["KetLuanThamTra"] = None
            steps[table] = records
        decisions = (
            all_rows(
                cursor.execute(
                    "SELECT Id,Loai,SoQD,NgayQD,TepDinhKem FROM QUYETDINH WHERE MaHV=?",
                    code,
                )
            )
            if user["MaNhom"] != "canbo"
            else []
        )
        verification_details = []
        if user["MaNhom"] == "tochuc":
            cursor.execute(
                "OPEN SYMMETRIC KEY HoSoAES DECRYPTION BY CERTIFICATE HoSoCert"
            )
            try:
                verification_details = all_rows(
                    cursor.execute(
                        "SELECT x.PhieuId,x.ThanNhanId,"
                        "CONVERT(NVARCHAR(MAX),DECRYPTBYKEY(x.NoiDung,1,CONVERT(VARBINARY(128),p.MaHV))) AS NoiDung,"
                        "x.KetQua FROM CT_PHIEUXACMINH x JOIN PHIEUXACMINH p ON p.Id=x.PhieuId "
                        "WHERE p.MaHV=? ORDER BY x.Id",
                        code,
                    )
                )
            finally:
                cursor.execute("CLOSE SYMMETRIC KEY HoSoAES")
        appraisal_history = (
            all_rows(
                cursor.execute(
                    "SELECT NgayThamDinh,KetQua,GhiChu,NguoiTao FROM LICHSUTHAMDINH WHERE MaHV=? ORDER BY Id",
                    code,
                )
            )
            if user["MaNhom"] == "tochuc"
            else []
        )
        amendments = all_rows(
            cursor.execute(
                "SELECT Id,BangDuLieu,KhoaBanGhi,TruongDuLieu,GiaTriCu,NoiDungDeNghi,LyDo,LyDoXuLy,NgayDuyet FROM YEUCAUDIEUCHINH WHERE MaHV=? AND TrangThai=N'Chấp thuận' ORDER BY Id DESC",
                code,
            )
        )
        if user["MaNhom"] == "canbo":
            amendments = [
                item
                for item in amendments
                if item["BangDuLieu"] in ("HOCVIEN", "DSNGUON")
            ]
        result_fields = (
            "Id,NamHoc,HocKy,DiemTB,DiemChiHuy,XepLoaiHT,XepLoaiRL,KyLuatDen"
        )
        if user["MaNhom"] == "tochuc":
            result_fields += ",CONVERT(NVARCHAR(MAX),DECRYPTBYKEY(HinhThucKyLuat,1,CONVERT(VARBINARY(128),MaHV))) AS HinhThucKyLuat"
            cursor.execute(
                "OPEN SYMMETRIC KEY HoSoAES DECRYPTION BY CERTIFICATE HoSoCert"
            )
        try:
            results = all_rows(
                cursor.execute(
                    f"SELECT {result_fields} FROM KETQUAHTRL WHERE MaHV=? ORDER BY NamHoc DESC,HocKy DESC",
                    code,
                )
            )
        finally:
            if user["MaNhom"] == "tochuc":
                cursor.execute("CLOSE SYMMETRIC KEY HoSoAES")
        if verification_details or any(x.get("HinhThucKyLuat") for x in results):
            audit(cursor, user, "VIEW_SENSITIVE", "HOCVIEN", code)
        bio, relatives = None, []
        if user["MaNhom"] == "tochuc":
            bio, relatives = read_biodata(cursor, code)
            if bio:
                audit(cursor, user, "VIEW_BIODATA", "LYLICH", code)
                views = cursor.execute(
                    "SELECT COUNT(DISTINCT MaDoiTuong) FROM NHATKYTHAOTAC WHERE NguoiDungId=? AND HanhDong=N'VIEW_BIODATA' AND ThoiGian>DATEADD(MINUTE,-10,SYSUTCDATETIME())",
                    user["Id"],
                ).fetchval()
                if (
                    views >= 10
                    and not cursor.execute(
                        "SELECT 1 FROM SUKIENGIAMSAT WHERE NguoiDungId=? AND LoaiSuKien=N'Xem lý lịch hàng loạt' AND ThoiGian>DATEADD(MINUTE,-10,SYSUTCDATETIME())",
                        user["Id"],
                    ).fetchone()
                ):
                    cursor.execute(
                        "INSERT SUKIENGIAMSAT(NguoiDungId,LoaiSuKien,MucDo,NoiDung) VALUES(?,N'Xem lý lịch hàng loạt',3,?)",
                        user["Id"],
                        f"Đã xem {views} lý lịch trong 10 phút",
                    )
        elif steps["LYLICH"]:
            bio = {
                "QueQuan": steps["LYLICH"][0]["QueQuan"],
                "DanToc": steps["LYLICH"][0]["DanToc"],
                "TonGiao": "••••••",
                "NoiO": "••••••",
                "HoanCanhKinhTe": "••••••",
                "LichSuBanThan": "••••••",
            }
        status = cursor.execute(
            "SELECT TienTrinh FROM V_TIENTRINH_HOSO WHERE MaHV=?", code
        ).fetchval()
        closure = (
            one_row(
                cursor.execute(
                    "SELECT NgayKetThuc,LyDo,NgayXoaNhayCam FROM HOSOKETTHUC WHERE MaHV=?",
                    code,
                )
            )
            if user["MaNhom"] != "canbo"
            else None
        )
        if (
            closure
            or cursor.execute("SELECT 1 FROM HOSOKETTHUC WHERE MaHV=?", code).fetchone()
        ):
            status = "Không kết nạp"
    return {
        "student": person,
        "status": status,
        "source": source,
        "steps": steps,
        "decisions": decisions,
        "results": results,
        "biodata": bio,
        "relatives": relatives,
        "verification_details": verification_details,
        "appraisal_history": appraisal_history,
        "amendments": amendments,
        "closure": closure,
    }


@router.post("/api/cases/{code}/non-admission")
def close_non_admission(code: str, data: dict, user: dict = Depends(csrf)):
    role(user, "tochuc")
    reason = str(data.get("LyDo") or "").strip()
    try:
        day = date.fromisoformat(str(data.get("NgayKetThuc")))
    except ValueError:
        fail("Ngày kết thúc không hợp lệ")
    if not reason or len(reason) > 500 or day > date.today():
        fail("Cần ngày kết thúc không ở tương lai và lý do tối đa 500 ký tự")
    with transaction() as connection:
        cursor = connection.cursor()
        student_row(cursor, code, user)
        if (
            cursor.execute(
                "SELECT 1 FROM QUYETDINH WHERE MaHV=? AND Loai=N'Kết nạp'", code
            ).fetchone()
            or cursor.execute("SELECT 1 FROM LEKETNAP WHERE MaHV=?", code).fetchone()
        ):
            fail("Học viên đã được kết nạp", 409)
        if cursor.execute("SELECT 1 FROM HOSOKETTHUC WHERE MaHV=?", code).fetchone():
            fail("Hồ sơ đã được đóng", 409)
        cursor.execute(
            "INSERT HOSOKETTHUC(MaHV,NgayKetThuc,LyDo,NguoiXacNhan) VALUES(?,?,?,?)",
            code,
            day,
            reason,
            user["Id"],
        )
        audit(cursor, user, "NON_ADMISSION", "HOCVIEN", code, reason)
    return {"ok": True}


DOCUMENT_TITLES = {
    "KETQUAHTRL": "Kết quả học tập, rèn luyện",
    "GIAYCNBD": "Giấy chứng nhận bồi dưỡng",
    "DONXIN": "Đơn xin vào Đảng",
    "LYLICH": "Lý lịch người xin vào Đảng",
    "NQGIOITHIEUDOAN": "Nghị quyết giới thiệu đoàn viên",
    "GIAYGT": "Giấy giới thiệu người vào Đảng",
    "PHIEUXACMINH": "Phiếu thẩm tra xác minh",
    "TONGHOPYKIEN": "Tổng hợp ý kiến nhận xét",
    "NQKETNAP": "Nghị quyết chi bộ đề nghị kết nạp",
    "THAMDINH": "Kết quả thẩm định hồ sơ",
    "NQDANGUYKN": "Nghị quyết đảng ủy đề nghị kết nạp",
    "LEKETNAP": "Ghi nhận lễ kết nạp",
    "BANTUKD": "Bản tự kiểm điểm",
    "BANNHANXET": "Bản nhận xét đảng viên dự bị",
    "TONGHOPYKIENDB": "Tổng hợp ý kiến đảng viên dự bị",
    "NQCHINHTHUC": "Nghị quyết chi bộ công nhận chính thức",
    "NQDANGUYCT": "Nghị quyết đảng ủy công nhận chính thức",
    "QUYETDINH": "Quyết định của Đảng ủy Học viện",
}
DOCUMENT_LABELS = {
    "NamHoc": "Năm học",
    "HocKy": "Học kỳ",
    "DiemTB": "Điểm trung bình",
    "DiemChiHuy": "Điểm năng lực chỉ huy",
    "XepLoaiHT": "Xếp loại học tập",
    "XepLoaiRL": "Xếp loại rèn luyện",
    "KyLuatDen": "Kỷ luật đến ngày",
    "HinhThucKyLuat": "Hình thức kỷ luật",
    "SoGiay": "Số giấy",
    "SoNQ": "Số nghị quyết",
    "SoPhieu": "Số phiếu",
    "SoQD": "Số quyết định",
    "NgayCap": "Ngày cấp",
    "NgayNop": "Ngày nộp",
    "NgayLap": "Ngày lập",
    "NgayNQ": "Ngày nghị quyết",
    "NgayGT": "Ngày giới thiệu",
    "NgayHop": "Ngày họp",
    "NgayQD": "Ngày quyết định",
    "NgayLe": "Ngày lễ",
    "NgayThamTra": "Ngày thẩm tra",
    "NgayThamDinh": "Ngày thẩm định",
    "KetLuanThamTra": "Kết luận thẩm tra",
    "QueQuan": "Quê quán",
    "DanToc": "Dân tộc",
    "TonGiao": "Tôn giáo",
    "NoiO": "Nơi ở",
    "LichSuBanThan": "Lịch sử bản thân",
    "HoanCanhKinhTe": "Hoàn cảnh kinh tế",
    "NoiDung": "Nội dung",
    "KetQua": "Kết quả",
    "KetLuan": "Kết luận",
    "GhiChu": "Ghi chú",
    "YKienDoan": "Ý kiến Đoàn",
    "YKienCuTru": "Ý kiến nơi cư trú",
    "UuDiem": "Ưu điểm",
    "KhuyetDiem": "Khuyết điểm",
    "DeNghi": "Đề nghị",
    "MaDV": "Đảng viên",
    "MaDVGiupDo": "Đảng viên giúp đỡ",
    "TongSo": "Tổng số",
    "CoMat": "Có mặt",
    "TanThanh": "Tán thành",
    "TyLeTanThanh": "Tỷ lệ tán thành",
    "Loai": "Loại quyết định",
}


@router.get(
    "/api/cases/{code}/documents/{table}/{identity}/print", response_class=HTMLResponse
)
def print_case_document(
    code: str, table: str, identity: int, user: dict = Depends(session)
):
    detail = case_detail(code, user)
    if table == "KETQUAHTRL":
        records = detail["results"]
    elif table == "QUYETDINH" and user["MaNhom"] != "canbo":
        records = detail["decisions"]
    elif table in CASE_READ[user["MaNhom"]]:
        records = detail["steps"][table]
    else:
        records = []
    record = next((item for item in records if item["Id"] == identity), None)
    if not record or table not in DOCUMENT_TITLES:
        fail("Không tìm thấy văn bản trong phạm vi được xem", 404)
    fields = {
        key: value
        for key, value in record.items()
        if key not in ("Id", "TepDinhKem", "PhienBan", "TrangThaiDuyet")
        and value is not None
    }
    if table == "LYLICH" and detail["biodata"]:
        fields.update(detail["biodata"])
    lines = "".join(
        f"<tr><th>{escape(DOCUMENT_LABELS.get(key, key))}</th><td>{escape(f'{float(value)*100:.1f}%' if key == 'TyLeTanThanh' else str(value))}</td></tr>"
        for key, value in fields.items()
    )
    if table == "LYLICH" and user["MaNhom"] == "tochuc":
        lines += "".join(
            f"<tr><th>Thân nhân</th><td>{escape(str(person['QuanHe']))}: {escape(str(person['HoTen']))}</td></tr>"
            for person in detail["relatives"]
        )
    if table == "PHIEUXACMINH" and user["MaNhom"] == "tochuc":
        lines += "".join(
            f"<tr><th>Nội dung xác minh</th><td>{escape(str(item['NoiDung'] or ''))} — {escape(str(item['KetQua'] or ''))}</td></tr>"
            for item in detail["verification_details"]
            if item["PhieuId"] == identity
        )
    with transaction() as connection:
        audit(connection.cursor(), user, "PRINT_DOC", table, str(identity), code)
    title = escape(DOCUMENT_TITLES[table])
    return HTMLResponse(
        "<!doctype html><html lang='vi'><meta charset='utf-8'>"
        f"<title>{title}</title><style>body{{font:16px Arial;max-width:800px;margin:36px auto;line-height:1.5}}"
        "h1{text-align:center;font-size:22px}table{width:100%;border-collapse:collapse}th,td{border:1px solid #bbb;padding:8px;text-align:left;vertical-align:top}th{width:32%}"
        ".sign{display:flex;justify-content:space-between;margin-top:55px}@media print{button{display:none}}</style><body>"
        f"<h1>{title.upper()}</h1><p>Học viên: {escape(detail['student']['HoTen'])} ({escape(code)}) · {escape(detail['student']['DonVi'])}</p>"
        f"<table>{lines}</table><div class='sign'><span>Người lập<br><em>(Ký, ghi rõ họ tên)</em></span><span>Người có thẩm quyền<br><em>(Ký, ghi rõ họ tên)</em></span></div>"
        "<p><button onclick='window.print()'>In văn bản</button></p></body></html>",
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'",
        },
    )


@router.post("/api/files")
async def upload_file(
    ma: str = Form(...), file: UploadFile = File(...), user: dict = Depends(csrf)
):
    role(user, "canbo", "chiuy", "tochuc")
    with connect() as connection:
        student_row(connection.cursor(), ma, user)
    content = await file.read(5_000_001)
    if len(content) > 5_000_000:
        fail("Tệp không được vượt quá 5 MB")
    if content.startswith(b"%PDF-"):
        extension = ".pdf"
    elif content.startswith(b"\x89PNG\r\n\x1a\n"):
        extension = ".png"
    elif content.startswith(b"\xff\xd8\xff"):
        extension = ".jpg"
    else:
        fail("Chỉ hỗ trợ PDF, PNG hoặc JPEG")
    name = f"{ma}_{uuid.uuid4().hex}{extension}"
    (ROOT / "data" / "uploads" / name).write_bytes(content)
    with transaction() as connection:
        audit(connection.cursor(), user, "UPLOAD", "HOCVIEN", ma, name)
    return {"name": name, "size": len(content)}


@router.get("/api/files/{name}")
def download_file(name: str, user: dict = Depends(session)):
    role(user, "canbo", "chiuy", "tochuc")
    if not re.fullmatch(r"[A-Z0-9-]{3,20}_[0-9a-f]{32}\.(pdf|png|jpg)", name):
        fail("Tên tệp không hợp lệ", 404)
    student = name.split("_", 1)[0]
    with connect() as connection:
        cursor = connection.cursor()
        student_row(cursor, student, user)
        tables = FILE_TABLES & CASE_READ[user["MaNhom"]]
        if user["MaNhom"] != "canbo":
            tables = tables | {"QUYETDINH"}
        if not any(
            cursor.execute(
                f"SELECT 1 FROM {table} WHERE MaHV=? AND TepDinhKem=?",
                student,
                name,
            ).fetchone()
            for table in tables
        ):
            fail("Không tìm thấy tệp", 404)
    path = ROOT / "data" / "uploads" / name
    if not path.is_file():
        fail("Không tìm thấy tệp", 404)
    media_type = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg"}[
        path.suffix
    ]
    return FileResponse(
        path,
        media_type=media_type,
        filename=name,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )
