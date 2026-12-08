from __future__ import annotations

import os
import uuid

os.environ["HTTT_DB_NAME"] = "HTTT_PTD_Test_" + uuid.uuid4().hex[:12]

import pytest
from fastapi.testclient import TestClient

from app.repositories.database import connect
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


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def test_source_decisions_and_approval(clients):
    cb, cy = clients["canbo"], clients["chiuy"]
    data = ok(cb.get("/api/candidates?year=2026-2027"))
    assert data["summary"][0]["ChiTieu"] == 4
    assert data["summary"][0]["TrongNguon"] == 1
    assert data["summary"][0]["ConThieu"] == 3
    assert all(x["DonVi"] == "Đại đội 159, Tiểu đoàn 1" for x in data["items"])
    assert next(x for x in data["items"] if x["MaHV"] == "202301210")["GiamDiem"]
    assert not any(
        x["eligible"] for x in ok(cb.get("/api/candidates?year=2020-2021"))["items"]
    )
    other = ok(clients["tochuc"].get("/api/candidates?year=2026-2027"))
    assert (
        "kỷ luật" in next(x for x in other["items"] if x["MaHV"] == "202501205")["LyDo"]
    )
    target = next(
        x["MaHV"] for x in data["items"] if x["eligible"] and not x["TrongNguon"]
    )
    payload = dict(
        TenDot="Đợt kiểm thử",
        DonVi="Đại đội 159, Tiểu đoàn 1",
        NamHoc="2026-2027",
        NgayLap="2026-12-08",
        MaHVList=target,
    )
    assert post(cy, "/api/actions/1.2", payload).status_code == 403
    identity = ok(post(cb, "/api/actions/1.2", payload))["list_id"]
    item = next(x for x in ok(cb.get("/api/source-lists")) if x["Id"] == identity)
    assert (
        patch(
            cb,
            f"/api/source-lists/{identity}",
            dict(MaHVList=target, PhienBan="0" * 16),
        ).status_code
        == 409
    )
    ok(post(cy, "/api/actions/1.3", dict(DsNguonId=identity, KetQua="Thông qua")))
    assert (
        patch(
            cb,
            f"/api/source-lists/{identity}",
            dict(MaHVList=target, PhienBan=item["PhienBan"]),
        ).status_code
        == 400
    )
    assert post(cb, "/api/actions/1.2", payload).status_code == 400
    ok(
        post(
            cb,
            "/api/actions/1.4",
            dict(MaHV=target, SoGiay="CN-TEST", NgayCap="2026-12-08"),
        )
    )
    assert (
        post(
            cb,
            "/api/actions/1.4",
            dict(MaHV=target, SoGiay="CN-DUP", NgayCap="2026-12-08"),
        ).status_code
        == 400
    )
    assert cb.get(f"/api/source-lists/{identity}/print").status_code == 200
    assert clients["quantri"].get("/api/candidates?year=2026-2027").status_code == 403


def test_students_privacy_and_session_audit(clients):
    admin, cb, cy, hv = [clients[x] for x in ("quantri", "canbo", "chiuy", "hocvien")]
    assert (
        post(cb, "/api/students", dict(MaHV="BAD", HoTen="Sai mã")).status_code == 400
    )
    ok(
        post(
            admin,
            "/api/students",
            dict(MaHV="202399901", HoTen="Trần An", DonVi="Hệ 3"),
        )
    )
    assert (
        patch(cb, "/api/students/202399901", dict(HoTen="Sai phạm vi")).status_code
        == 403
    )
    assert admin.get("/api/students/202301201/results").status_code == 403
    assert hv.get("/api/students/202301207/results").status_code == 403
    assert hv.get("/api/students/202301201/results").status_code == 200
    req = ok(
        post(
            hv,
            "/api/corrections",
            dict(
                MaHV="202301201",
                BangDuLieu="HOCVIEN",
                KhoaBanGhi="202301201",
                TruongDuLieu="Lop",
                NoiDungDeNghi="CNTT3A",
                LyDo="Cập nhật lớp",
            ),
        )
    )["id"]
    ok(
        patch(
            cy,
            f"/api/corrections/{req}",
            dict(TrangThai="Chấp thuận", LyDoXuLy="Đã kiểm tra"),
        )
    )
    assert (
        next(x for x in ok(cb.get("/api/students")) if x["MaHV"] == "202301201")["Lop"]
        == "CNTT3A"
    )
    assert hv.get("/api/audit/verify").status_code == 403
    actor = next(
        x for x in ok(admin.get("/api/users")) if x["TenDangNhap"] == "hocvien1"
    )
    sessions = ok(admin.get(f"/api/audit/users/{actor['Id']}/sessions"))
    assert sessions[0]["PhienId"]
    entries = ok(
        admin.get(
            f"/api/audit/users/{actor['Id']}/entries?phien={sessions[0]['PhienId']}"
        )
    )
    assert any(x["HanhDong"] == "REQUEST_CORRECTION" for x in entries["rows"])
    assert ok(admin.get("/api/audit/verify"))["valid"]
    request = ok(
        post(
            hv,
            "/api/corrections",
            dict(
                MaHV="202301201",
                BangDuLieu="DSNGUON",
                KhoaBanGhi="1",
                TruongDuLieu="TenDot",
                NoiDungDeNghi="Nguồn đã thông qua (điều chỉnh)",
                LyDo="Sửa tên đợt",
            ),
        )
    )["id"]
    ok(
        patch(
            cy,
            f"/api/corrections/{request}",
            dict(TrangThai="Chấp thuận", LyDoXuLy="Đã kiểm tra văn bản"),
        )
    )
    assert next(x for x in ok(cb.get("/api/source-lists")) if x["Id"] == 1)[
        "TenDot"
    ].endswith("(điều chỉnh)")
    ok(delete(admin, "/api/students/202399901"))


def test_reports_permissions_and_removed_modules(clients):
    admin, cb, cy, tc = [clients[x] for x in ("quantri", "canbo", "chiuy", "tochuc")]
    rows = ok(tc.get("/api/reports?year=2026-2027"))
    assert len(rows) > 1 and sum(x["SoHocVien"] for x in rows) == 18
    assert len(ok(cb.get("/api/reports?year=2026-2027"))) == 1
    export = cb.get("/api/reports/export?year=2026-2027")
    assert export.status_code == 200 and "Nguyễn Minh Quân" not in export.text
    for path in (
        "/api/members",
        "/api/cases",
        "/api/backups",
        "/api/collection-requests",
        "/api/offline",
    ):
        assert admin.get(path).status_code == 404
    assert post(tc, "/api/actions/2.1", {}).status_code == 404
    assert {x["code"] for x in ok(admin.get("/api/meta"))["all_steps"]} == {
        "1.1",
        "1.2",
        "1.3",
        "1.4",
    }
    ok(patch(admin, "/api/permissions/canbo/1.1", dict(granted=False)))
    assert post(cb, "/api/actions/1.1", {}).status_code == 403
    assert post(cb, "/api/results/bulk", dict(rows=[{}])).status_code == 403
    ok(patch(admin, "/api/permissions/canbo/1.1", dict(granted=True)))
    identity = ok(
        post(
            tc,
            "/api/plans",
            dict(
                TenKeHoach="Kế hoạch thử",
                NamHoc="2026-2027",
                DonVi="Đại đội 159, Tiểu đoàn 1",
                ChiTieuNguon=2,
            ),
        )
    )["id"]
    ok(
        patch(
            tc,
            f"/api/plans/{identity}",
            dict(
                TenKeHoach="Kế hoạch sửa",
                NamHoc="2026-2027",
                DonVi="Đại đội 159, Tiểu đoàn 1",
                ChiTieuNguon=3,
            ),
        )
    )
    ok(patch(cy, f"/api/plans/{identity}/approve"))
    assert delete(tc, f"/api/plans/{identity}").status_code == 409
    assert delete(tc, "/api/criteria/1").status_code == 409


def test_results_import_and_encryption(clients):
    cb = clients["canbo"]
    result = ok(
        post(
            cb,
            "/api/results/bulk",
            dict(
                rows=[
                    dict(
                        MaHV="202301207",
                        NamHoc="2025-2026",
                        HocKy=2,
                        DiemTB=8,
                        XepLoaiHT="Giỏi",
                        XepLoaiRL="Tốt",
                        HinhThucKyLuat="Khiển trách",
                    ),
                    dict(
                        MaHV="202201202",
                        NamHoc="2026-2027",
                        HocKy=1,
                        DiemTB=8,
                        XepLoaiHT="Giỏi",
                        XepLoaiRL="Tốt",
                    ),
                ]
            ),
        )
    )
    assert result["saved"] == 1 and result["errors"][0]["row"] == 2
    with connect() as connection:
        cipher = (
            connection.cursor()
            .execute(
                "SELECT HinhThucKyLuat FROM KETQUAHTRL WHERE MaHV='202301207' AND NamHoc='2025-2026'"
            )
            .fetchval()
        )
        assert (
            isinstance(cipher, bytes) and "Khiển trách".encode("utf-16le") not in cipher
        )
    rows = ok(cb.get("/api/students/202301207/results"))
    assert rows[0]["DiemTB"] == 8.4


def test_configuration_crud_and_accounts(clients):
    tc, admin = clients["tochuc"], clients["quantri"]
    criteria = dict(
        TenDot="Tiêu chí thử",
        NamHoc="2027-2028",
        DiemToiThieu=7,
        DiemChiHuyToiThieu=6,
        XepLoaiRLToiThieu="Tốt",
    )
    identity = ok(post(tc, "/api/criteria", criteria))["id"]
    ok(patch(tc, f"/api/criteria/{identity}", {**criteria, "DiemToiThieu": 8}))
    ok(delete(tc, f"/api/criteria/{identity}"))
    plan = dict(
        TenKeHoach="Kế hoạch xóa", NamHoc="2027-2028", DonVi="Hệ 3", ChiTieuNguon=3
    )
    identity = ok(post(tc, "/api/plans", plan))["id"]
    ok(patch(tc, f"/api/plans/{identity}", {**plan, "ChiTieuNguon": 4}))
    ok(delete(tc, f"/api/plans/{identity}"))
    user = dict(
        TenDangNhap="testaccount",
        HoTen="Nguyễn Minh Anh",
        MaNhom="canbo",
        PhamViDonVi="Hệ 3",
        MatKhau="Example@12345",
    )
    identity = ok(post(admin, "/api/users", user))["id"]
    ok(patch(admin, f"/api/users/{identity}", {**user, "HoTen": "Nguyễn Văn Anh"}))
    ok(patch(admin, f"/api/users/{identity}/active", dict(active=False)))
    assert not next(x for x in ok(admin.get("/api/users")) if x["Id"] == identity)[
        "HoatDong"
    ]
    assert (
        admin.put(
            "/api/permissions/canbo",
            json=dict(codes=["1.3"]),
            headers={"X-CSRF-Token": admin.csrf},
        ).status_code
        == 400
    )


def test_correction_targets_match_user_scope(clients):
    hv, cb, tc, admin = [clients[x] for x in ("hocvien", "canbo", "tochuc", "quantri")]
    target = ok(hv.get("/api/correction-targets?student=202301201"))
    assert target["student"]["MaHV"] == "202301201"
    assert any(row["Id"] == 1 for row in target["sources"])
    assert set(target["sources"][0]) == {"Id", "TenDot", "YKien"}
    assert hv.get("/api/correction-targets?student=202301207").status_code == 403
    assert cb.get("/api/correction-targets?student=202201202").status_code == 403
    assert tc.get("/api/correction-targets?student=202201202").status_code == 200
    assert admin.get("/api/correction-targets?student=202301201").status_code == 403


def test_unit_choices_and_correction_owner(clients):
    cb, cy, tc, hv, admin = [
        clients[key] for key in ("canbo", "chiuy", "tochuc", "hocvien", "quantri")
    ]
    assert ok(cb.get("/api/units")) == ["Đại đội 159, Tiểu đoàn 1"]
    assert ok(hv.get("/api/units")) == ["Đại đội 159, Tiểu đoàn 1"]
    assert "Hệ 3" in ok(tc.get("/api/units"))
    assert ok(admin.get("/api/units")) == ok(tc.get("/api/units"))
    identity = ok(
        post(
            cy,
            "/api/corrections",
            dict(
                MaHV="202301201",
                BangDuLieu="HOCVIEN",
                KhoaBanGhi="202301201",
                TruongDuLieu="KhoaHoc",
                NoiDungDeNghi="K59A",
                LyDo="Kiểm tra người duyệt",
            ),
        )
    )["id"]
    request = next(x for x in ok(cy.get("/api/corrections")) if x["Id"] == identity)
    assert request["NguoiYeuCau"] == ok(cy.get("/api/me"))["user"]["Id"]
    assert (
        patch(
            cy,
            f"/api/corrections/{identity}",
            dict(TrangThai="Chấp thuận", LyDoXuLy="Tự duyệt"),
        ).status_code
        == 403
    )


def test_result_crud_keeps_selected_subject(clients):
    cb, cy = clients["canbo"], clients["chiuy"]
    codes = ("202399941", "202399942")
    for code, name in zip(codes, ("Nguyễn Minh Phúc", "Trần Minh Châu")):
        ok(post(cb, "/api/students", dict(MaHV=code, HoTen=name)))
    data = dict(
        NamHoc="2028-2029", HocKy=1, DiemTB=8, XepLoaiHT="Giỏi", XepLoaiRL="Tốt"
    )
    assert (
        post(
            cb, f"/api/students/{codes[0]}/results", {**data, "MaHV": codes[1]}
        ).status_code
        == 409
    )
    for code in codes:
        ok(post(cb, f"/api/students/{code}/results", data))
    first = ok(cb.get(f"/api/students/{codes[0]}/results"))[0]
    second = ok(cb.get(f"/api/students/{codes[1]}/results"))[0]
    assert (
        post(cb, f"/api/students/{codes[0]}/results", {**data, "DiemTB": 5}).status_code
        == 409
    )
    for changed in ({"MaHV": codes[1]}, {"NamHoc": "2029-2030"}, {"HocKy": 2}):
        assert (
            patch(cb, f"/api/results/{first['Id']}", {**data, **changed}).status_code
            == 409
        )
    assert patch(cy, f"/api/results/{first['Id']}", data).status_code == 403
    assert post(cb, "/api/students/202201202/results", data).status_code == 403
    ok(patch(cb, f"/api/results/{first['Id']}", {**data, "DiemTB": 9}))
    assert ok(cb.get(f"/api/students/{codes[0]}/results"))[0]["Id"] == first["Id"]
    assert ok(cb.get(f"/api/students/{codes[0]}/results"))[0]["DiemTB"] == 9
    assert ok(cb.get(f"/api/students/{codes[1]}/results"))[0]["DiemTB"] == 8
    ok(delete(cb, f"/api/results/{first['Id']}"))
    assert len(ok(cb.get(f"/api/students/{codes[1]}/results"))) == 1
    ok(delete(cb, f"/api/results/{second['Id']}"))
    for code in codes:
        ok(delete(cb, f"/api/students/{code}"))


def test_standalone_sql_installer():
    import subprocess
    from pathlib import Path
    from app.config import SQL_SERVER

    database = "HTTT_Installer_Test_" + uuid.uuid4().hex[:12]
    try:
        result = subprocess.run(
            [
                "sqlcmd",
                "-S",
                SQL_SERVER,
                "-E",
                "-b",
                "-f",
                "65001",
                "-v",
                "DatabaseName=" + database,
                "-i",
                str(Path("db/install_demo.sql")),
            ],
            capture_output=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        with connect(database) as connection:
            cursor = connection.cursor()
            assert cursor.execute("SELECT COUNT(*) FROM sys.tables").fetchval() == 16
            assert cursor.execute("SELECT COUNT(*) FROM HOCVIEN").fetchval() == 18
            assert cursor.execute("SELECT COUNT(*) FROM QUYEN").fetchval() == 4
            assert cursor.execute("SELECT OBJECT_ID('DANGVIEN')").fetchval() is None
    finally:
        with connect("master", autocommit=True) as connection:
            if connection.cursor().execute("SELECT DB_ID(?)", database).fetchval():
                connection.cursor().execute(
                    f"ALTER DATABASE [{database}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE"
                )
                connection.cursor().execute(f"DROP DATABASE [{database}]")
