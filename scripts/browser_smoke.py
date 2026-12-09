from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
BASE = "http://127.0.0.1:8000"


def login(page, username):
    page.goto(BASE)
    page.locator("[name=username]").fill(username)
    page.locator("[name=password]").fill("Demo@12345")
    page.get_by_role("button", name="Đăng nhập", exact=True).click()
    page.get_by_role("heading", name="Đăng nhập - Tài khoản", exact=True).wait_for()


def find_student(page, code):
    page.locator(".nav-link[data-page=students]").click()
    form = page.locator("#student-search-form")
    form.locator("[name=search]").fill(code)
    form.locator("button[type=submit], button:not([type])").click()
    page.locator("#content tr").filter(has_text=code).wait_for()


def check_roster_filters(page):
    page.locator(".nav-link[data-page=students]").click()
    page.locator("[data-paged=students]").wait_for()
    total = len(page.request.get(BASE + "/api/students").json())
    assert f"/ {total} học viên" in page.locator(".pagination").inner_text()
    assert page.locator("tbody tr[data-table-row]").count() == 25
    roster = page.request.get(BASE + "/api/students").json()
    codes = sorted(x["MaHV"] for x in roster)
    page.get_by_role("button", name="Sắp xếp theo Mã học viên", exact=True).click()
    assert page.locator("tbody tr[data-table-row] td").first.inner_text() == codes[0]
    page.locator('[data-action="page:students:2"]').click()
    assert page.locator("tbody tr[data-table-row] td").first.inner_text() == codes[25]
    page.get_by_role("button", name="Sắp xếp theo Mã học viên", exact=True).click()
    assert page.locator("tbody tr[data-table-row] td").first.inner_text() == codes[-1]
    form = page.locator("#student-search-form")
    form.locator("[name=cohort]").select_option("K61")
    form.get_by_role("button", name="Tìm kiếm", exact=True).click()
    page.wait_for_function(
        "state.cache.students.length===200&&state.cache.students.every(x=>x.KhoaHoc==='K61')"
    )
    assert "/ 200 học viên" in page.locator(".pagination").inner_text()
    form.locator("[name=cohort]").select_option("")
    form.locator("[name=search]").fill(codes[-1])
    form.get_by_role("button", name="Tìm kiếm", exact=True).click()
    page.wait_for_function("state.cache.students.length===1")
    assert codes[-1] in page.locator("tbody").inner_text()
    form.locator("[name=search]").fill("")
    form.get_by_role("button", name="Tìm kiếm", exact=True).click()
    page.wait_for_function("n=>state.cache.students.length===n", arg=total)


def check_years_follow_selected_student(browser):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    try:
        login(page, "canboh3")
        page.locator(".nav-link[data-page=sources]").click()
        page.locator('[data-action="step:1.1"]').click()
        form = page.locator("#modal-form")
        form.wait_for()
        students = form.locator("[name=MaHV]")
        codes = students.locator("option").evaluate_all(
            "(xs)=>xs.map(x=>x.value).filter(Boolean)"
        )
        years = form.locator("[name=NamHoc]")
        assert years.is_disabled()
        students.select_option(next(code for code in codes if code.startswith("2022")))
        assert years.locator("option").evaluate_all(
            "(xs)=>xs.map(x=>x.value).filter(Boolean)"
        ) == ["2022-2023", "2023-2024", "2024-2025", "2025-2026"]
        students.select_option(next(code for code in codes if code.startswith("2025")))
        assert years.locator("option").evaluate_all(
            "(xs)=>xs.map(x=>x.value).filter(Boolean)"
        ) == ["2025-2026"]
        page.keyboard.press("Escape")

        def fake_meta(route):
            response = route.fetch()
            data = response.json()
            data["current_period"] = {"NamHoc": "2026-2027", "HocKy": 2}
            data["completed_period"] = {"NamHoc": "2026-2027", "HocKy": 1}
            route.fulfill(response=response, json=data)

        page.route("**/api/meta", fake_meta)
        page.locator('[data-action="step:1.1"]').click()
        form = page.locator("#modal-form")
        form.locator("[name=MaHV]").select_option(
            next(code for code in codes if code.startswith("2025"))
        )
        form.locator("[name=NamHoc]").select_option("2026-2027")
        assert form.locator("[name=HocKy] option").evaluate_all(
            "(xs)=>xs.map(x=>x.value).filter(Boolean)"
        ) == ["1"]
        form.locator("[name=NamHoc]").select_option("2025-2026")
        assert form.locator("[name=HocKy] option").evaluate_all(
            "(xs)=>xs.map(x=>x.value).filter(Boolean)"
        ) == ["1", "2"]
        page.keyboard.press("Escape")
    finally:
        page.close()


def check_picker(page, output):
    picker = page.locator(".student-picker")
    first = picker.locator(".student-option").first
    box = first.locator("input").bounding_box()
    text = first.locator("span").bounding_box()
    assert box["width"] == 18 and 0 < text["x"] - (box["x"] + box["width"]) <= 16
    assert first.bounding_box()["height"] < 90
    count = picker.locator("input[type=checkbox]:checked").count()
    assert f"{count} đã chọn" in picker.inner_text()
    code = first.locator("input").input_value()
    picker.locator("[data-picker-search]").fill(code)
    assert picker.locator(".student-option:visible").count() == 1
    picker.locator('[data-action="picker:clear"]').click()
    assert picker.locator("input[type=checkbox]:checked").count() == 0
    picker.locator('[data-action="picker:select"]').click()
    assert picker.locator("input[type=checkbox]:checked").count() == 1
    picker.locator("[data-picker-search]").fill("")
    for width, height in ((1440, 900), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        assert picker.evaluate("(x)=>x.scrollWidth<=x.clientWidth+1")
        page.screenshot(path=str(output / f"picker-{width}.png"))
    page.set_viewport_size({"width": 1440, "height": 900})


def check_single_student(page):
    code = "202399943"
    assert not page.request.get(BASE + "/api/students?q=" + code).json()
    csrf = page.request.get(BASE + "/api/me").json()["csrf"]
    try:
        page.locator(".nav-link[data-page=students]").click()
        page.locator('[data-action="student:new"]').click()
        form = page.locator("#modal-form")
        form.locator("[name=MaHV]").fill(code)
        form.locator("[name=HoTen]").fill("Nguyễn Minh Phúc")
        form.locator("[name=NgaySinh]").fill("2004-05-20")
        assert form.locator("select[name=Lop]").is_visible()
        assert form.locator("[name=Lop] option").evaluate_all(
            "(xs)=>xs.map(x=>x.value).filter(Boolean)"
        ) == ["CNTT1", "CNTT2", "CNTT3"]
        form.locator("[name=Lop]").select_option("CNTT3")
        form.locator("[name=KhoaHoc]").select_option("K59")
        form.get_by_role("button", name="Lưu", exact=True).click()
        form.wait_for(state="detached")
        find_student(page, code)
        page.locator(f'[data-action="student:{code}"]').click()
        page.get_by_role(
            "dialog", name="Sửa thông tin của Nguyễn Minh Phúc", exact=True
        ).wait_for()
        assert page.locator("#modal-form [name=MaHV]").count() == 0
        page.locator("#modal-form [name=Lop]").select_option("CNTT2")
        page.locator("#modal-form button[type=submit]").click()
        page.locator("#modal-form").wait_for(state="detached")
        row = page.locator("tr").filter(has_text=code)
        assert "CNTT2" in row.inner_text()
        messages = []

        def accept(dialog):
            messages.append(dialog.message)
            dialog.accept()

        page.once("dialog", accept)
        page.locator(f'[data-action="delete:students:{code}"]').click()
        page.locator(f'[data-action="student:{code}"]').wait_for(state="detached")
        assert code in messages[0] and "Nguyễn Minh Phúc" in messages[0]
    finally:
        remaining = page.request.get(BASE + "/api/students?q=" + code).json()
        if remaining:
            assert (
                remaining[0]["MaHV"] == code
                and remaining[0]["HoTen"] == "Nguyễn Minh Phúc"
            )
            response = page.request.delete(
                BASE + "/api/students/" + code, headers={"X-CSRF-Token": csrf}
            )
            assert response.status == 200, response.text()


def check_approval(page, playwright):
    api = playwright.request.new_context(base_url=BASE)
    identity = None
    try:
        csrf = api.post(
            "/api/login", data=dict(username="canbo1", password="Demo@12345")
        ).json()["csrf"]
        year = page.evaluate("queryYear()")
        candidates = api.get("/api/candidates?year=" + year).json()["items"]
        candidate = next(x for x in candidates if x["eligible"] and not x["TrongNguon"])
        result = api.post(
            "/api/actions/1.2",
            data=dict(
                TenDot="Kiểm tra giao diện xét nguồn",
                DonVi=candidate["DonVi"],
                NamHoc=year,
                NgayLap=page.evaluate("localToday()"),
                HocKyXet=1,
                MaHVList=candidate["MaHV"],
            ),
            headers={"X-CSRF-Token": csrf},
        )
        assert result.status == 200, result.text()
        identity = result.json()["list_id"]
        page.locator(".nav-link[data-page=sources]").click()
        page.locator('[data-action="source-tab:lists"]').click()
        page.locator(f'[data-action="approve-source:{identity}"]').click()
        form = page.locator("#modal-form")
        form.get_by_text(candidate["HoTen"], exact=True).wait_for(state="visible")
        assert (
            page.get_by_role("dialog")
            .get_by_text("Kiểm tra giao diện xét nguồn", exact=True)
            .is_visible()
        )
        form.locator("[name=KetQua]").select_option("Yêu cầu điều chỉnh")
        assert form.locator("[name=YKien]").evaluate("(x)=>x.required")
        form.get_by_role("button", name="Lưu", exact=True).click()
        assert form.locator("[name=YKien]").evaluate("(x)=>!x.validity.valid")
        form.locator("[name=KetQua]").select_option("Thông qua")
        assert not form.locator("[name=YKien]").evaluate("(x)=>x.required")
        page.keyboard.press("Escape")
    finally:
        if identity:
            record = next(
                x for x in api.get("/api/source-lists").json() if x["Id"] == identity
            )
            removed = api.delete(
                f"/api/source-lists/{identity}",
                data=dict(PhienBan=record["PhienBan"]),
                headers={"X-CSRF-Token": csrf},
            )
            assert removed.status == 200, removed.text()
        api.dispose()


def check_revoked_permission(admin, browser):
    headers = {"X-CSRF-Token": admin.request.get(BASE + "/api/me").json()["csrf"]}
    rights = admin.request.get(BASE + "/api/permissions").json()
    original = next(
        x["granted"] for x in rights if x["role"] == "canbo" and x["code"] == "1.1"
    )
    page = browser.new_page()
    try:
        result = admin.request.patch(
            BASE + "/api/permissions/canbo/1.1",
            data=dict(granted=False),
            headers=headers,
        )
        assert result.status == 200, result.text()
        login(page, "canbo1")
        page.locator(".nav-link[data-page=sources]").click()
        page.locator("#candidate-table").wait_for()
        assert (
            page.locator(
                '[data-action="step:1.1"], [data-action="import:results"]'
            ).count()
            == 0
        )
        assert page.locator("[data-action=propose]").is_visible()
        find_student(page, "202301201")
        page.locator('[data-action="results:202301201"]').click()
        page.get_by_role("dialog").wait_for()
        assert (
            page.get_by_role("dialog")
            .locator(
                '[data-action^="result:"], [data-action^="delete:results:"], [data-action^="step:1.1:"]'
            )
            .count()
            == 0
        )
    finally:
        result = admin.request.patch(
            BASE + "/api/permissions/canbo/1.1",
            data=dict(granted=original),
            headers=headers,
        )
        assert result.status == 200, result.text()
        page.close()


def run():
    output = ROOT / "data" / "qa"
    output.mkdir(parents=True, exist_ok=True)
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=str(EDGE))
        for username in (
            "canbo1",
            "chiuy1",
            "tochuc1",
            "hocvien1",
            "admin",
            "kiemtra1",
        ):
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "response", lambda r: errors.append(r.url) if r.status >= 500 else None
            )
            login(page, username)
            names = page.locator(".nav-link").evaluate_all(
                "(xs)=>xs.map(x=>x.dataset.page)"
            )
            assert not set(names) & {
                "members",
                "workflow",
                "cases",
                "collections",
                "alerts",
                "events",
                "plans",
            }
            expected = {
                "admin": {"account", "students", "audit"},
                "hocvien1": {"account", "students", "privacy"},
                "kiemtra1": {"account", "students", "inspections", "audit"},
                "tochuc1": {
                    "account",
                    "students",
                    "sources",
                    "reports",
                    "privacy",
                    "inspections",
                },
            }.get(username, {"account", "students", "sources", "reports", "privacy"})
            assert set(names) == expected
            for name in names:
                page.locator(f".nav-link[data-page={name}]").click()
                page.wait_for_function(
                    "!document.querySelector('#content').textContent.includes('Đang tải dữ liệu')"
                )
                assert "Có lỗi" not in page.locator("#content").inner_text()
            if username == "canbo1":
                check_single_student(page)
                page.locator(".nav-link[data-page=students]").click()
                page.locator('[data-action="student:new"]').wait_for(state="visible")
                page.locator('[data-action="import:students"]').wait_for(
                    state="visible"
                )
                find_student(page, "202301213")
                page.locator('[data-action="results:202301213"]').click()
                ngoc = page.get_by_role(
                    "dialog", name="Kết quả học tập · Nguyễn Thị Ngọc Anh", exact=True
                )
                ngoc.locator('[data-action="step:1.1:202301213"]').click()
                page.get_by_role(
                    "dialog",
                    name="Cập nhật kết quả học tập, rèn luyện của Nguyễn Thị Ngọc Anh",
                    exact=True,
                ).wait_for()
                assert (
                    page.locator("#modal-form [name=MaHV]").input_value() == "202301213"
                )
                assert page.locator("#modal-form select[name=MaHV]").count() == 0
                assert page.locator("#modal-form [name=MaHV]").is_hidden()
                year_select = page.locator("#modal-form select[name=NamHoc]")
                assert year_select.locator("option").evaluate_all(
                    "(xs)=>xs.map(x=>x.value).filter(Boolean)"
                ) == ["2023-2024", "2024-2025", "2025-2026"]
                assert year_select.input_value() == "2025-2026"
                point = page.locator("#modal-form [name=DiemTB]")
                assert point.get_attribute("max") == "4"
                assert (
                    point.locator("..")
                    .inner_text()
                    .startswith("Kết quả học tập (thang 4)")
                )
                review = page.locator("#modal-form [name=DiemChiHuy]")
                assert (
                    review.locator("..")
                    .inner_text()
                    .startswith("Đánh giá 508 (thang 10)")
                )
                assert review.get_attribute("max") == "10"
                review.fill("7.75")
                assert review.evaluate("(x)=>x.validity.valid")
                review.fill("10.01")
                assert not review.evaluate("(x)=>x.validity.valid")
                point.fill("4.01")
                assert not point.evaluate("(x)=>x.validity.valid")
                assert page.locator("#modal-form [name=XepLoaiHT]").count() == 0
                page.get_by_role("button", name="Hủy", exact=True).click()
                messages = []

                def cancel(dialog):
                    messages.append(dialog.message)
                    dialog.dismiss()

                page.once("dialog", cancel)
                ngoc.locator('[data-action^="delete:results:"]').first.click()
                assert "Nguyễn Thị Ngọc Anh" in messages[0]
                ngoc.get_by_role("button", name="Đóng", exact=True).click()
                find_student(page, "202301201")
                page.locator('[data-action="results:202301201"]').click()
                results = page.get_by_role(
                    "dialog", name="Kết quả học tập · Nguyễn Minh Quân", exact=True
                )
                results.wait_for()
                assert page.locator("#result-panel").count() == 0
                search = results.get_by_role(
                    "textbox", name="Tìm trong bảng", exact=True
                )
                search.fill("không có kết quả này")
                assert results.get_by_text(
                    "Không có dòng phù hợp.", exact=True
                ).is_visible()
                search.fill("")
                results.locator('[data-action^="result:"]').first.click()
                page.wait_for_function(
                    "document.querySelectorAll('dialog[open]').length===2"
                )
                assert (
                    page.locator(
                        "#modal-form select[name=MaHV], #modal-form select[name=HocKy]"
                    ).count()
                    == 0
                )
                assert page.locator("#modal-form [name=NamHoc]").is_hidden()
                page.locator("#modal-form button[type=submit]").click()
                page.locator("#modal-form").wait_for(state="detached")
                assert results.is_visible()
                results.get_by_role("button", name="Đóng", exact=True).click()
                page.wait_for_function(
                    "document.querySelectorAll('dialog[open]').length===0"
                )
                page.wait_for_function(
                    "document.activeElement?.dataset.action==='results:202301201'"
                )
                page.locator(".nav-link[data-page=sources]").click()
                page.get_by_role(
                    "heading", name="Nguồn phát triển Đảng", exact=True
                ).wait_for()
                page.locator(
                    '#candidate-table [data-action^="candidate-detail:"]'
                ).first.click()
                candidate = page.locator("dialog[open]")
                assert candidate.get_by_text("Đánh giá", exact=True).is_visible()
                assert candidate.get_by_text(
                    "Số kỳ có kết quả", exact=True
                ).is_visible()
                assert candidate.locator("tbody tr[data-table-row]").count() == 3
                page.keyboard.press("Escape")
                page.wait_for_function(
                    "!document.body.classList.contains('has-dialog')"
                )
                page.locator('[data-action="source-tab:lists"]').click()
                assert page.locator("#source-review").is_hidden()
                page.locator('[data-action="source-detail:1"]').click()
                assert (
                    page.locator("dialog[open]")
                    .get_by_text("Nguyễn Minh Quân", exact=True)
                    .is_visible()
                )
                page.locator("dialog[open]").get_by_role(
                    "button", name="Đóng", exact=True
                ).click()
                page.locator('[data-action="source-tab:review"]').click()
                page.locator('[data-action="filter:eligible"]').click()
                page.locator("[data-candidate]").first.check()
                selected = page.locator("[data-candidate]:checked").input_value()
                page.locator('[data-action="filter:all"]').click()
                page.locator('[data-action="filter:eligible"]').click()
                assert page.locator(
                    f'[data-candidate][value="{selected}"]'
                ).is_checked()
                page.locator("[data-action=propose]").click()
                assert page.locator(
                    f'#modal-form [name=MaHVList][value="{selected}"]'
                ).is_checked()
                assert page.locator("#modal-form textarea[name=MaHVList]").count() == 0
                assert page.locator("#modal-form [name=NamHoc]").is_hidden()
                assert page.locator("#modal-form [name=HocKyXet]").is_hidden()
                check_picker(page, output)
                page.get_by_role("button", name="Hủy", exact=True).click()
                page.locator('[data-action="import:results"]').click()
                with page.expect_download() as download:
                    page.locator('[data-action="csv-template:results"]').click()
                assert "DiemChiHuy" in Path(download.value.path()).read_text(
                    encoding="utf-8-sig"
                )
                page.get_by_role("button", name="Hủy", exact=True).click()
                page.screenshot(
                    path=str(output / "source-decisions.png"), full_page=True
                )
                invalid_csv = output / "invalid-results.csv"
                invalid_csv.write_text(
                    "MaHV,NamHoc,HocKy,DiemTB,XepLoaiRL\n202301213,2025-2026,1,4.5,Tốt\n",
                    encoding="utf-8-sig",
                )
                page.locator('[data-action="import:results"]').click()
                page.locator("#modal-form [name=csv]").set_input_files(invalid_csv)
                page.locator("#modal-form button[type=submit]").click()
                invalid = page.get_by_role(
                    "dialog", name="Các dòng CSV chưa được lưu", exact=True
                )
                invalid.wait_for()
                assert (
                    "202301213" in invalid.inner_text()
                    and "từ 0 đến 4" in invalid.inner_text()
                )
                page.keyboard.press("Escape")
                pending = page.evaluate("""() => {
                    const members=new Set(state.cache.sources.filter(x=>x.TrangThaiDuyet===3).flatMap(x=>(x.MaHVList||'').split(',')));
                    return [...members].filter(code=>!state.cache.certificates.some(x=>x.MaHV===code));
                }""")
                page.locator('[data-action="step:1.4"]').click()
                if pending:
                    page.locator("#modal-form [name=MaHV]").wait_for()
                    choices = page.locator(
                        "#modal-form [name=MaHV] option"
                    ).evaluate_all("(xs)=>xs.map(x=>x.value).filter(Boolean)")
                    assert set(choices) == set(pending)
                    page.keyboard.press("Escape")
                else:
                    page.wait_for_function(
                        "document.querySelector('#toast').textContent.includes('Không có học viên trong nguồn chờ ghi nhận bồi dưỡng')"
                    )
                    assert page.locator("#modal-form").count() == 0
                page.set_viewport_size({"width": 390, "height": 844})
                page.screenshot(path=str(output / "source-mobile.png"), full_page=True)
                page.locator(
                    '#candidate-table [data-action^="candidate-detail:"]'
                ).first.click()
                box = page.locator("dialog[open]").bounding_box()
                assert (
                    box["x"] >= 0
                    and box["x"] + box["width"] <= 391
                    and box["y"] >= 0
                    and box["y"] + box["height"] <= 845
                )
                page.screenshot(path=str(output / "detail-mobile.png"))
                page.keyboard.press("Escape")
            if username == "canbo1":
                page.set_viewport_size({"width": 1440, "height": 900})
                page.locator(".nav-link[data-page=privacy]").click()
                page.locator("[data-action=correction]").click()
                form = page.locator("#modal-form")
                form.locator("[name=MaHV]").select_option("202301201")
                form.locator("[name=target]").select_option("student:202301201:HoTen")
                assert form.get_by_text(
                    "Hiện tại: Nguyễn Minh Quân", exact=True
                ).is_visible()
                assert (
                    form.locator(
                        "[name=BangDuLieu], [name=KhoaBanGhi], [name=TruongDuLieu]"
                    ).count()
                    == 0
                )
                form.locator("[name=target]").select_option("student:202301201:Lop")
                assert form.locator("select[name=NoiDungDeNghi]").is_visible()
                assert form.locator("[name=NoiDungDeNghi] option").evaluate_all(
                    "(xs)=>xs.map(x=>x.value).filter(Boolean)"
                ) == ["CNTT1", "CNTT2", "CNTT3"]
                form.locator("[name=target]").select_option(
                    "student:202301201:NgaySinh"
                )
                assert (
                    form.locator("[name=NoiDungDeNghi]").get_attribute("type") == "date"
                )
                page.keyboard.press("Escape")
            if username == "chiuy1":
                assert page.locator("#user-role").inner_text() == "Chi ủy"
                page.locator(".nav-link[data-page=students]").click()
                page.locator("[data-paged=students]").wait_for()
                assert (
                    page.locator(
                        '[data-action^="student:"], [data-action^="delete:students:"]'
                    ).count()
                    == 0
                )
                assert page.locator("[name=unit] option").count() == 2
                check_approval(page, p)
            if username == "tochuc1":
                check_roster_filters(page)
                page.locator(".nav-link[data-page=sources]").click()
                page.locator('[data-action="source-tab:settings"]').click()
                page.locator('[data-action="plan:new"]').click()
                choices = page.locator("#modal-form select[name=DonVi]")
                assert "Hệ 3" in choices.inner_text()
                page.keyboard.press("Escape")
            if username == "admin":
                page.locator(".nav-link[data-page=account]").click()
                page.locator('[data-action="academic-period"]').click()
                period_form = page.locator("#modal-form")
                assert period_form.locator("[name=KyHoc] option").evaluate_all(
                    "(xs)=>xs.map(x=>x.value).filter(Boolean)"
                ) == ["2026-2027:1", "2026-2027:2"]
                assert period_form.locator("input[type=date]").count() == 0
                page.keyboard.press("Escape")
                page.locator(".nav-link[data-page=account]").click()
                page.locator('[data-action="user:new"]').click()
                form = page.locator("#modal-form")
                form.locator("[name=PhamViDonVi]").wait_for(state="visible")
                assert form.locator("[name=MaHV]").is_hidden()
                assert form.locator("[name=MaNhom] option").evaluate_all(
                    "(xs)=>xs.map(x=>x.value).filter(Boolean)"
                ) == ["canbo", "chiuy", "tochuc", "hocvien", "quantri", "kiemtra"]
                form.locator("[name=MaNhom]").select_option("chiuy")
                assert form.locator("[name=PhamViDonVi]").is_visible()
                form.locator("[name=MaNhom]").select_option("hocvien")
                assert form.locator("[name=MaHV]").is_visible()
                assert form.locator("[name=MaHV]").evaluate("(x)=>x.required")
                assert form.locator("[name=PhamViDonVi]").is_hidden()
                form.locator("[name=MaNhom]").select_option("kiemtra")
                assert form.locator("[name=HetHanTaiKhoan]").is_visible()
                assert form.locator("[name=HetHanTaiKhoan]").evaluate("(x)=>x.required")
                assert form.locator("[name=MaHV]").is_hidden()
                page.keyboard.press("Escape")
                page.locator(".nav-link[data-page=students]").click()
                page.locator("[data-paged=students]").wait_for()
                assert (
                    page.locator(
                        '[data-action^="student:"], [data-action^="delete:students:"]'
                    ).count()
                    == 0
                )
                check_revoked_permission(page, browser)
                page.locator(".nav-link[data-page=audit]").click()
                page.get_by_role("heading", name="Nhật ký", exact=True).wait_for()
                page.locator("tr").filter(has_text="admin").get_by_role(
                    "button", name="Nhật ký", exact=True
                ).click()
                page.locator('[data-action^="audit-session:"]').first.click()
                page.wait_for_function(
                    "document.querySelectorAll('dialog[open]').length===2"
                )
                assert "Đăng nhập" in page.locator("dialog[open]").last.inner_text()
                page.screenshot(path=str(output / "sessions.png"), full_page=True)
                page.locator("dialog[open]").last.get_by_role(
                    "button", name="Quay lại", exact=True
                ).click()
                page.wait_for_function(
                    "document.querySelectorAll('dialog[open]').length===1"
                )
                assert page.locator(
                    '[data-action^="audit-session:"]'
                ).first.is_visible()
                page.keyboard.press("Escape")
                page.wait_for_function(
                    "document.querySelectorAll('dialog[open]').length===0"
                )
            if username == "hocvien1":
                page.locator(".nav-link[data-page=students]").click()
                page.get_by_role(
                    "heading", name="Thông tin của tôi", exact=True
                ).wait_for()
                page.get_by_role(
                    "heading", name="Tiến trình hồ sơ", exact=True
                ).wait_for()
                assert len(page.request.get(BASE + "/api/students").json()) == 1
                assert (
                    page.locator(
                        '[data-action^="student:"], [data-action^="delete:students:"]'
                    ).count()
                    == 0
                )
                page.locator('[data-action="results:202301201"]').click()
                page.get_by_role("dialog").wait_for()
                assert (
                    page.locator(
                        '[data-action^="result:"], [data-action^="delete:results:"], [data-action^="step:1.1"]'
                    ).count()
                    == 0
                )
                page.keyboard.press("Escape")
                page.get_by_role(
                    "button", name="Gửi yêu cầu điều chỉnh", exact=True
                ).click()
                form = page.locator("#modal-form")
                assert form.locator("select[name=MaHV]").count() == 0
                assert form.locator("[name=MaHV]").input_value() == "202301201"
                form.locator("[name=target]").select_option("student:202301201:Lop")
                assert form.locator("select[name=NoiDungDeNghi]").is_visible()
                page.keyboard.press("Escape")
            if username == "kiemtra1":
                page.locator(".nav-link[data-page=inspections]").click()
                page.locator('[data-action^="inspection:"]').first.wait_for()
                sources = page.request.get(BASE + "/api/source-lists").json()
                assert sources and all(x["TrangThaiDuyet"] == 3 for x in sources)
                page.locator('[data-action^="inspection:"]').first.click()
                form = page.locator("#modal-form")
                assert form.locator("[name=DsNguonId]").is_hidden()
                assert form.locator("select[name=DsNguonId]").count() == 0
                form.locator("[name=KetQua]").select_option("Khớp dữ liệu")
                form.get_by_role("button", name="Lưu", exact=True).click()
                assert form.locator("[name=NoiDung]").evaluate("(x)=>!x.validity.valid")
                assert (
                    form.locator("[name=NoiDung]").get_attribute("maxlength") == "1000"
                )
                page.keyboard.press("Escape")
                page.locator(".nav-link[data-page=audit]").click()
                page.locator("tr").filter(has_text="admin").get_by_role(
                    "button", name="Nhật ký", exact=True
                ).click()
                page.locator('[data-action^="audit-session:"]').first.click()
                page.wait_for_function(
                    "document.querySelectorAll('dialog[open]').length===2"
                )
                page.keyboard.press("Escape")
                page.keyboard.press("Escape")
            print(f"Browser role passed: {username}", flush=True)
            page.close()
        check_years_follow_selected_student(browser)
        assert not errors, errors
        browser.close()
    print("Six-role browser checks passed")


if __name__ == "__main__":
    run()
