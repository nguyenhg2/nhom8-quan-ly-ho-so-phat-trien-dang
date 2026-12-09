from __future__ import annotations

import os
import uuid
from datetime import date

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
            "pct": "pct1",
            "tochuc": "tochuc1",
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


def test_demo_roster_has_all_courses_and_history(clients):
    from collections import Counter

    tc, cb, pct, admin = [clients[k] for k in ("tochuc", "canbo", "pct", "quantri")]
    roster = ok(tc.get("/api/students"))
    assert Counter(x["KhoaHoc"] for x in roster) == dict(
        K58=200, K59=200, K60=200, K61=200
    )
    assert all(
        x["NgaySinh"] and len(x["HoTen"].split()) >= 2 and x["Lop"] and x["Email"]
        for x in roster
    )
    for course in ("K58", "K59", "K60", "K61"):
        rows = ok(tc.get("/api/students", params={"cohort": course}))
        assert len(rows) == 200 and all(x["KhoaHoc"] == course for x in rows)
    for student in (roster[0], roster[230], roster[-1]):
        assert ok(tc.get("/api/students", params={"q": student["MaHV"]}))[0] == student
    assert len(ok(cb.get("/api/students"))) < 200
    assert ok(pct.get("/api/students")) == roster
    assert ok(cb.get("/api/students", params={"unit": "Hệ 3"})) == []
    assert len(ok(admin.get("/api/users"))) == 20
    with connect() as connection:
        cursor = connection.cursor()
        assert cursor.execute("SELECT COUNT(*) FROM KETQUAHTRL").fetchval() == 3920
        assert cursor.execute("SELECT COUNT(*) FROM GIAYCNBD").fetchval() == 13
        assert cursor.execute("SELECT COUNT(*) FROM DSNGUON").fetchval() == 26
        assert (
            cursor.execute(
                "SELECT COUNT(*) FROM KETQUAHTRL WHERE DiemTB NOT BETWEEN 0 AND 4 OR DiemChiHuy NOT BETWEEN 0 AND 10"
            ).fetchval()
            == 0
        )


def test_source_decisions_and_approval(clients):
    cb, cy = clients["canbo"], clients["pct"]
    data = ok(cb.get("/api/candidates?year=2026-2027"))
    assert data["summary"][0]["ChiTieu"] == 12
    assert data["summary"][0]["TrongNguon"] == 3
    assert data["summary"][0]["ConThieu"] == 9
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
        HocKyXet=1,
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
            dict(MaHV=target, SoGiay="CN-TEST", NgayCap=date.today().isoformat()),
        )
    )
    assert (
        post(
            cb,
            "/api/actions/1.4",
            dict(MaHV=target, SoGiay="CN-DUP", NgayCap=date.today().isoformat()),
        ).status_code
        == 400
    )
    assert cb.get(f"/api/source-lists/{identity}/print").status_code == 200
    assert clients["quantri"].get("/api/candidates?year=2026-2027").status_code == 403


def test_students_privacy_and_session_audit(clients):
    admin, cb, cy = [clients[x] for x in ("quantri", "canbo", "pct")]
    assert (
        post(cb, "/api/students", dict(MaHV="BAD", HoTen="Sai mã")).status_code == 400
    )
    ok(
        post(
            cb,
            "/api/students",
            dict(
                MaHV="202399901",
                HoTen="Trần An",
                DonVi="Đại đội 159, Tiểu đoàn 1",
                Lop="CNTT3",
                KhoaHoc="K59",
                NgaySinh="2004-03-15",
            ),
        )
    )
    assert (
        patch(cy, "/api/students/202399901", dict(HoTen="Sai phạm vi")).status_code
        == 403
    )
    assert admin.get("/api/students/202301201/results").status_code == 403
    assert cy.get("/api/students/202301201/results").status_code == 200
    req = ok(
        post(
            cb,
            "/api/corrections",
            dict(
                MaHV="202301201",
                BangDuLieu="HOCVIEN",
                KhoaBanGhi="202301201",
                TruongDuLieu="Lop",
                NoiDungDeNghi="CNTT2",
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
        == "CNTT2"
    )
    assert cb.get("/api/audit/verify").status_code == 403
    actor = next(x for x in ok(admin.get("/api/users")) if x["TenDangNhap"] == "canbo1")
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
            cb,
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
    ok(delete(cb, "/api/students/202399901"))


def test_reports_permissions_and_removed_modules(clients):
    admin, cb, cy, tc = [clients[x] for x in ("quantri", "canbo", "pct", "tochuc")]
    rows = ok(tc.get("/api/reports?year=2026-2027"))
    assert len(rows) > 1 and sum(x["SoHocVien"] for x in rows) == 800
    assert len(ok(cb.get("/api/reports?year=2026-2027"))) == 1
    export = cb.get("/api/reports/export-excel?year=2026-2027")
    assert export.status_code == 200 and "Nguyễn Minh Quân" not in export.text
    assert cb.get("/api/reports/export?year=2026-2027").status_code == 404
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
                NamHoc="2028-2029",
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
                NamHoc="2028-2029",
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
                        NamHoc="2023-2024",
                        HocKy=2,
                        DiemTB=3.2,
                        XepLoaiHT="Giỏi",
                        XepLoaiRL="Tốt",
                        HinhThucKyLuat="Khiển trách",
                    ),
                    dict(
                        MaHV="202201202",
                        NamHoc="2026-2027",
                        HocKy=1,
                        DiemTB=3.2,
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
                "SELECT HinhThucKyLuat FROM KETQUAHTRL WHERE MaHV='202301207' AND NamHoc='2023-2024' AND HocKy=2"
            )
            .fetchval()
        )
        assert (
            isinstance(cipher, bytes) and "Khiển trách".encode("utf-16le") not in cipher
        )
    record = next(
        x
        for x in ok(cb.get("/api/students/202301207/results"))
        if x["NamHoc"] == "2023-2024" and x["HocKy"] == 2
    )
    ok(
        patch(
            cb,
            f"/api/results/{record['Id']}",
            dict(DiemTB=3.2, XepLoaiRL="Tốt", HinhThucKyLuat=""),
        )
    )
    with connect() as connection:
        assert (
            connection.cursor()
            .execute("SELECT HinhThucKyLuat FROM KETQUAHTRL WHERE Id=?", record["Id"])
            .fetchval()
            == cipher
        )
    rows = ok(cb.get("/api/students/202301207/results"))
    assert rows[0]["DiemTB"] <= 4


def test_configuration_crud_and_accounts(clients):
    tc, admin = clients["tochuc"], clients["quantri"]
    criteria = dict(
        TenDot="Tiêu chí thử",
        NamHoc="2027-2028",
        DiemToiThieu=2.5,
        DiemChiHuyToiThieu=2.5,
        XepLoaiRLToiThieu="Tốt",
    )
    identity = ok(post(tc, "/api/criteria", criteria))["id"]
    ok(patch(tc, f"/api/criteria/{identity}", {**criteria, "DiemToiThieu": 3.2}))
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
    pct, cb, tc, admin = [clients[x] for x in ("pct", "canbo", "tochuc", "quantri")]
    target = ok(pct.get("/api/correction-targets?student=202301201"))
    assert target["student"]["MaHV"] == "202301201"
    assert any(row["Id"] == 1 for row in target["sources"])
    assert set(target["sources"][0]) == {"Id", "TenDot", "YKien"}
    assert pct.get("/api/correction-targets?student=202301207").status_code == 200
    assert cb.get("/api/correction-targets?student=202201202").status_code == 403
    assert tc.get("/api/correction-targets?student=202201202").status_code == 200
    assert admin.get("/api/correction-targets?student=202301201").status_code == 403


def test_unit_choices_and_correction_owner(clients):
    cb, cy, tc, admin = [clients[key] for key in ("canbo", "pct", "tochuc", "quantri")]
    assert ok(cb.get("/api/units")) == ["Đại đội 159, Tiểu đoàn 1"]
    assert ok(cy.get("/api/units")) == ok(tc.get("/api/units"))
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
                TruongDuLieu="Lop",
                NoiDungDeNghi="CNTT1",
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
    cb, cy = clients["canbo"], clients["pct"]
    codes = ("202399941", "202399942")
    for code, name in zip(codes, ("Nguyễn Minh Phúc", "Trần Minh Châu")):
        ok(
            post(
                cb,
                "/api/students",
                dict(
                    MaHV=code,
                    HoTen=name,
                    Lop="CNTT3",
                    KhoaHoc="K59",
                    NgaySinh="2004-05-20",
                ),
            )
        )
    data = dict(
        NamHoc="2025-2026", HocKy=1, DiemTB=3.2, XepLoaiHT="Giỏi", XepLoaiRL="Tốt"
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
    ok(patch(cb, f"/api/results/{first['Id']}", {**data, "DiemTB": 3.4}))
    assert ok(cb.get(f"/api/students/{codes[0]}/results"))[0]["Id"] == first["Id"]
    assert ok(cb.get(f"/api/students/{codes[0]}/results"))[0]["DiemTB"] == 3.4
    assert ok(cb.get(f"/api/students/{codes[1]}/results"))[0]["DiemTB"] == 3.2
    ok(delete(cb, f"/api/results/{first['Id']}"))
    assert len(ok(cb.get(f"/api/students/{codes[1]}/results"))) == 1
    ok(delete(cb, f"/api/results/{second['Id']}"))
    for code in codes:
        ok(delete(cb, f"/api/students/{code}"))


def test_sql_installer():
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
            assert cursor.execute("SELECT COUNT(*) FROM sys.tables").fetchval() == 18
            assert cursor.execute("SELECT COUNT(*) FROM HOCVIEN").fetchval() == 800
            assert cursor.execute("SELECT COUNT(*) FROM QUYEN").fetchval() == 4
            assert cursor.execute("SELECT OBJECT_ID('DANGVIEN')").fetchval() is None
    finally:
        with connect("master", autocommit=True) as connection:
            if connection.cursor().execute("SELECT DB_ID(?)", database).fetchval():
                connection.cursor().execute(
                    f"ALTER DATABASE [{database}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE"
                )
                connection.cursor().execute(f"DROP DATABASE [{database}]")


@pytest.mark.parametrize(
    "changed",
    [
        {"HoTen": "Anh"},
        {"HoTen": "Nguyễn 123"},
        {"HoTen": 123},
        {"Lop": ""},
        {"Lop": "A" * 41},
        {"KhoaHoc": "K58"},
        {"NgaySinh": "2027-01-01"},
        {"NgaySinh": "2023-01-01"},
        {"NgaySinh": "1800-01-01"},
        {"NgaySinh": "2004-02-30"},
        {"Email": "anh@"},
        {"Email": ["a@b.vn"]},
        {"MaHV": "20231234"},
        {"MaHV": 202399951},
        {"DonVi": "Đại đội 259, Tiểu đoàn 2"},
    ],
)
def test_student_input_matches_csv_validation(clients, changed):
    cb = clients["canbo"]
    data = dict(
        MaHV="202399951",
        HoTen="Nguyễn Minh Phúc",
        NgaySinh="2004-05-20",
        Lop="CNTT3",
        KhoaHoc="K59",
        Email="phuc@example.test",
    )
    data.update(changed)
    assert post(cb, "/api/students", data).status_code in (400, 403)
    result = ok(post(cb, "/api/students/bulk", {"rows": [data]}))
    assert (
        result["saved"] == 0
        and result["errors"][0]["row"] == 1
        and result["errors"][0]["error"]
    )


@pytest.mark.parametrize(
    "changed",
    [
        {"DiemTB": -0.1},
        {"DiemTB": 4.01},
        {"DiemTB": "NaN"},
        {"DiemTB": "Infinity"},
        {"DiemTB": True},
        {"DiemTB": 3.141},
        {"DiemChiHuy": 10.01},
        {"DiemChiHuy": "NaN"},
        {"XepLoaiHT": "Xuất sắc"},
        {"XepLoaiRL": "Sai"},
        {"HocKy": 1.5},
        {"HocKy": 3},
        {"HocKy": True},
        {"NamHoc": "2026-2028"},
        {"NamHoc": "2029-2030"},
        {"NamHoc": "2022-2023"},
        {"KyLuatDen": "2026-02-30"},
        {"HinhThucKyLuat": "a" * 301},
    ],
)
def test_result_input_rejects_invalid_numbers_and_periods(clients, changed):
    cb = clients["canbo"]
    code = "202399952"
    if not ok(cb.get("/api/students", params={"q": code})):
        ok(
            post(
                cb,
                "/api/students",
                dict(
                    MaHV=code,
                    HoTen="Trần Minh Châu",
                    Lop="CNTT3",
                    KhoaHoc="K59",
                    NgaySinh="2004-07-20",
                ),
            )
        )
    data = dict(
        MaHV=code,
        NamHoc="2025-2026",
        HocKy=1,
        DiemTB=3.2,
        DiemChiHuy=3.0,
        XepLoaiRL="Tốt",
    )
    data.update(changed)
    assert post(cb, f"/api/students/{code}/results", data).status_code == 400
    result = ok(post(cb, "/api/results/bulk", {"rows": [data]}))
    assert result["saved"] == 0 and result["errors"][0]["error"]
    assert ok(cb.get(f"/api/students/{code}/results")) == []


def test_three_latest_semesters_and_approval_locks(clients):
    from app.services.source import period_window

    cb, cy = clients["canbo"], clients["pct"]
    code = "202399950"
    ok(
        post(
            cb,
            "/api/students",
            dict(
                MaHV=code,
                HoTen="Lê Hoàng Minh",
                Lop="CNTT3",
                KhoaHoc="K59",
                NgaySinh="2004-05-20",
            ),
        )
    )

    def put(year, semester, **extra):
        return post(
            cb,
            "/api/actions/1.1",
            dict(
                MaHV=code,
                NamHoc=year,
                HocKy=semester,
                DiemTB=4,
                DiemChiHuy=8.75,
                XepLoaiRL="Tốt",
                **extra,
            ),
        )

    def candidate(semester=1):
        return next(
            x
            for x in ok(
                cb.get(
                    "/api/candidates",
                    params={"year": "2026-2027", "semester": semester},
                )
            )["items"]
            if x["MaHV"] == code
        )

    assert period_window("2026-2027", 2) == [
        dict(NamHoc="2026-2027", HocKy=2),
        dict(NamHoc="2026-2027", HocKy=1),
        dict(NamHoc="2025-2026", HocKy=2),
    ]
    for year, semester in [("2024-2025", 1), ("2024-2025", 2), ("2025-2026", 2)]:
        ok(put(year, semester))
    x = candidate()
    assert not x["eligible"] and x["SoHocKy"] == 2 and x["DiemTB"] is None
    ok(
        post(
            cb,
            "/api/actions/1.1",
            dict(
                MaHV=code,
                NamHoc="2025-2026",
                HocKy=1,
                DiemTB=2.4,
                DiemChiHuy=8.75,
                XepLoaiRL="Tốt",
            ),
        )
    )
    x = candidate()
    assert (
        x["SoHocKy"] == 3
        and x["DiemTB"] > 3.4
        and not x["eligible"]
        and "HK1 · 2025-2026" in x["LyDo"]
    )
    middle = next(
        x
        for x in ok(cb.get(f"/api/students/{code}/results"))
        if x["NamHoc"] == "2025-2026" and x["HocKy"] == 1
    )
    valid = dict(DiemTB=2.5, DiemChiHuy=6.25, XepLoaiRL="Khá")
    ok(patch(cb, f"/api/results/{middle['Id']}", valid))
    assert candidate()["eligible"] and candidate(2)["eligible"]
    for invalid in (
        {"DiemChiHuy": 6.24},
        {"XepLoaiRL": "Trung bình"},
        {"DiemChiHuy": None},
    ):
        ok(patch(cb, f"/api/results/{middle['Id']}", {**valid, **invalid}))
        assert not candidate()["eligible"]
    ok(patch(cb, f"/api/results/{middle['Id']}", valid))
    source = dict(
        TenDot="Kiểm tra đúng 3 kỳ",
        DonVi="Đại đội 159, Tiểu đoàn 1",
        NamHoc="2026-2027",
        HocKyXet=1,
        NgayLap="2026-12-08",
        MaHVList=code,
    )
    identity = ok(post(cb, "/api/actions/1.2", source))["list_id"]
    ok(patch(cb, f"/api/results/{middle['Id']}", {**valid, "DiemTB": 2.4}))
    assert (
        post(
            cy, "/api/actions/1.3", dict(DsNguonId=identity, KetQua="Thông qua")
        ).status_code
        == 400
    )
    ok(patch(cb, f"/api/results/{middle['Id']}", valid))
    ok(post(cy, "/api/actions/1.3", dict(DsNguonId=identity, KetQua="Thông qua")))
    results = ok(cb.get(f"/api/students/{code}/results"))
    for result in results[:3]:
        assert result["DaKhoa"] and not result["ChoPhepXoa"]
        assert patch(cb, f"/api/results/{result['Id']}", valid).status_code == 409
        assert delete(cb, f"/api/results/{result['Id']}").status_code == 409
    older = results[-1]
    assert not older["DaKhoa"] and older["ChoPhepXoa"]
    ok(delete(cb, f"/api/results/{older['Id']}"))
    assert delete(cb, f"/api/students/{code}").status_code == 409
    assert candidate()["TrongNguon"]


def test_invalid_configuration_and_correction_fields(clients):
    tc, cb, admin = clients["tochuc"], clients["canbo"], clients["quantri"]
    criterion = dict(
        TenDot="Ràng buộc",
        NamHoc="2027-2028",
        DiemToiThieu=2.5,
        DiemChiHuyToiThieu=2.5,
        XepLoaiRLToiThieu="Khá",
    )
    for changed in (
        {"DiemToiThieu": 7},
        {"DiemChiHuyToiThieu": "NaN"},
        {"NamHoc": "2027-2029"},
        {"XepLoaiRLToiThieu": "Sai"},
        {"TenDot": "a" * 101},
    ):
        assert post(tc, "/api/criteria", {**criterion, **changed}).status_code == 400
    plan = dict(TenKeHoach="Kế hoạch", NamHoc="2028-2029", DonVi="Hệ 3", ChiTieuNguon=3)
    for changed in (
        {"ChiTieuNguon": 1.2},
        {"ChiTieuNguon": -1},
        {"ChiTieuNguon": True},
        {"ChiTieuNguon": 2**32},
        {"DonVi": "Không tồn tại"},
    ):
        assert post(tc, "/api/plans", {**plan, **changed}).status_code == 400
    for column, value in [
        ("HoTen", "Tên123"),
        ("NgaySinh", "2028-01-01"),
        ("KhoaHoc", "K58"),
        ("Lop", "a" * 41),
    ]:
        assert (
            post(
                cb,
                "/api/corrections",
                dict(
                    MaHV="202301201",
                    BangDuLieu="HOCVIEN",
                    KhoaBanGhi="202301201",
                    TruongDuLieu=column,
                    NoiDungDeNghi=value,
                    LyDo="Cập nhật",
                ),
            ).status_code
            == 400
        )
    account = dict(
        TenDangNhap="invalidtest",
        HoTen="Nguyễn Minh Anh",
        MaNhom="canbo",
        PhamViDonVi="Hệ 3",
        MatKhau="Example@12345",
    )
    for changed in (
        {"HoTen": True},
        {"MaNhom": []},
        {"PhamViDonVi": "Không tồn tại"},
        {"MatKhau": "a" * 201},
    ):
        assert post(admin, "/api/users", {**account, **changed}).status_code == 400


def test_account_keeps_password_exactly_as_entered(clients):
    password = "  Example@12345  "
    ok(
        post(
            clients["quantri"],
            "/api/users",
            dict(
                TenDangNhap="passwordspaces",
                HoTen="Nguyễn Minh Anh",
                MaNhom="tochuc",
                MatKhau=password,
            ),
        )
    )
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/login", json=dict(username="passwordspaces", password=password)
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/login",
                json=dict(username="passwordspaces", password=password.strip()),
            ).status_code
            == 401
        )


@pytest.mark.parametrize("point", [0, 4.1, 7.75, 10])
def test_508_uses_ten_point_scale_for_form_and_csv(clients, point):
    cb = clients["canbo"]
    code = "202399953"
    if not ok(cb.get("/api/students", params={"q": code})):
        ok(
            post(
                cb,
                "/api/students",
                dict(
                    MaHV=code,
                    HoTen="Trần Hoàng Minh",
                    NgaySinh="2004-02-12",
                    Lop="CNTT3",
                    KhoaHoc="K59",
                ),
            )
        )
    data = dict(
        MaHV=code,
        NamHoc="2025-2026",
        HocKy=1,
        DiemTB=3.2,
        DiemChiHuy=point,
        XepLoaiRL="Tốt",
    )
    saved = ok(post(cb, "/api/results/bulk", {"rows": [data]}))
    assert saved["saved"] == 1 and not saved["errors"]
    record = ok(cb.get(f"/api/students/{code}/results"))[0]
    assert record["DiemChiHuy"] == point and record["DiemTB"] == 3.2
    ok(delete(cb, f"/api/results/{record['Id']}"))
    ok(post(cb, f"/api/students/{code}/results", data))
    record = ok(cb.get(f"/api/students/{code}/results"))[0]
    assert record["DiemChiHuy"] == point
    ok(delete(cb, f"/api/results/{record['Id']}"))
    tc = clients["tochuc"]
    criterion = dict(
        TenDot="Thang đánh giá 508",
        NamHoc="2028-2029",
        DiemToiThieu=2.5,
        DiemChiHuyToiThieu=point,
        XepLoaiRLToiThieu="Khá",
    )
    identity = ok(post(tc, "/api/criteria", criterion))["id"]
    assert (
        next(x for x in ok(tc.get("/api/criteria")) if x["Id"] == identity)[
            "DiemChiHuyToiThieu"
        ]
        == point
    )
    assert (
        post(
            tc,
            "/api/criteria",
            {**criterion, "TenDot": "Vượt thang 508", "DiemChiHuyToiThieu": 10.01},
        ).status_code
        == 400
    )
    ok(delete(tc, f"/api/criteria/{identity}"))


def test_upgrade_508_keeps_academic_results_and_runs_once():
    from pathlib import Path
    from app.repositories.database import run_script, upgrade_508

    database = "HTTT_508_Test_" + uuid.uuid4().hex[:12]
    try:
        with connect("master", autocommit=True) as connection:
            connection.cursor().execute(f"CREATE DATABASE [{database}]")
        with connect(database) as connection:
            cursor = connection.cursor()
            run_script(cursor, Path("db/schema.sql"))
            cursor.execute("ALTER TABLE KETQUAHTRL DROP CONSTRAINT CK_RESULT_508")
            cursor.execute(
                "ALTER TABLE KETQUAHTRL ADD CHECK(DiemChiHuy BETWEEN 0 AND 4)"
            )
            cursor.execute("ALTER TABLE TIEUCHIXET DROP CONSTRAINT CK_CRITERIA_508")
            cursor.execute(
                "ALTER TABLE TIEUCHIXET ADD CHECK(DiemChiHuyToiThieu BETWEEN 0 AND 4)"
            )
            cursor.execute(
                "INSERT HOCVIEN(MaHV,HoTen,NgaySinh,DonVi,Lop,KhoaHoc) VALUES('202399954',N'Nguyễn Hoàng Minh','2004-02-12',N'Đại đội 159, Tiểu đoàn 1','CNTT3','K59')"
            )
            cursor.execute(
                "INSERT KETQUAHTRL(MaHV,NamHoc,HocKy,DiemTB,XepLoaiHT,XepLoaiRL,DiemChiHuy) VALUES('202399954','2026-2027',1,3.2,N'Giỏi',N'Tốt',3.1)"
            )
            cursor.execute(
                "INSERT TIEUCHIXET(TenDot,NamHoc,DiemToiThieu,DiemChiHuyToiThieu,XepLoaiRLToiThieu,TrangThaiDuyet,NguoiTao) VALUES(N'Xét nguồn','2026-2027',2.5,2.5,N'Khá',3,'tochuc1')"
            )
            upgrade_508(cursor)
            upgrade_508(cursor)
            assert tuple(
                map(
                    float,
                    cursor.execute(
                        "SELECT DiemTB,DiemChiHuy FROM KETQUAHTRL"
                    ).fetchone(),
                )
            ) == (3.2, 7.75)
            assert tuple(
                map(
                    float,
                    cursor.execute(
                        "SELECT DiemToiThieu,DiemChiHuyToiThieu FROM TIEUCHIXET"
                    ).fetchone(),
                )
            ) == (2.5, 6.25)
            assert not cursor.execute(
                "SELECT is_disabled FROM sys.triggers WHERE name='TR_CRITERIA_LOCK'"
            ).fetchval()
            connection.commit()
    finally:
        with connect("master", autocommit=True) as connection:
            if connection.cursor().execute("SELECT DB_ID(?)", database).fetchval():
                connection.cursor().execute(
                    f"ALTER DATABASE [{database}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE"
                )
                connection.cursor().execute(f"DROP DATABASE [{database}]")


def test_report_and_excel_use_both_score_scales(clients):
    tc = clients["tochuc"]
    data = ok(tc.get("/api/reports/detail?year=2026-2027"))
    assert any(
        x["LyDo"] == "Đánh giá 508 thiếu hoặc dưới ngưỡng" and x["SoHocVien"] > 0
        for x in data["failure_reasons"]
    )
    export = tc.get("/api/reports/export-excel?year=2026-2027")
    assert export.status_code == 200
    assert "Kết quả học tập (thang 4)" in export.text
    assert "Đánh giá 508 (thang 10)" in export.text
    assert "chỉ huy" not in export.text.lower()


@pytest.mark.parametrize(
    "current,expected",
    [
        (dict(NamHoc="2026-2027", HocKy=1), dict(NamHoc="2025-2026", HocKy=2)),
        (dict(NamHoc="2026-2027", HocKy=2), dict(NamHoc="2026-2027", HocKy=1)),
        (dict(NamHoc="2027-2028", HocKy=1), dict(NamHoc="2026-2027", HocKy=2)),
    ],
)
def test_completed_period_follows_current_semester(current, expected):
    from app.services.validation import completed_period

    assert completed_period(current) == expected


def test_result_years_reject_unfinished_year_for_all_write_routes(clients):
    cb = clients["canbo"]
    code = "202399955"
    ok(
        post(
            cb,
            "/api/students",
            dict(
                MaHV=code,
                HoTen="Lê Minh Đức",
                NgaySinh="2004-02-12",
                Lop="CNTT3",
                KhoaHoc="K59",
            ),
        )
    )
    assert ok(cb.get("/api/meta"))["completed_period"] == dict(
        NamHoc="2025-2026", HocKy=2
    )
    base = dict(
        MaHV=code,
        NamHoc="2025-2026",
        HocKy=2,
        DiemTB=3.2,
        DiemChiHuy=8,
        XepLoaiRL="Tốt",
    )
    for year in ("2022-2023", "2026-2027", "2027-2028"):
        data = {**base, "NamHoc": year}
        assert post(cb, f"/api/students/{code}/results", data).status_code == 400
        assert post(cb, "/api/actions/1.1", data).status_code == 400
        imported = ok(post(cb, "/api/results/bulk", {"rows": [data]}))
        assert imported["saved"] == 0 and imported["errors"][0]["error"]
    ok(post(cb, f"/api/students/{code}/results", base))
    record = ok(cb.get(f"/api/students/{code}/results"))[0]
    assert record["KyDaKetThuc"]
    assert (
        patch(
            cb, f"/api/results/{record['Id']}", {**base, "NamHoc": "2026-2027"}
        ).status_code
        == 409
    )
    ok(delete(cb, f"/api/results/{record['Id']}"))
    ok(delete(cb, f"/api/students/{code}"))


def test_admin_opens_next_semester_and_source_window_stays_fixed(clients):
    admin, cb = clients["quantri"], clients["canbo"]

    def put(actor, period):
        return actor.put(
            "/api/academic-period", json=period, headers={"X-CSRF-Token": actor.csrf}
        )

    first = dict(NamHoc="2026-2027", HocKy=1)
    second = dict(NamHoc="2026-2027", HocKy=2)
    assert ok(admin.get("/api/academic-period")) == first
    assert put(cb, second).status_code == 403
    assert put(admin, dict(NamHoc="2027-2028", HocKy=1)).status_code == 400
    before = ok(cb.get("/api/candidates?year=2026-2027"))
    assert before["periods"] == [
        dict(NamHoc="2025-2026", HocKy=2),
        dict(NamHoc="2025-2026", HocKy=1),
        dict(NamHoc="2024-2025", HocKy=2),
    ]
    approved = ok(cb.get("/api/students/202301201/results"))
    locked_before = {r["Id"] for r in approved if r["DaKhoa"]}
    code = "202399956"
    ok(
        post(
            cb,
            "/api/students",
            dict(
                MaHV=code,
                HoTen="Trần Minh Đức",
                NgaySinh="2004-05-20",
                Lop="CNTT3",
                KhoaHoc="K59",
            ),
        )
    )
    data = dict(
        MaHV=code,
        NamHoc="2026-2027",
        HocKy=1,
        DiemTB=3.2,
        DiemChiHuy=8,
        XepLoaiRL="Tốt",
    )
    assert post(cb, f"/api/students/{code}/results", data).status_code == 400
    try:
        ok(put(admin, second))
        assert ok(cb.get("/api/meta"))["completed_period"] == dict(
            NamHoc="2026-2027", HocKy=1
        )
        assert ok(cb.get("/api/candidates?year=2026-2027&semester=2"))["periods"] == [
            dict(NamHoc="2026-2027", HocKy=1),
            dict(NamHoc="2025-2026", HocKy=2),
            dict(NamHoc="2025-2026", HocKy=1),
        ]
        ok(post(cb, f"/api/students/{code}/results", data))
        assert (
            post(cb, f"/api/students/{code}/results", {**data, "HocKy": 2}).status_code
            == 400
        )
        record = ok(cb.get(f"/api/students/{code}/results"))[0]
        assert record["KyDaKetThuc"]
        assert (
            ok(cb.get("/api/candidates?year=2026-2027&semester=2&source=1"))["periods"]
            == before["periods"]
        )
        locked_after = {
            r["Id"]
            for r in ok(cb.get("/api/students/202301201/results"))
            if r["DaKhoa"]
        }
        assert locked_after == locked_before
        assert put(admin, first).status_code == 400
        ok(delete(cb, f"/api/results/{record['Id']}"))
        ok(delete(cb, f"/api/students/{code}"))
    finally:
        with connect() as connection:
            connection.cursor().execute(
                "UPDATE HOCKYHIENTAI SET NamHoc='2026-2027',HocKy=1 WHERE Id=1"
            )
            connection.commit()


def test_class_catalog_matches_role_unit_and_course(clients):
    cb, cy, tc, admin = [clients[x] for x in ("canbo", "pct", "tochuc", "quantri")]
    local = ok(cb.get("/api/classes"))
    assert {r["Lop"] for r in local} == {"CNTT1", "CNTT2", "CNTT3"}
    assert all(
        r["DonVi"] == "Đại đội 159, Tiểu đoàn 1" and r["KhoaHoc"] == "K59"
        for r in local
    )
    global_rows = ok(admin.get("/api/classes"))
    assert global_rows == ok(tc.get("/api/classes")) == ok(cy.get("/api/classes"))
    assert len({r["DonVi"] for r in global_rows}) == 17
    assert {r["KhoaHoc"] for r in global_rows} == {"K58", "K59", "K60", "K61"}


@pytest.mark.parametrize("school_class", ["CNNT3", "CNTT9", "Đạn 1", "DKNN", "CNTT3A"])
def test_student_class_is_checked_in_form_csv_and_corrections(clients, school_class):
    cb = clients["canbo"]
    data = dict(
        MaHV="202399961",
        HoTen="Nguyễn Minh Đức",
        NgaySinh="2004-05-20",
        Lop=school_class,
        KhoaHoc="K59",
    )
    assert post(cb, "/api/students", data).status_code == 400
    imported = ok(post(cb, "/api/students/bulk", {"rows": [data]}))
    assert imported["saved"] == 0 and "Lớp" in imported["errors"][0]["error"]
    assert (
        patch(cb, "/api/students/202301201", dict(Lop=school_class)).status_code == 400
    )
    assert (
        post(
            clients["canbo"],
            "/api/corrections",
            dict(
                MaHV="202301201",
                BangDuLieu="HOCVIEN",
                KhoaBanGhi="202301201",
                TruongDuLieu="Lop",
                NoiDungDeNghi=school_class,
                LyDo="Cập nhật lớp",
            ),
        ).status_code
        == 400
    )


def test_existing_class_stays_available_after_its_last_student_is_deleted(clients):
    import pyodbc

    cb = clients["canbo"]
    unit = "Đại đội 159, Tiểu đoàn 1"
    with connect() as connection:
        connection.cursor().execute(
            "INSERT DANHMUCLOP(DonVi,KhoaHoc,Lop) VALUES(?,?,?)",
            unit,
            "K59",
            "Lớp demo",
        )
        connection.commit()

    code = "202399962"
    data = dict(
        MaHV=code,
        HoTen="Trần Minh Đức",
        NgaySinh="2004-05-20",
        Lop="Lớp demo",
        KhoaHoc="K59",
    )
    ok(post(cb, "/api/students", data))
    with connect() as connection:
        with pytest.raises(pyodbc.IntegrityError):
            connection.cursor().execute(
                "UPDATE HOCVIEN SET Lop=N'CNTT9' WHERE MaHV=?", code
            )
        connection.rollback()
    ok(delete(cb, f"/api/students/{code}"))
    assert any(r["Lop"] == "Lớp demo" for r in ok(cb.get("/api/classes")))
    ok(post(cb, "/api/students", data))
    ok(patch(cb, f"/api/students/{code}", dict(Lop="CNTT2")))
    assert ok(cb.get("/api/students", params={"q": code}))[0]["Lop"] == "CNTT2"
    ok(delete(cb, f"/api/students/{code}"))
    with connect() as connection:
        connection.cursor().execute(
            "DELETE DANHMUCLOP WHERE DonVi=? AND KhoaHoc=? AND Lop=?",
            unit,
            "K59",
            "Lớp demo",
        )
        connection.commit()


def test_pct_reads_all_units_and_filters_without_editing_students(clients):
    pct, tc = clients["pct"], clients["tochuc"]
    assert ok(pct.get("/api/me"))["user"]["PhamViDonVi"] is None
    for path in (
        "students",
        "units",
        "classes",
        "certificates",
        "source-lists",
        "plans",
    ):
        assert ok(pct.get("/api/" + path)) == ok(tc.get("/api/" + path))
    units = ok(pct.get("/api/units"))
    assert len(units) == 17 and "Hệ 3" in units
    for unit in units:
        roster = ok(pct.get("/api/students", params={"unit": unit}))
        assert roster and all(x["DonVi"] == unit for x in roster)
        assert pct.get(f"/api/students/{roster[0]['MaHV']}/results").status_code == 200
        for path in ("candidates", "reports/detail"):
            data = ok(
                pct.get("/api/" + path, params={"year": "2026-2027", "unit": unit})
            )
            assert data["summary"] and all(x["DonVi"] == unit for x in data["summary"])
    report = ok(pct.get("/api/reports/detail?year=2026-2027"))
    assert report["meta"]["PhamViDonVi"] == "Toàn Học viện"
    assert len(report["summary"]) == 17
    export = pct.get("/api/reports/export-excel?year=2026-2027")
    assert export.status_code == 200 and all(unit in export.text for unit in units)
    for source in ok(pct.get("/api/source-lists")):
        assert pct.get(f"/api/source-lists/{source['Id']}/print").status_code == 200
        scoped = ok(
            pct.get(
                "/api/candidates",
                params={"year": source["NamHoc"], "source": source["Id"]},
            )
        )
        assert all(x["DonVi"] == source["DonVi"] for x in scoped["items"])


@pytest.mark.parametrize("group", ["pct", "tochuc", "quantri"])
def test_only_managing_staff_can_change_student_data(clients, group):
    actor = clients[group]
    assert post(actor, "/api/students", {}).status_code == 403
    assert (
        patch(actor, "/api/students/202301201", {"HoTen": "Nguyễn Văn An"}).status_code
        == 403
    )
    assert delete(actor, "/api/students/202301201").status_code == 403
    for path in (
        "/api/students/bulk",
        "/api/results/bulk",
        "/api/students/202301201/results",
        "/api/actions/1.1",
    ):
        assert post(actor, path, {"rows": [{}]}).status_code == 403
    assert patch(actor, "/api/results/1", {}).status_code == 403
    assert delete(actor, "/api/results/1").status_code == 403


@pytest.mark.parametrize("group", ["hocvien", "chiuy"])
def test_admin_cannot_assign_retired_roles(clients, group):
    admin = clients["quantri"]
    data = dict(
        TenDangNhap="retiredrole",
        HoTen="Nguyễn Văn An",
        MaNhom=group,
        MatKhau="Example@12345",
        PhamViDonVi="Hệ 3",
        MaHV="202301201",
    )
    assert post(admin, "/api/users", data).status_code == 400
    target = next(
        x for x in ok(admin.get("/api/users")) if x["TenDangNhap"] == "canbo258"
    )
    assert patch(admin, f"/api/users/{target['Id']}", data).status_code == 400


def test_pct_approves_other_battalion_source_and_plan(clients):
    pct, tc = clients["pct"], clients["tochuc"]
    with TestClient(app) as cb:
        cb.csrf = ok(
            cb.post("/api/login", json=dict(username="canbo259", password="Demo@12345"))
        )["csrf"]
        candidates = ok(cb.get("/api/candidates?year=2026-2027"))["items"]
        candidate = next(x for x in candidates if x["eligible"] and not x["TrongNguon"])
        identity = ok(
            post(
                cb,
                "/api/actions/1.2",
                dict(
                    TenDot="Nguồn Tiểu đoàn 2 kiểm thử PCT",
                    DonVi=candidate["DonVi"],
                    NamHoc="2026-2027",
                    HocKyXet=1,
                    NgayLap=date.today().isoformat(),
                    MaHVList=candidate["MaHV"],
                ),
            )
        )["list_id"]
        # Global review must still reject a member from another unit.
        with connect() as connection:
            connection.cursor().execute(
                "INSERT CT_DSNGUON(DsNguonId,MaHV) VALUES(?,?)", identity, "202301201"
            )
            connection.commit()
        assert (
            post(
                pct, "/api/actions/1.3", dict(DsNguonId=identity, KetQua="Thông qua")
            ).status_code
            == 403
        )
        with connect() as connection:
            connection.cursor().execute(
                "DELETE CT_DSNGUON WHERE DsNguonId=? AND MaHV=?", identity, "202301201"
            )
            connection.commit()
        ok(post(pct, "/api/actions/1.3", dict(DsNguonId=identity, KetQua="Thông qua")))
        source = next(
            x for x in ok(pct.get("/api/source-lists")) if x["Id"] == identity
        )
        assert source["TrangThaiDuyet"] == 3 and source["DonVi"] == candidate["DonVi"]
    plan = ok(
        post(
            tc,
            "/api/plans",
            dict(
                TenKeHoach="Chỉ tiêu Tiểu đoàn 4",
                NamHoc="2027-2028",
                DonVi="Đại đội 459, Tiểu đoàn 4",
                ChiTieuNguon=8,
            ),
        )
    )["id"]
    ok(patch(pct, f"/api/plans/{plan}/approve"))
    assert (
        next(x for x in ok(pct.get("/api/plans")) if x["Id"] == plan)["TrangThaiDuyet"]
        == 3
    )


def test_legacy_roles_migrate_without_losing_history_or_restoring_revoked_rights(
    clients,
):
    from app.config import ROOT
    from app.repositories.database import run_script
    from app.services.security import password_hash

    connection = connect()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "INSERT NHOMNGUOIDUNG VALUES(N'chiuy',N'Chi ủy'),(N'hocvien',N'Học viên')"
        )
        identity = cursor.execute(
            "SELECT Id FROM NGUOIDUNG WHERE TenDangNhap=N'pct1'"
        ).fetchval()
        cursor.execute("DELETE PHANQUYEN WHERE MaNhom=N'pct'")
        cursor.execute("INSERT PHANQUYEN VALUES(N'chiuy',N'STEP:1.3')")
        cursor.execute(
            "UPDATE NGUOIDUNG SET MaNhom=N'chiuy',TenDangNhap=N'chiuy1',PhamViDonVi=N'Đại đội 159, Tiểu đoàn 1' WHERE Id=?",
            identity,
        )
        cursor.execute(
            "INSERT NGUOIDUNG(TenDangNhap,MatKhauHash,MaNhom,HoTen,MaHV) VALUES(N'hocvien-old',?,N'hocvien',N'Nguyễn Văn An',N'202301201')",
            password_hash("Demo@12345"),
        )
        student_id = cursor.execute(
            "SELECT Id FROM NGUOIDUNG WHERE TenDangNhap=N'hocvien-old'"
        ).fetchval()
        cursor.execute(
            "INSERT PHIENDANGNHAP(TokenHash,NguoiDungId,CsrfToken,HetHan) VALUES(?,?,?,DATEADD(day,1,SYSUTCDATETIME()))",
            "a" * 64,
            student_id,
            "b" * 64,
        )
        counts = tuple(
            cursor.execute(
                "SELECT (SELECT COUNT(*) FROM HOCVIEN),(SELECT COUNT(*) FROM NHATKYTHAOTAC),(SELECT COUNT(*) FROM YEUCAUDIEUCHINH)"
            ).fetchone()
        )
        run_script(cursor, ROOT / "db/staff_roles.sql")
        assert tuple(
            cursor.execute(
                "SELECT MaNhom,PhamViDonVi FROM NGUOIDUNG WHERE Id=?", identity
            ).fetchone()
        ) == ("pct", None)
        assert (
            cursor.execute(
                "SELECT TenDangNhap FROM NGUOIDUNG WHERE Id=?", identity
            ).fetchval()
            == "pct1"
        )
        assert (
            cursor.execute(
                "SELECT HoatDong FROM NGUOIDUNG WHERE Id=?", student_id
            ).fetchval()
            == 0
        )
        assert not cursor.execute(
            "SELECT 1 FROM PHIENDANGNHAP WHERE NguoiDungId=?", student_id
        ).fetchone()
        assert (
            tuple(
                cursor.execute(
                    "SELECT (SELECT COUNT(*) FROM HOCVIEN),(SELECT COUNT(*) FROM NHATKYTHAOTAC),(SELECT COUNT(*) FROM YEUCAUDIEUCHINH)"
                ).fetchone()
            )
            == counts
        )
        cursor.execute("DELETE PHANQUYEN WHERE MaNhom=N'pct'")
        run_script(cursor, ROOT / "db/staff_roles.sql")
        assert not cursor.execute(
            "SELECT 1 FROM PHANQUYEN WHERE MaNhom=N'pct'"
        ).fetchone()
    finally:
        connection.rollback()
        connection.close()


def test_retired_student_login_session_and_reactivation_are_blocked(clients):
    from app.services.security import password_hash, token_hash

    with connect() as connection:
        cursor = connection.cursor()
        cursor.execute("INSERT NHOMNGUOIDUNG VALUES(N'hocvien',N'Học viên')")
        cursor.execute(
            "INSERT NGUOIDUNG(TenDangNhap,MatKhauHash,MaNhom,HoTen,MaHV) VALUES(N'hocvien-old',?,N'hocvien',N'Nguyễn Văn An',N'202301201')",
            password_hash("Demo@12345"),
        )
        identity = cursor.execute(
            "SELECT Id FROM NGUOIDUNG WHERE TenDangNhap=N'hocvien-old'"
        ).fetchval()
        cursor.execute(
            "INSERT PHIENDANGNHAP(TokenHash,NguoiDungId,CsrfToken,HetHan) VALUES(?,?,?,DATEADD(day,1,SYSUTCDATETIME()))",
            token_hash("retired-session"),
            identity,
            "c" * 64,
        )
        connection.commit()
    try:
        client = TestClient(app)
        try:
            assert (
                client.post(
                    "/api/login",
                    json=dict(username="hocvien-old", password="Demo@12345"),
                ).status_code
                == 401
            )
            client.cookies.set("httt_session", "retired-session")
            assert client.get("/api/students").status_code == 401
        finally:
            client.close()
        assert (
            patch(
                clients["quantri"], f"/api/users/{identity}/active", dict(active=True)
            ).status_code
            == 400
        )
    finally:
        with connect() as connection:
            cursor = connection.cursor()
            cursor.execute("DELETE PHIENDANGNHAP WHERE NguoiDungId=?", identity)
            cursor.execute("UPDATE NGUOIDUNG SET HoatDong=0 WHERE Id=?", identity)
            connection.commit()
