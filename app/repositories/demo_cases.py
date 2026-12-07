"""Optional, repeatable sample dossiers for presenting the whole process."""

import uuid

from ..config import ROOT
from ..services.workflow import perform
from .database import one_row, transaction


def sample_pdf() -> bytes:
    content = b"BT /F1 16 Tf 50 760 Td (Synthetic demo document) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length "
        + str(len(content)).encode()
        + b" >>\nstream\n"
        + content
        + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    result, offsets = b"%PDF-1.4\n", [0]
    for index, body in enumerate(objects, 1):
        offsets.append(len(result))
        result += str(index).encode() + b" 0 obj\n" + body + b"\nendobj\n"
    start = len(result)
    result += b"xref\n0 6\n0000000000 65535 f \n"
    result += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:])
    return (
        result
        + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"
        + str(start).encode()
        + b"\n%%EOF\n"
    )


def seed_demo_cases() -> dict:
    """Create four staged examples only when explicitly run on demo accounts."""
    samples = [(f"HVDEMO{i:02d}", f"Học viên minh họa {i}", i - 1) for i in range(1, 5)]
    with transaction() as connection:
        cursor = connection.cursor()
        if cursor.execute(
            "SELECT 1 FROM HOCVIEN WHERE MaHV=?", samples[0][0]
        ).fetchone():
            return {"created": 0}
        users = {
            name: one_row(
                cursor.execute(
                    "SELECT Id,TenDangNhap,MaNhom,PhamViDonVi FROM NGUOIDUNG WHERE TenDangNhap=?",
                    name,
                )
            )
            for name in ("canbo1", "chiuy1", "tochuc1")
        }
        if (
            not all(users.values())
            or not cursor.execute(
                "SELECT 1 FROM HOCVIEN WHERE MaHV=N'HV000001' AND HoTen=N'Học viên mẫu 01'"
            ).fetchone()
        ):
            raise RuntimeError("Chỉ tạo hồ sơ minh họa trên CSDL demo")
        canbo, chiuy, tochuc = (users[name] for name in ("canbo1", "chiuy1", "tochuc1"))
        pdf_dir = ROOT / "data" / "uploads"
        pdf_dir.mkdir(parents=True, exist_ok=True)
        for code, name, _ in samples:
            cursor.execute(
                "INSERT HOCVIEN(MaHV,HoTen,DonVi,Lop,KhoaHoc) VALUES(?,?,?,?,?)",
                code,
                name,
                canbo["PhamViDonVi"],
                "CNTT1",
                "K59",
            )
            perform(
                cursor,
                "1.1",
                {
                    "MaHV": code,
                    "NamHoc": "2025-2026",
                    "HocKy": "1",
                    "DiemTB": "8.5",
                    "XepLoaiHT": "Giỏi",
                    "XepLoaiRL": "Tốt",
                    "DiemChiHuy": "8",
                },
                canbo,
            )
            filename = f"{code}_{uuid.uuid5(uuid.NAMESPACE_DNS, code).hex}.pdf"
            (pdf_dir / filename).write_bytes(sample_pdf())
        cursor.execute(
            "INSERT TIEUCHIXET(TenDot,NamHoc,DiemToiThieu,XepLoaiRLToiThieu,DiemChiHuyToiThieu,TrangThaiDuyet,NguoiTao) "
            "VALUES(N'Đợt minh họa',N'2025-2026',7,N'Khá',7,3,N'tochuc1')"
        )
        source = perform(
            cursor,
            "1.2",
            {
                "TenDot": "Nguồn minh họa",
                "NamHoc": "2025-2026",
                "DonVi": canbo["PhamViDonVi"],
                "NgayLap": "2025-01-02",
                "MaHVList": ",".join(code for code, _, _ in samples),
            },
            canbo,
        )["list_id"]
        perform(cursor, "1.3", {"DsNguonId": source, "KetQua": "Thông qua"}, chiuy)
        for code, _, stage in samples:
            if stage == 0:
                continue
            file = f"{code}_{uuid.uuid5(uuid.NAMESPACE_DNS, code).hex}.pdf"

            def run(step, actor, **values):
                return perform(cursor, step, {"MaHV": code, **values}, actor)

            run("1.4", canbo, SoGiay=f"CN-{code}", NgayCap="2025-01-04")
            run("1.5", chiuy, NgayNop="2025-01-06", NoiDung="Đơn xin vào Đảng giả lập")
            run(
                "1.6",
                chiuy,
                NgayNop="2025-01-07",
                QueQuan="Hà Nội",
                DanToc="Kinh",
                TonGiao="Không",
                NoiO="Hà Nội",
                LichSuBanThan="Thông tin giả lập",
                ThanNhan=[
                    {"QuanHe": "Bố", "HoTen": "Thân nhân minh họa", "TonGiao": "Không"}
                ],
            )
            run("1.7", chiuy, SoNQ=f"DOAN-{code}", NgayNQ="2025-01-08", TepDinhKem=file)
            run("1.8", chiuy, MaDV="DV001", NgayGT="2025-01-09", TepDinhKem=file)
            run(
                "2.1",
                tochuc,
                SoPhieu=f"XM-{code}",
                NgayLap="2025-01-10",
                KetQua="Đã xác minh",
                ChiTietXacMinh=[
                    {"NoiDung": "Xác minh thân nhân giả lập", "KetQua": "Phù hợp"}
                ],
            )
            if stage == 1:
                continue
            run("2.2", tochuc, KetLuan="Đạt", NgayThamTra="2025-01-12")
            run(
                "2.3",
                chiuy,
                NgayLap="2025-01-13",
                YKienDoan="Đồng ý",
                YKienCuTru="Đồng ý",
            )

            def resolution(step, actor, number, day, total):
                run(
                    step,
                    actor,
                    SoNQ=f"{number}-{code}",
                    NgayHop=day,
                    TongSo=total,
                    CoMat=total,
                    TanThanh=total,
                    TepDinhKem=file,
                )

            resolution("2.4", chiuy, "CBKN", "2025-01-20", 2)
            run("2.5", tochuc, NgayThamDinh="2025-01-22", KetQua="Đạt")
            resolution("2.6", tochuc, "DUKN", "2025-01-25", 3)
            run(
                "2.7",
                tochuc,
                SoQD=f"QD-KN-{code}",
                NgayQD="2025-02-01",
                TepDinhKem=file,
            )
            run("2.8", chiuy, NgayLe="2025-02-05", MaDVGiupDo="DV001")
            if stage == 2:
                continue
            run("3.1", chiuy, NgayNop="2026-02-06", NoiDung="Tự kiểm điểm giả lập")
            run(
                "3.2",
                chiuy,
                MaDV="DV001",
                NgayLap="2026-02-07",
                UuDiem="Tốt",
                KhuyetDiem="Tiếp tục rèn luyện",
                DeNghi="Công nhận chính thức",
            )
            run(
                "3.3",
                chiuy,
                NgayLap="2026-02-08",
                YKienDoan="Đồng ý",
                YKienCuTru="Đồng ý",
            )
            resolution("3.4", chiuy, "CBCT", "2026-02-10", 2)
            resolution("3.5", tochuc, "DUCT", "2026-02-12", 3)
            run(
                "3.6",
                tochuc,
                SoQD=f"QD-CT-{code}",
                NgayQD="2026-02-15",
                TepDinhKem=file,
            )
    return {"created": len(samples)}
