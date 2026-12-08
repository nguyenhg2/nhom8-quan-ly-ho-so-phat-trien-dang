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
                page.locator(".nav-link[data-page=sources]").click()
                page.get_by_role(
                    "heading", name="Nguồn phát triển Đảng", exact=True
                ).wait_for()
                page.locator('[data-action="filter:eligible"]').click()
                page.locator("[data-candidate]").first.check()
                selected = page.locator("[data-candidate]:checked").input_value()
                page.locator("[data-action=propose]").click()
                assert (
                    page.locator("#modal-form [name=MaHVList]").input_value()
                    == selected
                )
                page.get_by_role("button", name="Hủy", exact=True).click()
                page.screenshot(
                    path=str(output / "source-decisions.png"), full_page=True
                )
                page.set_viewport_size({"width": 390, "height": 844})
                page.screenshot(path=str(output / "source-mobile.png"), full_page=True)
            if username == "admin":
                page.locator(".nav-link[data-page=audit]").click()
                page.get_by_role("heading", name="Nhật ký", exact=True).wait_for()
                page.locator("tr").filter(has_text="admin").get_by_role(
                    "button", name="Nhật ký", exact=True
                ).click()
                page.locator('[data-action^="audit-session:"]').first.click()
                page.locator("#audit-entry-panel tbody tr").first.wait_for()
                assert "LOGIN" in page.locator("#audit-entry-panel").inner_text()
                page.screenshot(path=str(output / "sessions.png"), full_page=True)
            page.close()
        assert not errors, errors
        browser.close()
    print("Six-module browser checks passed")


if __name__ == "__main__":
    run()
