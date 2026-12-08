"""Run after the local server starts: python scripts/browser_smoke.py."""

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
BASE = "http://127.0.0.1:8000"


def run():
    output = ROOT / "data" / "qa"
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, executable_path=str(EDGE))
        page = browser.new_page(
            viewport={"width": 1440, "height": 900}, device_scale_factor=1
        )
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(BASE, wait_until="networkidle")
        assert page.get_by_role("heading", name="Đăng nhập hệ thống").is_visible()
        page.locator("input[name=username]").fill("canbo1")
        page.locator("input[name=password]").fill("Demo@12345")
        page.get_by_role("button", name="Đăng nhập").click()
        page.get_by_role("heading", name="Tổng quan điều hành").wait_for()
        page.screenshot(path=str(output / "desktop.png"), full_page=True)
        page.locator(".nav-link[data-page=sources]").click()
        page.get_by_role("heading", name="Danh sách nguồn").wait_for()
        source_filter = page.locator(".table-card [data-table-search]").first
        source_filter.fill("không có danh sách này")
        assert page.get_by_text("Không có dòng phù hợp.").is_visible()
        source_filter.fill("")
        page.locator(".table-card [data-table-sort]").first.click()
        print_links = page.locator('a[href^="/api/source-lists/"][href$="/print"]')
        assert print_links.count() > 0
        with page.expect_popup() as popup:
            print_links.first.click()
        printed = popup.value
        printed.get_by_role(
            "heading", name="DANH SÁCH NGUỒN PHÁT TRIỂN ĐẢNG"
        ).wait_for()
        printed.close()
        page.locator(".nav-link[data-page=students]").click()
        page.get_by_role("heading", name="Danh mục học viên").wait_for()
        with page.expect_response(
            lambda response: "/api/students?q=202301201" in response.url
        ):
            page.locator("#student-search").fill("202301201")
        page.wait_for_function(
            "document.querySelectorAll('#students-table tbody tr').length === 1"
        )
        with page.expect_response(
            lambda response: "/api/students?q=202301201&sort=HoTen" in response.url
        ):
            page.locator("#student-sort").select_option("HoTen")
        page.get_by_role("button", name="Nhập học viên CSV").click()
        assert page.locator("#modal-form [name=csv]").is_visible()
        page.locator("#modal-form [name=csv]").set_input_files(
            {
                "name": "students.csv",
                "mimeType": "text/csv",
                "buffer": b"MaHV,HoTen\nx,Invalid student",
            }
        )
        page.get_by_role("button", name="Nhập dữ liệu").click()
        page.locator("#modal-form").wait_for(state="detached")
        assert "Đã lưu 0 học viên; lỗi ở dòng 1" in page.locator("#toast").inner_text()
        page.locator('[data-action="edit-student:202301201"]').click()
        assert page.locator("#modal-form [name=HoTen]").input_value()
        page.get_by_role("button", name="Hủy").click()
        page.locator(".nav-link[data-page=cases]").click()
        page.get_by_role("heading", name="Hồ sơ học viên").wait_for()
        with page.expect_response(
            lambda response: "/api/cases?q=202301201" in response.url
        ):
            page.locator("#case-search").fill("202301201")
        page.wait_for_function(
            "document.querySelectorAll('#case-table tbody tr').length === 1"
        )
        assert page.locator("#case-table tbody tr").count() == 1
        page.get_by_role("button", name="Xem hồ sơ").click()
        page.get_by_role("heading", name="Chi tiết hồ sơ").wait_for()
        assert page.get_by_role("button", name="In hồ sơ").is_visible()
        assert "202301201" in page.locator("#content").inner_text()
        page.locator('[data-action^="edit-result:"]').first.click()
        assert page.locator("#modal-form [name=MaHV]").input_value() == "202301201"
        assert page.locator("#modal-form [name=DiemTB]").input_value()
        page.get_by_role("button", name="Hủy").click()
        page.locator(".nav-link[data-page=workflow]").click()
        page.get_by_role("heading", name="Nghiệp vụ hồ sơ").wait_for()
        page.get_by_role("button", name="Mở").first.click()
        assert page.get_by_role("dialog").is_visible()
        page.get_by_role("button", name="Hủy").click()
        page.locator(".nav-link[data-page=corrections]").click()
        page.get_by_role("heading", name="Yêu cầu điều chỉnh").wait_for()
        page.get_by_role("button", name="Tạo yêu cầu").click()
        assert page.locator("#modal-form [name=KhoaBanGhi]").is_visible()
        assert page.locator("#modal-form [name=NoiDungDeNghi]").is_visible()
        page.get_by_role("button", name="Hủy").click()
        page.locator("#account-button").click()
        page.get_by_role("heading", name="Thao tác xung đột cần xem xét").wait_for()
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(BASE, wait_until="networkidle")
        page.get_by_role("heading", name="Tổng quan điều hành").wait_for()
        page.screenshot(path=str(output / "mobile.png"), full_page=True)
        admin = browser.new_page(viewport={"width": 1440, "height": 900})
        admin.on("pageerror", lambda error: errors.append(str(error)))
        admin.goto(BASE, wait_until="networkidle")
        admin.locator("input[name=username]").fill("admin")
        admin.locator("input[name=password]").fill("Demo@12345")
        admin.get_by_role("button", name="Đăng nhập").click()
        admin.get_by_role("heading", name="Quản trị hệ thống").wait_for()
        admin.get_by_role("heading", name="Phân quyền nghiệp vụ").wait_for()
        admin.get_by_role("heading", name="Sao lưu và phục hồi thử").wait_for()
        admin.locator("#permission-role").select_option("chiuy")
        assert admin.locator('#permission-list input[value="1.3"]').is_visible()
        admin.locator('[data-action="save-permissions"]').click()
        admin.wait_for_function(
            "document.querySelector('#toast').textContent.includes('Đã lưu phân quyền')"
        )
        admin.locator('[data-action^="edit-user:"]').first.click()
        assert admin.locator("#modal-form [name=MaNhom]").is_visible()
        admin.get_by_role("button", name="Hủy").click()
        admin.locator("tr").filter(has_text="admin").locator(
            '[data-action^="audit-user:"]'
        ).first.click()
        admin.locator(
            '#audit-session-panel [data-action^="audit-session:"]'
        ).first.wait_for()
        assert (
            admin.locator('#audit-session-panel [data-action*="legacy"]').count()
            < admin.locator(
                '#audit-session-panel [data-action^="audit-session:"]'
            ).count()
        )
        admin.locator(
            '#audit-session-panel [data-action^="audit-session:"]'
        ).first.click()
        admin.locator("#audit-entry-panel tbody tr").first.wait_for()
        admin.screenshot(path=str(output / "admin.png"), full_page=True)
        admin.locator(".nav-link[data-page=students]").click()
        admin.locator("#student-search").fill("202301201")
        admin.locator('[data-action="edit-student:202301201"]').click()
        assert admin.locator("#modal-form [name=DonVi]").is_visible()
        assert admin.locator("#modal-form [name=NgaySinh]").is_visible()
        assert admin.locator("#modal-form [name=Email]").is_visible()
        admin.get_by_role("button", name="Hủy").click()
        admin.locator(".nav-link[data-page=members]").click()
        admin.get_by_role("heading", name="Danh mục đảng viên").wait_for()
        admin.locator('[data-action="edit-member:DV001"]').click()
        assert admin.locator("#modal-form [name=DonVi]").is_visible()
        assert admin.locator("#modal-form [name=NgayChinhThuc]").is_visible()
        admin.get_by_role("button", name="Hủy").click()
        branch = browser.new_page(viewport={"width": 1440, "height": 900})
        branch.on("pageerror", lambda error: errors.append(str(error)))
        branch.goto(BASE, wait_until="networkidle")
        branch.locator("input[name=username]").fill("chiuy1")
        branch.locator("input[name=password]").fill("Demo@12345")
        branch.get_by_role("button", name="Đăng nhập").click()
        branch.get_by_role("heading", name="Tổng quan điều hành").wait_for()
        branch.locator(".nav-link[data-page=members]").click()
        branch.get_by_role("heading", name="Danh mục đảng viên").wait_for()
        with branch.expect_response(
            lambda response: "/api/members?q=DV001" in response.url
        ):
            branch.locator("#member-search").fill("DV001")
        branch.locator('[data-action="edit-member:DV001"]').click()
        assert branch.locator("#modal-form [name=HoTen]").input_value()
        branch.get_by_role("button", name="Hủy").click()
        branch.locator(".nav-link[data-page=alerts]").click()
        branch.get_by_role("heading", name="Cảnh báo thời hạn").wait_for()
        branch.locator(".nav-link[data-page=collections]").click()
        branch.get_by_role("heading", name="Thu thập bổ sung").wait_for()
        branch.get_by_role("button", name="Lập yêu cầu").click()
        assert branch.locator("#modal-form [name=SoVanBan]").is_visible()
        assert branch.locator("#modal-form [name=BangTruong]").is_visible()
        branch.get_by_role("button", name="Hủy").click()
        organizer = browser.new_page(viewport={"width": 1440, "height": 900})
        organizer.on("pageerror", lambda error: errors.append(str(error)))
        organizer.goto(BASE, wait_until="networkidle")
        organizer.locator("input[name=username]").fill("tochuc1")
        organizer.locator("input[name=password]").fill("Demo@12345")
        organizer.get_by_role("button", name="Đăng nhập").click()
        organizer.get_by_role("heading", name="Tổng quan điều hành").wait_for()
        organizer.locator(".nav-link[data-page=plans]").click()
        organizer.get_by_role("heading", name="Kế hoạch & tiêu chí").wait_for()
        organizer.get_by_role("button", name="Thêm tiêu chí").click()
        assert organizer.locator("#modal-form [name=DiemChiHuyToiThieu]").is_visible()
        organizer.get_by_role("button", name="Hủy").click()
        organizer.get_by_role("button", name="Thêm tiêu chí").click()
        organizer.locator("#modal-form [name=TenDot]").fill("Đợt QA giao diện")
        organizer.locator("#modal-form [name=DiemToiThieu]").fill("7")
        organizer.locator("#modal-form [name=XepLoaiRLToiThieu]").select_option("Khá")
        organizer.locator("#modal-form button[type=submit]").click()
        row = organizer.locator("tr").filter(has_text="Đợt QA giao diện").first
        row.locator('[data-action^="edit-criteria:"]').click()
        organizer.locator("#modal-form [name=DiemToiThieu]").fill("8")
        organizer.locator("#modal-form button[type=submit]").click()
        organizer.once("dialog", lambda dialog: dialog.accept())
        row.locator('[data-action^="delete-criteria:"]').click()
        organizer.locator(".nav-link[data-page=cases]").click()
        organizer.get_by_role("heading", name="Hồ sơ học viên").wait_for()
        organizer.locator("#case-search").fill("202301201")
        organizer.wait_for_function(
            "document.querySelectorAll('#case-table tbody tr').length === 1"
        )
        organizer.get_by_role("button", name="Xem hồ sơ").click()
        organizer.get_by_role("button", name="Ghi nhận không kết nạp").click()
        assert organizer.locator("#modal-form [name=NgayKetThuc]").is_visible()
        assert organizer.locator("#modal-form [name=LyDo]").is_visible()
        organizer.get_by_role("button", name="Hủy").click()
        organizer.locator(".nav-link[data-page=cases]").click()
        organizer.locator("#case-search").fill("202301224")
        organizer.wait_for_function(
            "document.querySelectorAll('#case-table tbody tr').length === 1"
        )
        if organizer.locator('[data-case="202301224"]').count():
            organizer.locator('button[data-case="202301224"]').click()
            organizer.get_by_role("heading", name="Chi tiết hồ sơ").wait_for()
            assert organizer.locator('a[href*="/documents/QUYETDINH/"]').count() == 2
            organizer.screenshot(path=str(output / "demo-case.png"), full_page=True)
        organizer.locator(".nav-link[data-page=events]").click()
        organizer.get_by_role("heading", name="Giám sát hệ thống").wait_for()
        organizer.locator(".nav-link[data-page=reports]").click()
        organizer.get_by_role("heading", name="Báo cáo thống kê").wait_for()
        assert not errors, errors
        browser.close()
    print("Browser smoke OK; screenshots in data/qa")


if __name__ == "__main__":
    run()
