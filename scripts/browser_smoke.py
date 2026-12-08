"""Run after the local server starts: python scripts/browser_smoke.py."""

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
BASE = "http://127.0.0.1:8000"


def run():
    output = ROOT / "data" / "qa"
    output.mkdir(parents=True, exist_ok=True)
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=str(EDGE))
        for username in ("canbo1", "chiuy1", "tochuc1", "hocvien1", "admin"):
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "response", lambda r: errors.append(r.url) if r.status >= 500 else None
            )
            page.goto(BASE)
            page.locator("[name=username]").fill(username)
            page.locator("[name=password]").fill("Demo@12345")
            page.get_by_role("button", name="Đăng nhập", exact=True).click()
            page.get_by_role(
                "heading", name="Đăng nhập - Tài khoản", exact=True
            ).wait_for()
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
            for name in names:
                page.locator(f".nav-link[data-page={name}]").click()
                page.wait_for_function(
                    "!document.querySelector('#content').textContent.includes('Đang tải dữ liệu')"
                )
                assert "Có lỗi" not in page.locator("#content").inner_text()
            if username == "canbo1":
                page.locator(".nav-link[data-page=students]").click()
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
                page.keyboard.press("Escape")
                page.wait_for_function(
                    "!document.body.classList.contains('has-dialog')"
                )
                page.locator('[data-action="source-tab:lists"]').click()
                assert page.locator("#source-review").is_hidden()
                page.locator(
                    '#source-lists [data-action^="source-detail:"]'
                ).first.click()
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
            if username == "hocvien1":
                page.locator(".nav-link[data-page=privacy]").click()
                page.locator("[data-action=correction]").click()
                form = page.locator("#modal-form")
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
                form.locator("[name=target]").select_option(
                    "student:202301201:NgaySinh"
                )
                assert (
                    form.locator("[name=NoiDungDeNghi]").get_attribute("type") == "date"
                )
                page.keyboard.press("Escape")
            if username == "admin":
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
            page.close()
        assert not errors, errors
        browser.close()
    print("Six-module browser checks passed")


if __name__ == "__main__":
    run()
