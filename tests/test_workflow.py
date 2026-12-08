"""Integration checks against a fresh, isolated local SQL Server database."""

from __future__ import annotations

import os
import uuid
from datetime import date, timedelta
from pathlib import Path

os.environ["HTTT_DB_NAME"] = "HTTT_PTD_Test_" + uuid.uuid4().hex[:12]

import pytest
from fastapi.testclient import TestClient

from app.repositories.database import connect, init_db, run_script
from app.main import app


@pytest.fixture(scope="module")
def clients():
    with TestClient(app):
        role_clients = {}
        for role, name in {
            "canbo": "canbo1",
            "chiuy": "chiuy1",
            "tochuc": "tochuc1",
            "hocvien": "hocvien1",
            "quantri": "admin",
        }.items():
            client = TestClient(app)
            response = client.post(
                "/api/login", json={"username": name, "password": "Demo@12345"}
            )
            assert response.status_code == 200, response.text
            client.csrf = response.json()["csrf"]
            role_clients[role] = client
        yield role_clients
        for client in role_clients.values():
            client.close()
    # This unique name was created by this test module only.
    database = os.environ["HTTT_DB_NAME"]
    with connect("master", autocommit=True) as connection:
        cursor = connection.cursor()
        cursor.execute(
            f"ALTER DATABASE [{database}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE"
        )
        cursor.execute(f"DROP DATABASE [{database}]")


def post(client, path, data):
    return client.post(path, json=data, headers={"X-CSRF-Token": client.csrf})


def patch(client, path, data=None):
    return client.patch(path, json=data or {}, headers={"X-CSRF-Token": client.csrf})


def delete(client, path, data=None):
    return client.request(
        "DELETE", path, json=data, headers={"X-CSRF-Token": client.csrf}
    )


def upload(client, student="202301207"):
    result = client.post(
        "/api/files",
        data={"ma": student},
        files={
            "file": (
                "scan.pdf",
                b"%PDF-1.4\nsynthetic test scan\n%%EOF",
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": client.csrf},
    )
    assert result.status_code == 200, result.text
    return result.json()["name"]


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def test_complete_case_and_controls(clients):
    canbo, chiuy, tochuc, hocvien, admin = (
        clients[key] for key in ("canbo", "chiuy", "tochuc", "hocvien", "quantri")
    )
    target = "202301207"  # synthetic student in Đại đội 159, Tiểu đoàn 1
    assert (
        post(
            canbo, "/api/students", {"MaHV": "HVTEST001", "HoTen": "Sai mã"}
        ).status_code
        == 400
    )
    ok(post(canbo, "/api/students", {"MaHV": "202399901", "HoTen": "Học viên thử"}))
    ok(patch(canbo, "/api/students/202399901", {"HoTen": "Học viên đã sửa"}))
    assert delete(chiuy, "/api/students/202399901").status_code == 403
    assert delete(canbo, "/api/students/202201202").status_code == 403
    ok(delete(canbo, "/api/students/202399901"))
    assert delete(canbo, f"/api/students/{target}").status_code == 409
    ok(
        post(
            canbo,
            "/api/students",
            {"MaHV": "202399902", "HoTen": "Học viên điểm thử"},
        )
    )
    ok(
        post(
            canbo,
            "/api/actions/1.1",
            {
                "MaHV": "202399902",
                "NamHoc": "2024-2025",
                "HocKy": 1,
                "DiemTB": 8,
                "XepLoaiHT": "Giỏi",
                "XepLoaiRL": "Tốt",
            },
        )
    )
    result_id = ok(canbo.get("/api/cases/202399902"))["results"][0]["Id"]
    assert delete(chiuy, f"/api/results/{result_id}").status_code == 403
    with connect() as connection:
        outside_result = (
            connection.cursor()
            .execute("SELECT TOP 1 Id FROM KETQUAHTRL WHERE MaHV=N'202201202'")
            .fetchval()
        )
    assert delete(canbo, f"/api/results/{outside_result}").status_code == 404
    ok(delete(canbo, f"/api/results/{result_id}"))
    assert delete(canbo, f"/api/results/{result_id}").status_code == 404
    ok(delete(canbo, "/api/students/202399902"))
    ok(
        post(
            chiuy,
            "/api/members",
            {
                "MaDV": "DVTEST001",
                "HoTen": "Đảng viên thử",
                "NgayChinhThuc": "2024-01-01",
                "NgayBatDauCungHoc": "2024-01-01",
            },
        )
    )
    ok(patch(chiuy, "/api/members/DVTEST001", {"HoTen": "Đảng viên đã sửa"}))
    assert delete(canbo, "/api/members/DVTEST001").status_code == 403
    assert delete(chiuy, "/api/members/DV002").status_code == 404
    ok(delete(chiuy, "/api/members/DVTEST001"))
    assert (
        post(
            chiuy,
            "/api/actions/1.5",
            {"MaHV": target, "NgayNop": "2024-09-10", "NoiDung": "Đơn"},
        ).status_code
        == 400
    )
    assert (
        post(
            canbo,
            "/api/actions/1.4",
            {"MaHV": "202201202", "SoGiay": "X", "NgayCap": "2024-09-10"},
        ).status_code
        == 403
    )
    bulk = ok(
        post(
            canbo,
            "/api/results/bulk",
            {
                "rows": [
                    {
                        "MaHV": "202301210",
                        "NamHoc": "2024-2025",
                        "HocKy": 1,
                        "DiemTB": 8.0,
                        "XepLoaiHT": "Giỏi",
                        "XepLoaiRL": "Tốt",
                        "HinhThucKyLuat": "Cảnh cáo thử",
                    },
                    {
                        "MaHV": "202201202",
                        "NamHoc": "2024-2025",
                        "HocKy": 1,
                        "DiemTB": 8.0,
                        "XepLoaiHT": "Giỏi",
                        "XepLoaiRL": "Tốt",
                    },
                    {
                        "MaHV": "202301213",
                        "NamHoc": "2024-2025",
                        "HocKy": 1,
                        "DiemTB": 11,
                        "XepLoaiHT": "Giỏi",
                        "XepLoaiRL": "Tốt",
                    },
                ]
            },
        )
    )
    assert bulk["saved"] == 1 and [x["row"] for x in bulk["errors"]] == [2, 3]
    with connect() as connection:
        bulk_cipher = (
            connection.cursor()
            .execute(
                "SELECT HinhThucKyLuat FROM KETQUAHTRL WHERE MaHV=N'202301210' AND NamHoc=N'2024-2025'"
            )
            .fetchval()
        )
        assert isinstance(bulk_cipher, bytes)
        assert "Cảnh cáo thử".encode("utf-16le") not in bulk_cipher
    ok(
        post(
            canbo,
            "/api/actions/1.1",
            {
                "MaHV": target,
                "NamHoc": "2024-2025",
                "HocKy": "1",
                "DiemTB": "8.4",
                "DiemChiHuy": "8.0",
                "XepLoaiHT": "Giỏi",
                "XepLoaiRL": "Tốt",
                "HinhThucKyLuat": "Khiển trách thử",
            },
        )
    )
    with connect() as connection:
        encrypted_discipline = (
            connection.cursor()
            .execute(
                "SELECT HinhThucKyLuat FROM KETQUAHTRL WHERE MaHV=? AND NamHoc=N'2024-2025'",
                target,
            )
            .fetchval()
        )
        assert isinstance(encrypted_discipline, bytes)
        assert "Khiển trách thử".encode("utf-16le") not in encrypted_discipline
    ok(
        post(
            canbo,
            "/api/actions/1.1",
            {
                "MaHV": target,
                "NamHoc": "2024-2025",
                "HocKy": "1",
                "DiemTB": "8.4",
                "XepLoaiHT": "Giỏi",
                "XepLoaiRL": "Tốt",
            },
        )
    )
    with connect() as connection:
        saved = (
            connection.cursor()
            .execute(
                "SELECT DiemChiHuy,HinhThucKyLuat FROM KETQUAHTRL WHERE MaHV=? AND NamHoc=N'2024-2025'",
                target,
            )
            .fetchone()
        )
    assert saved[0] == 8.0 and saved[1] == encrypted_discipline
    row = {
        "MaHV": "202301210",
        "NamHoc": "2024-2025",
        "HocKy": 1,
        "DiemTB": 8.1,
        "XepLoaiHT": "Giỏi",
        "XepLoaiRL": "Tốt",
    }
    assert ok(post(canbo, "/api/results/bulk", {"rows": [row]}))["saved"] == 1
    with connect() as connection:
        assert (
            connection.cursor()
            .execute(
                "SELECT HinhThucKyLuat FROM KETQUAHTRL WHERE MaHV=N'202301210' AND NamHoc=N'2024-2025'"
            )
            .fetchval()
            == bulk_cipher
        )
    assert (
        ok(post(canbo, "/api/results/bulk", {"rows": [{**row, "HinhThucKyLuat": ""}]}))[
            "saved"
        ]
        == 1
    )
    with connect() as connection:
        assert (
            connection.cursor()
            .execute(
                "SELECT HinhThucKyLuat FROM KETQUAHTRL WHERE MaHV=N'202301210' AND NamHoc=N'2024-2025'"
            )
            .fetchval()
            is None
        )
    assert any(
        item.get("HinhThucKyLuat") == "Khiển trách thử"
        for item in ok(tochuc.get(f"/api/cases/{target}"))["results"]
    )
    assert all(
        "HinhThucKyLuat" not in item
        for item in ok(chiuy.get(f"/api/cases/{target}"))["results"]
    )
    result_id = next(
        item["Id"]
        for item in ok(tochuc.get(f"/api/cases/{target}"))["results"]
        if item.get("HinhThucKyLuat") == "Khiển trách thử"
    )
    result_url = f"/api/cases/{target}/documents/KETQUAHTRL/{result_id}/print"
    assert "Khiển trách thử" in tochuc.get(result_url).text
    assert "Khiển trách thử" not in chiuy.get(result_url).text
    assert canbo.get(result_url).status_code == 200
    assert hocvien.get(result_url).status_code == 403
    assert admin.get(result_url).status_code == 403
    with connect() as connection:
        assert (
            connection.cursor()
            .execute(
                "SELECT COUNT(*) FROM NHATKYTHAOTAC WHERE HanhDong=N'VIEW_SENSITIVE' AND MaDoiTuong=?",
                target,
            )
            .fetchval()
            >= 1
        )
    criterion = ok(
        post(
            tochuc,
            "/api/criteria",
            {
                "TenDot": "Đợt thử",
                "NamHoc": "2024-2025",
                "DiemToiThieu": 8,
                "DiemChiHuyToiThieu": 7.5,
                "XepLoaiRLToiThieu": "Khá",
            },
        )
    )["id"]
    ok(patch(chiuy, f"/api/criteria/{criterion}/approve"))
    candidates = ok(canbo.get("/api/candidates?year=2024-2025"))
    assert (
        next(x for x in candidates["items"] if x["MaHV"] == target)["eligible"] is True
    )
    assert (
        next(x for x in candidates["items"] if x["MaHV"] == "202301210")["eligible"]
        is False
    )
    source = ok(
        post(
            canbo,
            "/api/actions/1.2",
            {
                "TenDot": "Đợt thử",
                "DonVi": "Đại đội 159, Tiểu đoàn 1",
                "NamHoc": "2024-2025",
                "NgayLap": "2024-09-01",
                "MaHVList": target,
            },
        )
    )["list_id"]
    source_print = canbo.get(f"/api/source-lists/{source}/print")
    assert source_print.status_code == 200
    assert target in source_print.text and "Đợt thử" in source_print.text
    assert source_print.headers["cache-control"] == "no-store"
    assert chiuy.get(f"/api/source-lists/{source}/print").status_code == 200
    assert tochuc.get(f"/api/source-lists/{source}/print").status_code == 200
    assert hocvien.get(f"/api/source-lists/{source}/print").status_code == 403
    assert admin.get(f"/api/source-lists/{source}/print").status_code == 403
    assert canbo.get("/api/source-lists/999999/print").status_code == 404
    version = next(x for x in ok(canbo.get("/api/source-lists")) if x["Id"] == source)[
        "PhienBan"
    ]
    ok(
        patch(
            canbo,
            f"/api/source-lists/{source}",
            {"MaHVList": target, "PhienBan": version},
        )
    )
    assert (
        patch(
            canbo,
            f"/api/source-lists/{source}",
            {"MaHVList": target, "PhienBan": version},
        ).status_code
        == 409
    )
    ok(post(chiuy, "/api/actions/1.3", {"DsNguonId": source, "KetQua": "Thông qua"}))
    used_result = next(
        x
        for x in ok(canbo.get(f"/api/cases/{target}"))["results"]
        if x["NamHoc"] == "2024-2025"
    )
    assert delete(canbo, f"/api/results/{used_result['Id']}").status_code == 409
    missing_alert = next(
        item
        for item in ok(tochuc.get("/api/alerts"))
        if item["MaHV"] == target and item["Loai"] == "THIEU_HS"
    )
    collection_data = {
        "MaHV": target,
        "BangDuLieu": "CT_PHIEUXACMINH",
        "TruongDuLieu": "KetQua",
        "NoiDungDeNghi": "Xác minh thân nhân",
        "LyDo": "Thiếu dữ liệu lý lịch",
        "SoVanBan": "VB-01",
        "HanTraLoi": (date.today() + timedelta(days=30)).isoformat(),
        "CanhBaoId": missing_alert["Id"],
    }
    assert post(canbo, "/api/collection-requests", collection_data).status_code == 403
    collection_id = ok(post(tochuc, "/api/collection-requests", collection_data))["id"]
    other_request = {
        **collection_data,
        "MaHV": "202201202",
        "NoiDungDeNghi": "<script>alert(1)</script>",
    }
    other_request.pop("CanhBaoId")
    other_id = ok(post(tochuc, "/api/collection-requests", other_request))["id"]
    assert chiuy.get(f"/api/collection-requests/{other_id}/print").status_code == 404
    assert chiuy.get(f"/api/collection-requests/{other_id}/results").status_code == 404
    other_paper = tochuc.get(f"/api/collection-requests/{other_id}/print")
    assert (
        "&lt;script&gt;" in other_paper.text
        and "<script>alert(1)</script>" not in other_paper.text
    )
    assert all(
        item["Id"] != other_id for item in ok(chiuy.get("/api/collection-requests"))
    )
    assert any(
        item["Id"] == collection_id and item["NguonYeuCau"] == "Cảnh báo"
        for item in ok(tochuc.get("/api/collection-requests"))
    )
    assert all(
        item["Id"] != collection_id for item in ok(tochuc.get("/api/corrections"))
    )
    paper = tochuc.get(f"/api/collection-requests/{collection_id}/print")
    assert paper.status_code == 200 and "VB-01" in paper.text
    assert ok(tochuc.get(f"/api/collection-requests/{collection_id}/results")) == []
    assert (
        patch(
            tochuc,
            f"/api/collection-requests/{collection_id}/result",
            {"KhoaKetQua": 999999, "LyDoXuLy": "Không có bản ghi"},
        ).status_code
        == 404
    )
    with connect() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "INSERT PHIEUXACMINH(MaHV,SoPhieu,NgayLap,KetQua,NguoiTao) OUTPUT inserted.Id VALUES(N'202201202',N'XM-khac','2025-02-10',N'Đạt',N'tochuc1')"
        )
        other_sheet = cursor.fetchone()[0]
        cursor.execute("OPEN SYMMETRIC KEY HoSoAES DECRYPTION BY CERTIFICATE HoSoCert")
        cursor.execute(
            "INSERT CT_PHIEUXACMINH(PhieuId,NoiDung,KetQua) OUTPUT inserted.Id "
            "VALUES(?,ENCRYPTBYKEY(KEY_GUID('HoSoAES'),N'Ngoài đơn vị',1,CONVERT(VARBINARY(128),N'202201202')),N'Đạt')",
            other_sheet,
        )
        other_detail = cursor.fetchone()[0]
        cursor.execute("CLOSE SYMMETRIC KEY HoSoAES")
    assert (
        patch(
            tochuc,
            f"/api/collection-requests/{collection_id}/result",
            {"KhoaKetQua": other_detail, "LyDoXuLy": "Sai học viên"},
        ).status_code
        == 404
    )
    assert (
        patch(
            chiuy,
            f"/api/corrections/{collection_id}",
            {"TrangThai": "Chấp thuận", "LyDoXuLy": "Sai loại yêu cầu"},
        ).status_code
        == 409
    )
    assert (
        next(x for x in ok(canbo.get("/api/cases")) if x["MaHV"] == target)["TienTrinh"]
        == "Trong nguồn"
    )
    assert (
        post(
            chiuy, "/api/actions/1.3", {"DsNguonId": source, "KetQua": "Thông qua"}
        ).status_code
        == 400
    )
    new_version = next(
        x for x in ok(canbo.get("/api/source-lists")) if x["Id"] == source
    )["PhienBan"]
    assert (
        delete(
            canbo, f"/api/source-lists/{source}", {"PhienBan": new_version}
        ).status_code
        == 409
    )
    draft = ok(
        post(
            canbo,
            "/api/actions/1.2",
            {
                "TenDot": "Đợt nháp",
                "DonVi": "Đại đội 159, Tiểu đoàn 1",
                "NamHoc": "2024-2025",
                "NgayLap": "2024-09-02",
                "MaHVList": target,
            },
        )
    )["list_id"]
    draft_version = next(
        x for x in ok(canbo.get("/api/source-lists")) if x["Id"] == draft
    )["PhienBan"]
    assert (
        delete(
            chiuy, f"/api/source-lists/{draft}", {"PhienBan": draft_version}
        ).status_code
        == 403
    )
    assert (
        delete(
            canbo, f"/api/source-lists/{draft}", {"PhienBan": new_version}
        ).status_code
        == 409
    )
    first_edit = {
        "id": str(uuid.uuid4()),
        "code": "source-update",
        "data": {"DsNguonId": draft, "MaHVList": target, "PhienBan": draft_version},
    }
    ok(post(canbo, "/api/offline-sync", first_edit))
    assert ok(post(canbo, "/api/offline-sync", first_edit))["duplicate"] is True
    assert (
        post(canbo, "/api/offline-sync", {**first_edit, "code": "1.4"}).status_code
        == 409
    )
    second_edit = {**first_edit, "id": str(uuid.uuid4())}
    assert post(canbo, "/api/offline-sync", second_edit).status_code == 409
    assert any(
        row["ClientId"] == second_edit["id"] and row["TrangThai"] == "Xung đột"
        for row in ok(canbo.get("/api/offline-sync"))
    )
    assert chiuy.get("/api/offline-conflicts").status_code == 403
    assert any(
        row["ClientId"] == second_edit["id"]
        for row in ok(canbo.get("/api/offline-conflicts"))
    )
    ok(
        post(
            canbo,
            f"/api/offline-conflicts/{second_edit['id']}/review",
            {"LyDoXuLy": "Đã báo người nhập cập nhật lại"},
        )
    )
    assert (
        post(
            canbo,
            f"/api/offline-conflicts/{second_edit['id']}/review",
            {"LyDoXuLy": "Lặp"},
        ).status_code
        == 409
    )
    assert all(
        row["ClientId"] != second_edit["id"]
        for row in ok(canbo.get("/api/offline-conflicts"))
    )
    with connect() as connection:
        rows = (
            connection.cursor()
            .execute(
                "SELECT ClientId,PhienBanGoc,TrangThai,MaNDXuLy FROM HANGDOIDONGBO WHERE ClientId IN (?,?)",
                first_edit["id"],
                second_edit["id"],
            )
            .fetchall()
        )
        assert len(rows) == 2
        assert all(
            bytes(row.PhienBanGoc) == bytes.fromhex(draft_version) for row in rows
        )
        assert next(row for row in rows if row.ClientId == second_edit["id"]).MaNDXuLy
    draft_version = next(
        x for x in ok(canbo.get("/api/source-lists")) if x["Id"] == draft
    )["PhienBan"]
    ok(delete(canbo, f"/api/source-lists/{draft}", {"PhienBan": draft_version}))
    assert all(x["Id"] != draft for x in ok(canbo.get("/api/source-lists")))
    approved_edit = {
        "id": str(uuid.uuid4()),
        "code": "source-update",
        "data": {"DsNguonId": source, "MaHVList": target, "PhienBan": new_version},
    }
    assert post(canbo, "/api/offline-sync", approved_edit).status_code == 409
    assert (
        patch(
            canbo,
            f"/api/source-lists/{source}",
            {"MaHVList": target, "PhienBan": new_version},
        ).status_code
        == 400
    )
    assert (
        post(canbo, "/api/students", {"MaHV": target, "HoTen": "Trùng"}).status_code
        == 409
    )
    packet = {
        "id": str(uuid.uuid4()),
        "code": "1.4",
        "data": {"MaHV": target, "SoGiay": "CN-01", "NgayCap": "2024-09-10"},
    }
    ok(post(canbo, "/api/offline-sync", packet))
    assert ok(post(canbo, "/api/offline-sync", packet))["duplicate"] is True
    ok(
        post(
            chiuy,
            "/api/actions/1.5",
            {"MaHV": target, "NgayNop": "2024-10-01", "NoiDung": "Tôi xin vào Đảng"},
        )
    )
    conflict = {
        "id": str(uuid.uuid4()),
        "code": "1.5",
        "data": {"MaHV": target, "NgayNop": "2024-10-02", "NoiDung": "Trùng đơn"},
    }
    assert post(chiuy, "/api/offline-sync", conflict).status_code == 409
    assert any(
        row["ClientId"] == conflict["id"] and row["TrangThai"] == "Xung đột"
        for row in ok(chiuy.get("/api/offline-sync"))
    )
    ok(
        post(
            chiuy,
            "/api/actions/1.6",
            {
                "MaHV": target,
                "NgayNop": "2024-10-05",
                "QueQuan": "Hà Nội",
                "DanToc": "Kinh",
                "TonGiao": "Không",
                "NoiO": "Địa chỉ thử",
                "HoanCanhKinhTe": "Thông tin kinh tế thử",
                "LichSuBanThan": "Thông tin nhạy cảm thử",
                "ThanNhan": [
                    {
                        "QuanHe": "Bố",
                        "HoTen": "Người mẫu",
                        "DanToc": "Kinh",
                        "TonGiao": "Không",
                        "HoanCanhKinhTe": "Kinh tế thân nhân thử",
                    }
                ],
            },
        )
    )
    with connect() as connection:
        row = (
            connection.cursor()
            .execute(
                "SELECT TonGiao,NoiO,LichSuBanThan,HoanCanhKinhTe FROM LYLICH WHERE MaHV=?",
                target,
            )
            .fetchone()
        )
        assert all(
            isinstance(value, bytes) and "Thông tin".encode("utf-16le") not in value
            for value in row
        )
        relative_id = (
            connection.cursor()
            .execute(
                "SELECT r.Id FROM CT_LYLICH r JOIN LYLICH l ON l.Id=r.LyLichId WHERE l.MaHV=?",
                target,
            )
            .fetchval()
        )
        encrypted_relative = (
            connection.cursor()
            .execute("SELECT HoanCanhKinhTe FROM CT_LYLICH WHERE Id=?", relative_id)
            .fetchval()
        )
        assert isinstance(encrypted_relative, bytes)
        assert "Kinh tế".encode("utf-16le") not in encrypted_relative
    detail = ok(tochuc.get(f"/api/cases/{target}"))
    assert detail["biodata"]["NoiO"] == "Địa chỉ thử"
    assert detail["biodata"]["HoanCanhKinhTe"] == "Thông tin kinh tế thử"
    assert detail["relatives"][0]["HoanCanhKinhTe"] == "Kinh tế thân nhân thử"
    detail = ok(chiuy.get(f"/api/cases/{target}"))
    assert detail["biodata"]["NoiO"] == "••••••"
    assert detail["relatives"] == []
    ok(
        post(
            chiuy,
            "/api/actions/1.7",
            {
                "MaHV": target,
                "SoNQ": "Đ-01",
                "NgayNQ": "2024-11-01",
                "TepDinhKem": upload(chiuy),
            },
        )
    )
    assert (
        post(
            chiuy,
            "/api/actions/1.8",
            {
                "MaHV": target,
                "MaDV": "DV002",
                "NgayGT": "2025-02-01",
                "TepDinhKem": upload(chiuy),
            },
        ).status_code
        == 400
    )
    ok(
        post(
            chiuy,
            "/api/actions/1.8",
            {
                "MaHV": target,
                "MaDV": "DV001",
                "NgayGT": "2025-02-01",
                "TepDinhKem": upload(chiuy),
            },
        )
    )
    bad_detail = {
        "MaHV": target,
        "SoPhieu": "XM-sai",
        "NgayLap": "2025-02-10",
        "KetQua": "Đã xác minh",
        "ChiTietXacMinh": [
            {"ThanNhanId": 999999, "NoiDung": "Xác minh", "KetQua": "Không hợp lệ"}
        ],
    }
    assert post(tochuc, "/api/actions/2.1", bad_detail).status_code == 400
    with connect() as connection:
        assert (
            connection.cursor()
            .execute("SELECT COUNT(*) FROM PHIEUXACMINH WHERE MaHV=?", target)
            .fetchval()
            == 0
        )
    ok(
        post(
            tochuc,
            "/api/actions/2.1",
            {
                "MaHV": target,
                "SoPhieu": "XM-01",
                "NgayLap": "2025-02-10",
                "KetQua": "Đã xác minh",
                "ChiTietXacMinh": [
                    {
                        "ThanNhanId": relative_id,
                        "NoiDung": "Xác minh nơi cư trú",
                        "KetQua": "Phù hợp",
                    }
                ],
            },
        )
    )
    assert (
        ok(tochuc.get(f"/api/cases/{target}"))["verification_details"][0]["KetQua"]
        == "Phù hợp"
    )
    assert (
        ok(tochuc.get(f"/api/cases/{target}"))["verification_details"][0]["NoiDung"]
        == "Xác minh nơi cư trú"
    )
    assert ok(chiuy.get(f"/api/cases/{target}"))["verification_details"] == []
    with connect() as connection:
        cursor = connection.cursor()
        detail_id = cursor.execute(
            "SELECT TOP 1 x.Id FROM CT_PHIEUXACMINH x JOIN PHIEUXACMINH p ON p.Id=x.PhieuId WHERE p.MaHV=?",
            target,
        ).fetchval()
        ciphertext = cursor.execute(
            "SELECT NoiDung FROM CT_PHIEUXACMINH WHERE Id=?", detail_id
        ).fetchval()
        assert isinstance(ciphertext, bytes)
        assert "Xác minh nơi cư trú".encode("utf-16le") not in ciphertext
        cursor.execute("OPEN SYMMETRIC KEY HoSoAES DECRYPTION BY CERTIFICATE HoSoCert")
        assert (
            cursor.execute(
                "SELECT DECRYPTBYKEY(NoiDung,1,CONVERT(VARBINARY(128),N'202201202')) FROM CT_PHIEUXACMINH WHERE Id=?",
                detail_id,
            ).fetchval()
            is None
        )
        cursor.execute("CLOSE SYMMETRIC KEY HoSoAES")
    assert any(
        item["Id"] == detail_id
        for item in ok(tochuc.get(f"/api/collection-requests/{collection_id}/results"))
    )
    ok(
        patch(
            tochuc,
            f"/api/collection-requests/{collection_id}/result",
            {"KhoaKetQua": detail_id, "LyDoXuLy": "Đã đối chiếu văn bản"},
        )
    )
    assert (
        next(
            item
            for item in ok(tochuc.get("/api/collection-requests"))
            if item["Id"] == collection_id
        )["TrangThai"]
        == "Đã nhận"
    )
    assert (
        patch(
            tochuc,
            f"/api/collection-requests/{collection_id}/result",
            {"KhoaKetQua": detail_id, "LyDoXuLy": "Lặp"},
        ).status_code
        == 409
    )
    assert (
        post(
            tochuc,
            "/api/actions/2.2",
            {"MaHV": target, "KetLuan": "Sai ngày", "NgayThamTra": "2025-02-09"},
        ).status_code
        == 400
    )
    ok(
        post(
            tochuc,
            "/api/actions/2.2",
            {"MaHV": target, "KetLuan": "Đủ điều kiện", "NgayThamTra": "2025-02-18"},
        )
    )
    ok(
        post(
            admin,
            "/api/users",
            {
                "TenDangNhap": "hocvien7",
                "MatKhau": "TestPass12345!",
                "MaNhom": "hocvien",
                "MaHV": target,
            },
        )
    )
    with TestClient(app) as own_client:
        ok(
            own_client.post(
                "/api/login",
                json={"username": "hocvien7", "password": "TestPass12345!"},
            )
        )
        own_case = ok(own_client.get(f"/api/cases/{target}"))
        assert own_case["steps"]["LYLICH"][0]["KetLuanThamTra"] is None
        assert own_case["steps"]["PHIEUXACMINH"] == []
        assert own_case["biodata"]["NoiO"] == "••••••"
    ok(
        post(
            chiuy,
            "/api/actions/2.3",
            {
                "MaHV": target,
                "NgayLap": "2025-02-20",
                "YKienDoan": "Tán thành",
                "YKienCuTru": "Tán thành",
            },
        )
    )
    vote = {
        "MaHV": target,
        "SoNQ": "CB-01",
        "NgayHop": "2025-03-01",
        "TongSo": 6,
        "CoMat": 6,
        "TanThanh": 3,
        "TepDinhKem": upload(chiuy),
    }
    assert post(chiuy, "/api/actions/2.4", vote).status_code == 400
    vote["TanThanh"] = 4
    ok(post(chiuy, "/api/actions/2.4", vote))
    limited = ok(canbo.get(f"/api/cases/{target}"))
    assert limited["steps"]["GIAYCNBD"]
    assert all(
        not records
        for table, records in limited["steps"].items()
        if table != "GIAYCNBD"
    )
    assert limited["biodata"] is None and limited["decisions"] == []
    assert canbo.get(f"/api/files/{vote['TepDinhKem']}").status_code == 404
    assert chiuy.get(f"/api/files/{vote['TepDinhKem']}").status_code == 200
    orphan = upload(chiuy)
    assert chiuy.get(f"/api/files/{orphan}").status_code == 404
    with connect() as connection:
        with pytest.raises(Exception):
            connection.cursor().execute(
                "UPDATE NQKETNAP SET SoNQ=N'Đổi trái phép' WHERE MaHV=?", target
            )
            connection.commit()
    ok(
        post(
            tochuc,
            "/api/actions/2.5",
            {
                "MaHV": target,
                "NgayThamDinh": "2025-03-03",
                "KetQua": "Bổ sung",
                "GhiChu": "Cần bổ sung minh chứng",
            },
        )
    )
    assert (
        post(
            tochuc,
            "/api/actions/2.6",
            {
                "MaHV": target,
                "SoNQ": "DU-sớm",
                "NgayHop": "2025-03-04",
                "TongSo": 6,
                "CoMat": 6,
                "TanThanh": 5,
                "TepDinhKem": upload(tochuc),
            },
        ).status_code
        == 400
    )
    ok(
        post(
            tochuc,
            "/api/actions/2.5",
            {"MaHV": target, "NgayThamDinh": "2025-03-05", "KetQua": "Đạt"},
        )
    )
    assert [
        x["KetQua"] for x in ok(tochuc.get(f"/api/cases/{target}"))["appraisal_history"]
    ] == ["Bổ sung", "Đạt"]
    assert (
        post(
            tochuc,
            "/api/actions/2.5",
            {"MaHV": target, "NgayThamDinh": "2025-03-06", "KetQua": "Đạt"},
        ).status_code
        == 400
    )
    assert (
        post(
            tochuc,
            "/api/actions/2.6",
            {
                "MaHV": target,
                "SoNQ": "DU-sớm",
                "NgayHop": "2025-03-04",
                "TongSo": 6,
                "CoMat": 6,
                "TanThanh": 5,
                "TepDinhKem": upload(tochuc),
            },
        ).status_code
        == 400
    )
    ok(
        post(
            tochuc,
            "/api/actions/2.6",
            {
                "MaHV": target,
                "SoNQ": "DU-01",
                "NgayHop": "2025-03-10",
                "TongSo": 6,
                "CoMat": 6,
                "TanThanh": 5,
                "TepDinhKem": upload(tochuc),
            },
        )
    )
    assert (
        next(x for x in ok(canbo.get("/api/cases")) if x["MaHV"] == target)["TienTrinh"]
        == "Đảng ủy đề nghị kết nạp"
    )
    assert (
        post(
            tochuc,
            "/api/actions/2.7",
            {
                "MaHV": target,
                "SoQD": "QD-sớm",
                "NgayQD": "2025-03-09",
                "TepDinhKem": upload(tochuc),
            },
        ).status_code
        == 400
    )
    overdue = ok(tochuc.get("/api/alerts"))
    assert any(item["MaHV"] == target and item["MucDo"] == 3 for item in overdue)
    warning = next(item for item in overdue if item["MaHV"] == target)
    assert warning["TrangThai"] == "Mới"
    ok(patch(tochuc, f"/api/alerts/{warning['Id']}/seen"))
    assert (
        next(
            item
            for item in ok(tochuc.get("/api/alerts"))
            if item["Id"] == warning["Id"]
        )["TrangThai"]
        == "Đã xem"
    )
    with connect() as connection:
        assert (
            connection.cursor()
            .execute("SELECT MaNDXuLy FROM CANHBAO WHERE Id=?", warning["Id"])
            .fetchval()
        )
    decision = ok(
        post(
            tochuc,
            "/api/actions/2.7",
            {
                "MaHV": target,
                "SoQD": "QD-01",
                "NgayQD": "2025-03-15",
                "TepDinhKem": upload(tochuc),
            },
        )
    )
    assert decision["late"] is False
    ok(
        post(
            chiuy,
            "/api/members",
            {
                "MaDV": "DV-HELP",
                "HoTen": "Nguyễn Đức Hùng",
                "NgayChinhThuc": "2024-01-01",
                "NgayBatDauCungHoc": "2025-03-01",
            },
        )
    )
    ok(
        post(
            chiuy,
            "/api/actions/2.8",
            {"MaHV": target, "NgayLe": "2025-03-20", "MaDVGiupDo": "DV-HELP"},
        )
    )
    assert ok(chiuy.get(f"/api/cases/{target}"))["status"] == "Đảng viên dự bị"
    assert (
        post(
            chiuy,
            "/api/actions/3.1",
            {"MaHV": target, "NgayNop": "2026-03-19", "NoiDung": "Kiểm điểm"},
        ).status_code
        == 400
    )
    ok(
        post(
            chiuy,
            "/api/actions/3.1",
            {"MaHV": target, "NgayNop": "2026-03-20", "NoiDung": "Kiểm điểm"},
        )
    )
    ok(
        post(
            chiuy,
            "/api/actions/3.2",
            {
                "MaHV": target,
                "MaDV": "DV-HELP",
                "NgayLap": "2026-03-21",
                "UuDiem": "Tốt",
                "KhuyetDiem": "Không",
                "DeNghi": "Công nhận",
            },
        )
    )
    ok(
        post(
            chiuy,
            "/api/actions/3.3",
            {
                "MaHV": target,
                "NgayLap": "2026-03-22",
                "YKienDoan": "Tán thành",
                "YKienCuTru": "Tán thành",
            },
        )
    )
    ok(
        post(
            chiuy,
            "/api/actions/3.4",
            {
                "MaHV": target,
                "SoNQ": "CB-CT-01",
                "NgayHop": "2026-03-25",
                "TongSo": 6,
                "CoMat": 6,
                "TanThanh": 4,
                "TepDinhKem": upload(chiuy),
            },
        )
    )
    assert (
        post(
            tochuc,
            "/api/actions/3.5",
            {
                "MaHV": target,
                "SoNQ": "DU-CT-sớm",
                "NgayHop": "2026-03-24",
                "TongSo": 6,
                "CoMat": 6,
                "TanThanh": 5,
                "TepDinhKem": upload(tochuc),
            },
        ).status_code
        == 400
    )
    ok(
        post(
            tochuc,
            "/api/actions/3.5",
            {
                "MaHV": target,
                "SoNQ": "DU-CT-01",
                "NgayHop": "2026-03-28",
                "TongSo": 6,
                "CoMat": 6,
                "TanThanh": 5,
                "TepDinhKem": upload(tochuc),
            },
        )
    )
    assert (
        post(
            tochuc,
            "/api/actions/3.6",
            {
                "MaHV": target,
                "SoQD": "QD-CT-sớm",
                "NgayQD": "2026-03-27",
                "TepDinhKem": upload(tochuc),
            },
        ).status_code
        == 400
    )
    ok(
        post(
            tochuc,
            "/api/actions/3.6",
            {
                "MaHV": target,
                "SoQD": "QD-CT-01",
                "NgayQD": "2026-04-01",
                "TepDinhKem": upload(tochuc),
            },
        )
    )
    assert ok(tochuc.get(f"/api/cases/{target}"))["status"] == "Đảng viên chính thức"
    complete = ok(tochuc.get(f"/api/cases/{target}"))
    for table, records in complete["steps"].items():
        for record in records:
            assert (
                tochuc.get(
                    f"/api/cases/{target}/documents/{table}/{record['Id']}/print"
                ).status_code
                == 200
            )
    for decision in complete["decisions"]:
        assert (
            tochuc.get(
                f"/api/cases/{target}/documents/QUYETDINH/{decision['Id']}/print"
            ).status_code
            == 200
        )
    report = ok(
        post(
            tochuc,
            "/api/actions/3.7",
            {
                "TuNgay": "2024-01-01",
                "DenNgay": "2026-12-31",
                "DonVi": "Đại đội 159, Tiểu đoàn 1",
            },
        )
    )
    assert report["stats"]["ket_nap"] == 1
    assert report["stats"]["chinh_thuc"] == 1
    print_url = f"/api/reports/{report['report_id']}/print"
    printed = tochuc.get(print_url)
    assert printed.status_code == 200
    assert "BÁO CÁO KẾT QUẢ PHÁT TRIỂN ĐẢNG" in printed.text
    assert "Đại đội 159, Tiểu đoàn 1" in printed.text
    assert printed.headers["cache-control"] == "no-store"
    assert "Chỉ tiêu" in tochuc.get(f"/api/reports/{report['report_id']}/csv").text
    assert canbo.get(print_url).status_code == 403
    assert hocvien.get(print_url).status_code == 403
    assert tochuc.get("/api/reports/999999/print").status_code == 404
    correction = ok(
        post(
            hocvien,
            "/api/corrections",
            {
                "BangDuLieu": "HOCVIEN",
                "KhoaBanGhi": "202301201",
                "TruongDuLieu": "Lop",
                "NoiDungDeNghi": "CNTT9",
                "LyDo": "Lớp cũ không đúng",
            },
        )
    )["id"]
    assert (
        patch(
            chiuy, f"/api/corrections/{correction}", {"TrangThai": "Chấp thuận"}
        ).status_code
        == 400
    )
    ok(
        patch(
            chiuy,
            f"/api/corrections/{correction}",
            {"TrangThai": "Chấp thuận", "LyDoXuLy": "Đã đối chiếu danh sách lớp"},
        )
    )
    with connect() as connection:
        connection.cursor().execute(
            "INSERT TONGHOPYKIEN(MaHV,NgayLap,YKienDoan,YKienCuTru,KetLuan,NguoiTao) VALUES(N'202301201','2026-01-01',N'Ý kiến nội bộ',N'Ý kiến nội bộ',N'Cần xác minh','chiuy1')"
        )
    assert ok(chiuy.get("/api/cases/202301201"))["steps"]["TONGHOPYKIEN"]
    own = ok(hocvien.get("/api/cases/202301201"))
    assert own["steps"]["TONGHOPYKIEN"] == []
    assert own["student"]["Lop"] == "CNTT9"
    assert any(
        item["Id"] == correction and item["NoiDungDeNghi"] == "CNTT9"
        for item in own["amendments"]
    )
    with connect() as connection:
        assert (
            len(
                connection.cursor()
                .execute("SELECT MaKiemTra FROM HOCVIEN WHERE MaHV=N'202301201'")
                .fetchval()
            )
            == 64
        )
    source_correction = ok(
        post(
            canbo,
            "/api/corrections",
            {
                "MaHV": target,
                "BangDuLieu": "DSNGUON",
                "KhoaBanGhi": str(source),
                "TruongDuLieu": "TenDot",
                "NoiDungDeNghi": "Đợt đã đính chính",
                "LyDo": "Sửa tên đợt",
            },
        )
    )["id"]
    ok(
        patch(
            chiuy,
            f"/api/corrections/{source_correction}",
            {"TrangThai": "Chấp thuận", "LyDoXuLy": "Đã kiểm tra biên bản"},
        )
    )
    assert (
        next(
            item for item in ok(canbo.get("/api/source-lists")) if item["Id"] == source
        )["TenDot"]
        == "Đợt đã đính chính"
    )
    resolution_request = {
        "MaHV": target,
        "BangDuLieu": "NQKETNAP",
        "KhoaBanGhi": target,
        "TruongDuLieu": "SoNQ",
        "NoiDungDeNghi": "CB-01-DC",
        "LyDo": "Sửa số văn bản",
    }
    assert post(canbo, "/api/corrections", resolution_request).status_code == 403
    resolution_correction = ok(
        post(
            tochuc,
            "/api/corrections",
            resolution_request,
        )
    )["id"]
    assert all(
        item["Id"] != resolution_correction
        for item in ok(canbo.get("/api/corrections"))
    )
    ok(
        patch(
            chiuy,
            f"/api/corrections/{resolution_correction}",
            {"TrangThai": "Chấp thuận", "LyDoXuLy": "Biên bản xác nhận số đúng"},
        )
    )
    with connect() as connection:
        record = (
            connection.cursor()
            .execute(
                "SELECT SoNQ,TrangThaiDuyet,MaKiemTra FROM NQKETNAP WHERE MaHV=?",
                target,
            )
            .fetchone()
        )
        assert record[0] == "CB-01-DC" and record[1] == 3 and len(record[2]) == 64
        with pytest.raises(Exception):
            connection.cursor().execute(
                "UPDATE NQKETNAP SET SoNQ=N'Trái phép' WHERE MaHV=?", target
            )
            connection.commit()
    self_request = ok(
        post(
            chiuy,
            "/api/corrections",
            {
                "MaHV": target,
                "BangDuLieu": "HOCVIEN",
                "KhoaBanGhi": target,
                "TruongDuLieu": "Lop",
                "NoiDungDeNghi": "Khác",
                "LyDo": "Kiểm tra phân quyền",
            },
        )
    )["id"]
    assert (
        patch(
            chiuy,
            f"/api/corrections/{self_request}",
            {"TrangThai": "Chấp thuận", "LyDoXuLy": "Tự duyệt"},
        ).status_code
        == 403
    )
    assert ok(admin.get("/api/audit/verify"))["valid"] is True
    plan = ok(
        post(
            tochuc,
            "/api/plans",
            {
                "TenKeHoach": "Kế hoạch thử",
                "NamHoc": "2024-2025",
                "DonVi": "Đại đội 159, Tiểu đoàn 1",
                "ChiTieuNguon": 2,
                "ChiTieuKetNap": 1,
            },
        )
    )["id"]
    ok(
        post(
            tochuc,
            f"/api/plans/{plan}/milestones",
            {"MaHV": target, "CongDoan": "Quyết định", "MocKeHoach": "2025-03-05"},
        )
    )
    ok(
        post(
            tochuc,
            f"/api/plans/{plan}/milestones",
            {"MaHV": "202301201", "CongDoan": "Thẩm tra", "MocKeHoach": "2024-01-01"},
        )
    )
    ok(patch(chiuy, f"/api/plans/{plan}/approve"))
    assert any(
        item["MaHV"] == "202301201" and item["Loai"] == "LECH_KH"
        for item in ok(tochuc.get("/api/alerts"))
    )
    indicator = next(
        item
        for item in ok(canbo.get("/api/source-indicators"))
        if item["NamHoc"] == "2024-2025"
    )
    assert indicator["DonVi"] == "Đại đội 159, Tiểu đoàn 1"
    assert indicator["SoDuDieuKien"] == 1
    assert indicator["SoTrongNguon"] == 1
    assert indicator["ChiTieuNguon"] == 2
    assert indicator["ChiSoNguon"] == 0.5
    assert hocvien.get("/api/source-indicators").status_code == 403
    deviation = next(
        item
        for item in ok(tochuc.get("/api/deviations"))
        if item["MaHV"] == target and item["CongDoan"] == "Quyết định"
    )
    assert deviation["DoLech"] == 10 and deviation["MucDo"] == 1
    ok(patch(admin, "/api/permissions/canbo/1.1", {"granted": False}))
    assert (
        post(
            canbo,
            "/api/actions/1.1",
            {
                "MaHV": target,
                "NamHoc": "2024-2025",
                "HocKy": "2",
                "DiemTB": "8",
                "XepLoaiHT": "Giỏi",
                "XepLoaiRL": "Tốt",
            },
        ).status_code
        == 403
    )
    ok(patch(admin, "/api/permissions/canbo/1.1", {"granted": True}))
    assert hocvien.get(f"/api/cases/{target}").status_code == 403
    assert admin.get(f"/api/cases/{target}").status_code == 403
    assert delete(chiuy, "/api/members/DV001").status_code == 409


def test_bulk_student_import(clients):
    canbo = clients["canbo"]
    rows = [
        {
            "MaHV": "202399903",
            "HoTen": "Học viên nhập CSV",
            "Lop": "L1",
            "KhoaHoc": "2026",
            "NgaySinh": "2005-01-01",
        },
        {"MaHV": "202399903", "HoTen": "Trùng mã"},
        {"MaHV": "202399904", "HoTen": "Ngoài đơn vị", "DonVi": "Đơn vị khác"},
        {"MaHV": "202399905", "HoTen": "Sai ngày", "NgaySinh": "không hợp lệ"},
    ]
    assert (
        post(clients["hocvien"], "/api/students/bulk", {"rows": rows}).status_code
        == 403
    )
    result = ok(post(canbo, "/api/students/bulk", {"rows": rows}))
    assert result["saved"] == 1
    assert [error["row"] for error in result["errors"]] == [2, 3, 4]
    with connect() as connection:
        record = (
            connection.cursor()
            .execute(
                "SELECT h.HoTen,h.DonVi,h.Lop,h.KhoaHoc FROM HOCVIEN h WHERE MaHV=N'202399903'"
            )
            .fetchone()
        )
        unit = (
            connection.cursor()
            .execute("SELECT PhamViDonVi FROM NGUOIDUNG WHERE TenDangNhap=N'canbo1'")
            .fetchval()
        )
    assert tuple(record) == ("Học viên nhập CSV", unit, "L1", "2026")
    assert (
        ok(post(canbo, "/api/students/bulk", {"rows": rows[:1]}))["errors"][0]["row"]
        == 1
    )
    for path in ("/api/students/bulk", "/api/results/bulk"):
        malformed = ok(post(canbo, path, {"rows": [42]}))
        assert malformed["saved"] == 0
        assert [error["row"] for error in malformed["errors"]] == [1]


def test_bad_login_locks_account(clients):
    admin = clients["quantri"]
    ok(
        post(
            admin,
            "/api/users",
            {
                "TenDangNhap": "locktest",
                "MatKhau": "TestPass12345!",
                "MaNhom": "canbo",
                "HoTen": "Tài khoản thử",
                "PhamViDonVi": "Đại đội 159, Tiểu đoàn 1",
            },
        )
    )
    attacker = TestClient(app)
    for _ in range(4):
        assert (
            attacker.post(
                "/api/login", json={"username": "locktest", "password": "incorrect"}
            ).status_code
            == 401
        )
    assert (
        attacker.post(
            "/api/login", json={"username": "locktest", "password": "incorrect"}
        ).status_code
        == 423
    )
    assert (
        attacker.post(
            "/api/login", json={"username": "locktest", "password": "TestPass12345!"}
        ).status_code
        == 423
    )
    attacker.close()


def test_migrations_only_run_once(clients):
    with connect() as connection:
        count = (
            connection.cursor()
            .execute("SELECT COUNT(*) FROM SCHEMA_MIGRATIONS")
            .fetchval()
        )
    assert count == len(
        list((Path(__file__).resolve().parents[1] / "db" / "migrations").glob("*.sql"))
    )
    init_db()
    with connect() as connection:
        cursor = connection.cursor()
        assert (
            cursor.execute("SELECT COUNT(*) FROM SCHEMA_MIGRATIONS").fetchval() == count
        )
        assert (
            cursor.execute(
                "SELECT COUNT(*) FROM sys.views WHERE name IN (N'V_TIENTRINH_HOSO',N'V_LECH_KEHOACH',N'V_TONGHOP_NGUON')"
            ).fetchval()
            == 3
        )
        assert cursor.execute(
            "SELECT COL_LENGTH('CT_LYLICH','HoanCanhKinhTe')"
        ).fetchval()
        assert cursor.execute("SELECT COL_LENGTH('LYLICH','DanToc')").fetchval()


def test_sensitive_migration_encrypts_existing_verification():
    database = "HTTT_PTD_Migration_" + uuid.uuid4().hex[:12]
    root = Path(__file__).resolve().parents[1]
    with connect("master", autocommit=True) as master:
        master.cursor().execute(f"CREATE DATABASE [{database}]")
    try:
        with connect(database) as connection:
            cursor = connection.cursor()
            run_script(cursor, root / "db" / "schema.sql")
            cursor.execute(
                "CREATE MASTER KEY ENCRYPTION BY PASSWORD='TestOnly!123456789'"
            )
            cursor.execute("CREATE CERTIFICATE HoSoCert WITH SUBJECT=N'Test only'")
            cursor.execute(
                "CREATE SYMMETRIC KEY HoSoAES WITH ALGORITHM=AES_256 ENCRYPTION BY CERTIFICATE HoSoCert"
            )
            cursor.execute(
                "INSERT HOCVIEN(MaHV,HoTen,DonVi) VALUES(N'HVMIG',N'Học viên thử',N'D1')"
            )
            cursor.execute(
                "INSERT PHIEUXACMINH(MaHV,SoPhieu,NgayLap,NguoiTao) OUTPUT inserted.Id "
                "VALUES(N'HVMIG',N'XM-OLD','2024-01-01',N'test')"
            )
            sheet = cursor.fetchone()[0]
            cursor.execute(
                "INSERT CT_PHIEUXACMINH(PhieuId,NoiDung,KetQua) VALUES(?,N'Nội dung cũ',N'Phù hợp')",
                sheet,
            )
        with connect(database) as connection:
            cursor = connection.cursor()
            run_script(
                cursor, root / "db" / "migrations" / "010_sensitive_verification.sql"
            )
            ciphertext = cursor.execute(
                "SELECT NoiDung FROM CT_PHIEUXACMINH WHERE PhieuId=?", sheet
            ).fetchval()
            assert isinstance(ciphertext, bytes)
            assert "Nội dung cũ".encode("utf-16le") not in ciphertext
            cursor.execute(
                "OPEN SYMMETRIC KEY HoSoAES DECRYPTION BY CERTIFICATE HoSoCert"
            )
            assert (
                cursor.execute(
                    "SELECT CONVERT(NVARCHAR(MAX),DECRYPTBYKEY(NoiDung,1,CONVERT(VARBINARY(128),N'HVMIG'))) "
                    "FROM CT_PHIEUXACMINH WHERE PhieuId=?",
                    sheet,
                ).fetchval()
                == "Nội dung cũ"
            )
            cursor.execute("CLOSE SYMMETRIC KEY HoSoAES")
    finally:
        with connect("master", autocommit=True) as master:
            cursor = master.cursor()
            cursor.execute(
                f"ALTER DATABASE [{database}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE"
            )
            cursor.execute(f"DROP DATABASE [{database}]")


def test_non_admission_retention(clients):
    from app.services.retention import purge_sensitive

    canbo, tochuc = clients["canbo"], clients["tochuc"]
    code = "202399908"
    ok(post(canbo, "/api/students", {"MaHV": code, "HoTen": "Học viên lưu trữ"}))
    with connect() as connection:
        cursor = connection.cursor()
        cursor.execute("OPEN SYMMETRIC KEY HoSoAES DECRYPTION BY CERTIFICATE HoSoCert")
        encrypted = "ENCRYPTBYKEY(KEY_GUID('HoSoAES'),CONVERT(NVARCHAR(MAX),?),1,CONVERT(VARBINARY(128),?))"
        cursor.execute(
            f"INSERT LYLICH(MaHV,NgayNop,QueQuan,DanToc,TonGiao,NoiO,LichSuBanThan,HoanCanhKinhTe,NguoiTao,KetLuanThamTra) "
            f"VALUES(?,'2023-01-01',N'Hà Nội',N'Kinh',{encrypted},{encrypted},{encrypted},{encrypted},N'test',N'Kết luận')",
            code,
            "Tôn giáo",
            code,
            "Nơi ở",
            code,
            "Lịch sử",
            code,
            "Hoàn cảnh kinh tế",
            code,
        )
        cursor.execute(
            f"INSERT CT_LYLICH(LyLichId,QuanHe,HoTen,DanToc,TonGiaoTN,HoanCanhKinhTe) "
            f"SELECT Id,N'Bố',N'Thân nhân',N'Kinh',{encrypted},{encrypted} FROM LYLICH WHERE MaHV=?",
            "Tôn giáo TN",
            code,
            "Kinh tế thân nhân",
            code,
            code,
        )
        sheet = cursor.execute(
            "INSERT PHIEUXACMINH(MaHV,SoPhieu,NgayLap,KetQua,NguoiTao) OUTPUT inserted.Id "
            "VALUES(?,N'XM-RET','2023-01-02',N'Kết quả',N'test')",
            code,
        ).fetchone()[0]
        cursor.execute(
            f"INSERT CT_PHIEUXACMINH(PhieuId,NoiDung,KetQua) VALUES(?,{encrypted},N'Phù hợp')",
            sheet,
            "Nội dung cũ",
            code,
        )
        cursor.execute(
            f"INSERT KETQUAHTRL(MaHV,NamHoc,HocKy,DiemTB,XepLoaiHT,XepLoaiRL,KyLuatDen,HinhThucKyLuat) "
            f"VALUES(?,N'2023-2024',1,8,N'Giỏi',N'Tốt','2024-01-01',{encrypted})",
            code,
            "Khiển trách",
            code,
        )
        cursor.execute("CLOSE SYMMETRIC KEY HoSoAES")
        admin_id = cursor.execute(
            "SELECT Id FROM NGUOIDUNG WHERE TenDangNhap=N'admin'"
        ).fetchval()
        cursor.execute(
            "INSERT TIEUCHIXET(TenDot,NamHoc,DiemToiThieu,DiemChiHuyToiThieu,XepLoaiRLToiThieu,TrangThaiDuyet,NguoiTao) "
            "VALUES(N'Kiểm tra lưu trữ',N'2023-2024',7,0,N'Khá',3,N'test')"
        )
    admin = {"Id": admin_id}
    assert any(
        item["MaHV"] == code
        for item in ok(canbo.get("/api/candidates?year=2023-2024"))["items"]
    )
    indicator = next(
        item
        for item in ok(canbo.get("/api/source-indicators"))
        if item["NamHoc"] == "2023-2024"
    )
    assert indicator["SoDuDieuKien"] == 1
    closure = {
        "NgayKetThuc": date.today().isoformat(),
        "LyDo": "Không đạt điều kiện xét",
    }
    assert post(canbo, f"/api/cases/{code}/non-admission", closure).status_code == 403
    ok(post(tochuc, f"/api/cases/{code}/non-admission", closure))
    assert (
        next(x for x in ok(canbo.get("/api/cases")) if x["MaHV"] == code)["TienTrinh"]
        == "Không kết nạp"
    )
    canbo_detail = ok(canbo.get(f"/api/cases/{code}"))
    assert canbo_detail["status"] == "Không kết nạp"
    assert canbo_detail["closure"] is None
    closed_result = next(
        x
        for x in ok(canbo.get(f"/api/cases/{code}"))["results"]
        if x["NamHoc"] == "2023-2024"
    )
    assert delete(canbo, f"/api/results/{closed_result['Id']}").status_code == 409
    assert all(
        item["MaHV"] != code
        for item in ok(canbo.get("/api/candidates?year=2023-2024"))["items"]
    )
    indicator = next(
        item
        for item in ok(canbo.get("/api/source-indicators"))
        if item["NamHoc"] == "2023-2024"
    )
    assert indicator["SoDuDieuKien"] == 0
    assert (
        next(x for x in ok(tochuc.get("/api/cases")) if x["MaHV"] == code)["TienTrinh"]
        == "Không kết nạp"
    )
    assert purge_sensitive(admin) == {"purged": 0}
    assert (
        ok(tochuc.get(f"/api/cases/{code}"))["verification_details"][0]["NoiDung"]
        == "Nội dung cũ"
    )
    with connect() as connection:
        connection.cursor().execute(
            "UPDATE HOSOKETTHUC SET NgayKetThuc='2023-01-01' WHERE MaHV=?", code
        )
    assert purge_sensitive(admin) == {"purged": 1}
    assert purge_sensitive(admin) == {"purged": 0}
    with connect() as connection:
        cursor = connection.cursor()
        assert tuple(
            cursor.execute(
                "SELECT DanToc,TonGiao,NoiO,LichSuBanThan,HoanCanhKinhTe,KetLuanThamTra FROM LYLICH WHERE MaHV=?",
                code,
            ).fetchone()
        ) == (None, None, None, None, None, None)
        assert tuple(
            cursor.execute(
                "SELECT DanToc,TonGiaoTN,HoanCanhKinhTe FROM CT_LYLICH WHERE HoTen=N'Thân nhân'"
            ).fetchone()
        ) == (None, None, None)
        assert tuple(
            cursor.execute(
                "SELECT NoiDung,KetQua FROM CT_PHIEUXACMINH WHERE PhieuId=?", sheet
            ).fetchone()
        ) == (None, None)
        assert (
            cursor.execute(
                "SELECT KetQua FROM PHIEUXACMINH WHERE Id=?", sheet
            ).fetchval()
            is None
        )
        assert tuple(
            cursor.execute(
                "SELECT KyLuatDen,HinhThucKyLuat FROM KETQUAHTRL WHERE MaHV=?", code
            ).fetchone()
        ) == (None, None)
    detail = ok(tochuc.get(f"/api/cases/{code}"))
    assert detail["closure"]["NgayXoaNhayCam"]
    assert detail["verification_details"][0]["NoiDung"] is None
    assert (
        post(
            canbo,
            "/api/actions/1.1",
            {
                "MaHV": code,
                "NamHoc": "2023-2024",
                "HocKy": 1,
                "DiemTB": 8,
                "XepLoaiHT": "Giỏi",
                "XepLoaiRL": "Tốt",
            },
        ).status_code
        == 409
    )
    denied = ok(
        post(
            canbo,
            "/api/results/bulk",
            {
                "rows": [
                    {
                        "MaHV": code,
                        "NamHoc": "2023-2024",
                        "HocKy": 1,
                        "DiemTB": 8,
                        "XepLoaiHT": "Giỏi",
                        "XepLoaiRL": "Tốt",
                        "KyLuatDen": "2027-01-01",
                    }
                ]
            },
        )
    )
    assert denied["saved"] == 0 and len(denied["errors"]) == 1
    admitted = "202399909"
    ok(post(canbo, "/api/students", {"MaHV": admitted, "HoTen": "Đã kết nạp"}))
    with connect() as connection:
        connection.cursor().execute(
            "INSERT QUYETDINH(MaHV,Loai,SoQD,NgayQD,NguoiTao) "
            "VALUES(?,N'Kết nạp',N'QD-RET','2023-01-01',N'test')",
            admitted,
        )
    assert (
        post(
            tochuc,
            f"/api/cases/{admitted}/non-admission",
            {"NgayKetThuc": "2023-01-01", "LyDo": "Sai"},
        ).status_code
        == 409
    )


def test_encrypted_backup_restores(clients):
    from app.services.backup import create_log_backup
    from app.repositories.database import one_row

    admin = clients["quantri"]
    assert post(clients["canbo"], "/api/backups", {}).status_code == 403
    backup = ok(post(admin, "/api/backups", {}))
    path = Path(backup["path"])
    log_path = None
    try:
        assert path.is_file()
        assert path.read_bytes().startswith(b"HTTTBAK1")
        assert not path.with_suffix("").exists()
        with connect() as connection:
            account = one_row(
                connection.cursor().execute(
                    "SELECT Id,TenDangNhap,MaNhom FROM NGUOIDUNG WHERE TenDangNhap=N'admin'"
                )
            )
        log_backup = create_log_backup(account)
        log_path = Path(log_backup["path"])
        assert log_path.is_file() and log_path.read_bytes().startswith(b"HTTTBAK1")
        assert (
            ok(post(admin, f"/api/backups/{backup['id']}/restore-test", {}))["ok"]
            is True
        )
    finally:
        path.unlink(missing_ok=True)
        if log_path:
            log_path.unlink(missing_ok=True)


def test_report_target_matches_period(clients):
    with connect() as connection:
        connection.cursor().executemany(
            "INSERT KEHOACHPTD(TenKeHoach,NamHoc,DonVi,ChiTieuNguon,ChiTieuKetNap,TrangThaiDuyet,NguoiTao) "
            "VALUES(?,?,N'Đại đội 159, Tiểu đoàn 1',0,?,?,N'test')",
            [
                ("Kế hoạch năm sau", "2026-2027", 9, 3),
                ("Kế hoạch chưa duyệt", "2024-2025", 8, 0),
            ],
        )
    stats = ok(
        post(
            clients["tochuc"],
            "/api/actions/3.7",
            {
                "TuNgay": "2024-09-01",
                "DenNgay": "2025-08-31",
                "DonVi": "Đại đội 159, Tiểu đoàn 1",
            },
        )
    )["stats"]
    assert stats["chi_tieu_ket_nap"] == 1


def test_edit_and_delete_pending_plans_and_criteria(clients):
    canbo, chiuy, tochuc = (clients[key] for key in ("canbo", "chiuy", "tochuc"))
    criterion = {
        "TenDot": "Đợt nháp",
        "NamHoc": "2022-2023",
        "DiemToiThieu": 7,
        "DiemChiHuyToiThieu": 6,
        "XepLoaiRLToiThieu": "Khá",
    }
    criterion_id = ok(post(tochuc, "/api/criteria", criterion))["id"]
    assert patch(canbo, f"/api/criteria/{criterion_id}", criterion).status_code == 403
    ok(patch(tochuc, f"/api/criteria/{criterion_id}", {**criterion, "DiemToiThieu": 8}))
    assert (
        next(x for x in ok(tochuc.get("/api/criteria")) if x["Id"] == criterion_id)[
            "DiemToiThieu"
        ]
        == 8
    )
    ok(delete(tochuc, f"/api/criteria/{criterion_id}"))
    assert patch(tochuc, f"/api/criteria/{criterion_id}", criterion).status_code == 409
    approved_criterion = ok(post(tochuc, "/api/criteria", criterion))["id"]
    ok(patch(chiuy, f"/api/criteria/{approved_criterion}/approve"))
    assert (
        patch(tochuc, f"/api/criteria/{approved_criterion}", criterion).status_code
        == 409
    )
    assert delete(tochuc, f"/api/criteria/{approved_criterion}").status_code == 409

    plan = {
        "TenKeHoach": "Kế hoạch nháp",
        "NamHoc": "2022-2023",
        "DonVi": "Đại đội 159, Tiểu đoàn 1",
        "ChiTieuNguon": 2,
        "ChiTieuKetNap": 1,
    }
    plan_id = ok(post(tochuc, "/api/plans", plan))["id"]
    ok(
        post(
            tochuc,
            f"/api/plans/{plan_id}/milestones",
            {"MaHV": "202301201", "CongDoan": "Thẩm tra", "MocKeHoach": "2023-01-01"},
        )
    )
    assert (
        patch(
            tochuc,
            f"/api/plans/{plan_id}",
            {**plan, "DonVi": "Đại đội 258, Tiểu đoàn 2"},
        ).status_code
        == 409
    )
    assert patch(canbo, f"/api/plans/{plan_id}", plan).status_code == 403
    ok(patch(tochuc, f"/api/plans/{plan_id}", {**plan, "ChiTieuNguon": 3}))
    assert (
        next(x for x in ok(tochuc.get("/api/plans")) if x["Id"] == plan_id)[
            "ChiTieuNguon"
        ]
        == 3
    )
    ok(delete(tochuc, f"/api/plans/{plan_id}"))
    with connect() as connection:
        assert (
            connection.cursor()
            .execute("SELECT COUNT(*) FROM CT_KEHOACHPTD WHERE KeHoachId=?", plan_id)
            .fetchval()
            == 0
        )
    approved_plan = ok(post(tochuc, "/api/plans", plan))["id"]
    ok(patch(chiuy, f"/api/plans/{approved_plan}/approve"))
    assert patch(tochuc, f"/api/plans/{approved_plan}", plan).status_code == 409
    assert delete(tochuc, f"/api/plans/{approved_plan}").status_code == 409


def test_demo_cases_cover_stages(clients):
    from app.repositories.demo_cases import seed_demo_cases

    assert seed_demo_cases() == {"created": 4}
    assert seed_demo_cases() == {"created": 0}
    cases = {
        item["MaHV"]: item["TienTrinh"]
        for item in ok(clients["tochuc"].get("/api/cases"))
    }
    assert cases["202301221"] == "Trong nguồn"
    assert cases["202301222"] == "Đang thẩm tra"
    assert cases["202301223"] == "Đảng viên dự bị"
    assert cases["202301224"] == "Đảng viên chính thức"
    detail = ok(clients["tochuc"].get("/api/cases/202301224"))
    assert detail["student"]["HoTen"] == "Phạm Quốc Việt"
    assert detail["student"]["NgaySinh"] == "2004-03-09"
    assert detail["student"]["Lop"] == "CNTT3"
    assert detail["student"]["DonVi"] == "Đại đội 159, Tiểu đoàn 1"
    assert detail["student"]["Email"] == "hv202301224@example.test"
    assert (
        detail["verification_details"][0]["NoiDung"]
        == "Đối chiếu thông tin thân nhân trong lý lịch"
    )
    assert (
        detail["biodata"]["LichSuBanThan"]
        == "Học tập tại Học viện Kỹ thuật Quân sự từ năm 2023."
    )
    assert detail["decisions"][-1]["Loai"] == "Chính thức"
    code = "202301224"
    sheet = detail["steps"]["PHIEUXACMINH"][0]["Id"]
    path = f"/api/cases/{code}/documents/PHIEUXACMINH/{sheet}/print"
    printed = clients["tochuc"].get(path)
    assert (
        printed.status_code == 200
        and "Đối chiếu thông tin thân nhân trong lý lịch" in printed.text
    )
    assert (
        "Đối chiếu thông tin thân nhân trong lý lịch"
        not in clients["chiuy"].get(path).text
    )
    assert clients["canbo"].get(path).status_code == 404
    assert clients["hocvien"].get(path).status_code == 403
    decision = detail["decisions"][-1]["Id"]
    assert (
        clients["tochuc"]
        .get(f"/api/cases/{code}/documents/QUYETDINH/{decision}/print")
        .status_code
        == 200
    )
    from app.services.security import password_hash

    with connect() as connection:
        connection.cursor().execute(
            "INSERT NGUOIDUNG(TenDangNhap,MatKhauHash,MaNhom,HoTen,PhamViDonVi,MaHV) "
            "VALUES(N'demo_student',?,N'hocvien',N'Phạm Quốc Việt',N'Đại đội 159, Tiểu đoàn 1',?)",
            password_hash("DemoStudent@12345"),
            code,
        )
    student = TestClient(app)
    try:
        assert (
            student.post(
                "/api/login",
                json={"username": "demo_student", "password": "DemoStudent@12345"},
            ).status_code
            == 200
        )
        bio_id = detail["steps"]["LYLICH"][0]["Id"]
        bio_print = student.get(f"/api/cases/{code}/documents/LYLICH/{bio_id}/print")
        assert bio_print.status_code == 200
        assert (
            "Học tập tại Học viện Kỹ thuật Quân sự từ năm 2023." not in bio_print.text
            and "••••••" in bio_print.text
        )
        assert student.get(path).status_code == 404
        assert (
            student.get(
                f"/api/cases/{code}/documents/QUYETDINH/{decision}/print"
            ).status_code
            == 200
        )
    finally:
        student.close()


def test_admin_catalog_and_given_name_order(clients):
    admin, canbo, chiuy, tochuc = (
        clients[key] for key in ("quantri", "canbo", "chiuy", "tochuc")
    )
    unit = "Đại đội 258, Tiểu đoàn 2"
    for code, name in (("202388801", "Nguyễn Bình"), ("202388802", "Trần An")):
        ok(
            post(
                admin,
                "/api/students",
                {
                    "MaHV": code,
                    "HoTen": name,
                    "DonVi": unit,
                    "Lop": "Đạn 1",
                    "KhoaHoc": "K58",
                },
            )
        )
    assert (
        patch(canbo, "/api/students/202388802", {"HoTen": "Sai phạm vi"}).status_code
        == 403
    )
    assert [row["MaHV"] for row in ok(admin.get("/api/students?q=20238880"))] == [
        "202388802",
        "202388801",
    ]
    assert [row["MaHV"] for row in ok(tochuc.get("/api/cases?q=20238880"))] == [
        "202388802",
        "202388801",
    ]
    assert admin.get("/api/cases/202388802").status_code == 403
    assert (
        patch(
            admin,
            "/api/students/202388802",
            {
                "HoTen": "Trần An",
                "NgaySinh": "2099-01-01",
            },
        ).status_code
        == 400
    )
    ok(
        patch(
            admin,
            "/api/students/202388802",
            {
                "HoTen": "Trần An",
                "NgaySinh": "2004-05-20",
                "Email": "tran.an@example.test",
                "DonVi": "Hệ 3",
                "Lop": "Đạn 1",
                "KhoaHoc": "K58",
            },
        )
    )
    edited = ok(admin.get("/api/students?q=202388802"))[0]
    assert (
        edited["NgaySinh"] == "2004-05-20"
        and edited["Email"] == "tran.an@example.test"
        and edited["DonVi"] == "Hệ 3"
    )

    for code, name in (("DVSORT001", "Nguyễn Bình"), ("DVSORT002", "Trần An")):
        ok(
            post(
                admin,
                "/api/members",
                {
                    "MaDV": code,
                    "HoTen": name,
                    "DonVi": unit,
                    "NgayChinhThuc": "2024-01-01",
                    "NgayBatDauCungHoc": "2024-01-01",
                },
            )
        )
    assert [row["MaDV"] for row in ok(admin.get("/api/members?q=DVSORT"))] == [
        "DVSORT002",
        "DVSORT001",
    ]
    assert (
        patch(chiuy, "/api/members/DVSORT002", {"HoTen": "Sai phạm vi"}).status_code
        == 404
    )
    ok(
        patch(
            admin,
            "/api/members/DVSORT002",
            {
                "HoTen": "Trần An",
                "NgayChinhThuc": "2024-02-01",
                "NgayBatDauCungHoc": "2024-02-01",
                "DonVi": "Hệ 3",
            },
        )
    )
    updated_member = ok(admin.get("/api/members?q=DVSORT002"))[0]
    assert updated_member["NgayChinhThuc"] == "2024-02-01"
    assert updated_member["DonVi"] == "Hệ 3"
    ok(delete(admin, "/api/members/DVSORT001"))
    ok(delete(admin, "/api/members/DVSORT002"))
    ok(delete(admin, "/api/students/202388801"))
    ok(delete(admin, "/api/students/202388802"))


def test_audit_grouped_by_user_and_session(clients):
    from app.repositories.database import transaction
    from app.services.workflow import audit

    admin, canbo = clients["quantri"], clients["canbo"]
    admin_id = ok(admin.get("/api/me"))["user"]["Id"]
    actor = next(
        item for item in ok(admin.get("/api/users")) if item["TenDangNhap"] == "canbo1"
    )
    ok(
        post(
            canbo,
            "/api/students",
            {"MaHV": "202399910", "HoTen": "Học viên kiểm nhật ký"},
        )
    )
    assert canbo.get(f"/api/audit/users/{actor['Id']}/sessions").status_code == 403
    sessions = ok(admin.get(f"/api/audit/users/{actor['Id']}/sessions"))
    assert any(item["PhienId"] and item["SoThaoTac"] >= 2 for item in sessions)
    entries = ok(
        admin.get(
            f"/api/audit/users/{actor['Id']}/entries?phien={sessions[0]['PhienId']}"
        )
    )["rows"]
    assert any(
        item["MaDoiTuong"] == "202399910" and item["HanhDong"] == "CREATE"
        for item in entries
    )
    assert (
        admin.get(f"/api/audit/users/{actor['Id']}/entries?phien=bad").status_code
        == 400
    )
    ok(delete(canbo, "/api/students/202399910"))

    with transaction() as connection:
        cursor = connection.cursor()
        for number in range(102):
            audit(cursor, {"Id": admin_id}, "TEST_AUDIT", "TEST", str(number))
    assert any(
        item["PhienId"] is None
        for item in ok(admin.get(f"/api/audit/users/{admin_id}/sessions"))
    )
    first = ok(admin.get(f"/api/audit/users/{admin_id}/entries?phien=legacy"))
    assert len(first["rows"]) == 100 and first["has_more"]
    next_page = ok(
        admin.get(
            f"/api/audit/users/{admin_id}/entries?phien=legacy&before={first['next_before']}"
        )
    )
    assert next_page["rows"] and next_page["rows"][0]["Id"] < first["next_before"]
    assert ok(admin.get("/api/audit/verify"))["valid"] is True


def test_case_search_reaches_beyond_first_200(clients):
    with connect() as connection:
        connection.cursor().executemany(
            "INSERT HOCVIEN(MaHV,HoTen,DonVi) VALUES(?,?,N'Đại đội 159, Tiểu đoàn 1')",
            [(f"ZZZ{i:03d}", f"Học viên tìm kiếm {i}") for i in range(210)],
        )
    initial = ok(clients["canbo"].get("/api/cases?sort=MaHV"))
    assert len(initial) == 200 and all(row["MaHV"] != "ZZZ209" for row in initial)
    found = ok(clients["canbo"].get("/api/cases?q=ZZZ209"))
    assert len(found) == 1 and found[0]["MaHV"] == "ZZZ209"
    found_student = ok(clients["canbo"].get("/api/students?q=ZZZ209"))
    assert len(found_student) == 1 and found_student[0]["MaHV"] == "ZZZ209"


def test_directory_sorting_permission_selection_and_account_edit(clients):
    canbo, chiuy, admin = (clients[key] for key in ("canbo", "chiuy", "quantri"))
    student_rows = ok(canbo.get("/api/students?q=202&sort=MaHV&direction=desc"))
    assert [row["MaHV"] for row in student_rows] == sorted(
        [row["MaHV"] for row in student_rows], reverse=True
    )
    assert canbo.get("/api/students?sort=NoSuchColumn").status_code == 400
    assert ok(canbo.get("/api/cases?q=202&sort=HoTen&direction=desc"))
    case_rows = ok(canbo.get("/api/cases?q=202&sort=MaHV&direction=desc"))
    assert [row["MaHV"] for row in case_rows] == sorted(
        [row["MaHV"] for row in case_rows], reverse=True
    )
    assert ok(canbo.get("/api/cases?sort=TienTrinh"))
    assert chiuy.get("/api/cases?direction=sideways").status_code == 400
    members = ok(chiuy.get("/api/members?q=DV001&sort=HoTen"))
    assert len(members) == 1 and members[0]["MaDV"] == "DV001"
    assert chiuy.get("/api/members?sort=invalid").status_code == 400

    rights = ok(admin.get("/api/permissions"))
    original = [
        item["code"] for item in rights if item["role"] == "canbo" and item["granted"]
    ]
    selected = [code for code in original if code != "1.1"]
    put = lambda client, path, data: client.put(
        path, json=data, headers={"X-CSRF-Token": client.csrf}
    )
    assert put(canbo, "/api/permissions/canbo", {"codes": selected}).status_code == 403
    assert put(admin, "/api/permissions/canbo", {"codes": ["2.1"]}).status_code == 400
    assert (
        put(admin, "/api/permissions/canbo", {"codes": ["1.1", "1.1"]}).status_code
        == 400
    )
    assert (
        patch(admin, "/api/permissions/canbo/1.1", {"granted": "false"}).status_code
        == 400
    )
    try:
        ok(put(admin, "/api/permissions/canbo", {"codes": selected}))
        assert "1.1" not in [
            item["code"] for item in ok(canbo.get("/api/meta"))["steps"]
        ]
        assert post(canbo, "/api/actions/1.1", {}).status_code == 403
    finally:
        ok(put(admin, "/api/permissions/canbo", {"codes": original}))

    account_id = ok(
        post(
            admin,
            "/api/users",
            {
                "TenDangNhap": "qa_permissions",
                "MatKhau": "Initial@12345",
                "MaNhom": "canbo",
                "HoTen": "Tài khoản kiểm thử",
                "PhamViDonVi": "Đại đội 159, Tiểu đoàn 1",
            },
        )
    )["id"]
    assert (
        post(
            admin,
            "/api/users",
            {
                "TenDangNhap": "qa_permissions",
                "MatKhau": "Initial@12345",
                "MaNhom": "quantri",
            },
        ).status_code
        == 409
    )
    assert (
        patch(canbo, f"/api/users/{account_id}", {"HoTen": "Sai quyền"}).status_code
        == 403
    )
    assert (
        patch(admin, f"/api/users/{account_id}/active", {"active": "false"}).status_code
        == 400
    )
    assert (
        patch(
            admin,
            f"/api/users/{account_id}",
            {
                "HoTen": "Học viên kiểm thử",
                "MaNhom": "hocvien",
                "MaHV": "NO_SUCH_STUDENT",
            },
        ).status_code
        == 400
    )
    ok(
        patch(
            admin,
            f"/api/users/{account_id}",
            {
                "HoTen": "Học viên kiểm thử",
                "MaNhom": "hocvien",
                "MaHV": "202301201",
                "MatKhau": "Changed@12345",
            },
        )
    )
    account = next(
        item for item in ok(admin.get("/api/users")) if item["Id"] == account_id
    )
    assert account["MaNhom"] == "hocvien" and account["MaHV"] == "202301201"
    assert (
        TestClient(app)
        .post(
            "/api/login",
            json={
                "username": "qa_permissions",
                "password": "Changed@12345",
            },
        )
        .status_code
        == 200
    )
