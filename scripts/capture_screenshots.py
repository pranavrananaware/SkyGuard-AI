"""Capture genuine screenshots of all SkyGuard AI pages via Playwright."""

from pathlib import Path
import time
from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:8501"
OUT_DIR = Path(r"D:\SkyGuard AI\docs\screenshots")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def wait_settled(page, sec: float = 2.0) -> None:
    page.wait_for_load_state("networkidle")
    time.sleep(sec)


def click_nav(page, label: str) -> None:
    # Streamlit sidebar radio / button navigation
    sidebar = page.locator('[data-testid="stSidebar"]')
    btn = sidebar.get_by_text(label, exact=False).first
    btn.click()
    wait_settled(page, 2.5)


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        page.goto(BASE_URL, wait_until="networkidle")
        wait_settled(page, 3.0)

        # 1. Dashboard
        page.screenshot(path=str(OUT_DIR / "dashboard.png"), full_page=True)

        # 2. Analyze Video
        click_nav(page, "Analyze Video")
        page.screenshot(path=str(OUT_DIR / "analyze_video.png"), full_page=True)

        # 3. Video Report (Overview, Objects, Timeline, Evidence) on Analyze Video page
        overview_tab = page.get_by_role("tab", name="Overview").first
        overview_tab.scroll_into_view_if_needed()
        overview_tab.click()
        wait_settled(page, 2.0)
        page.screenshot(path=str(OUT_DIR / "video_report.png"), full_page=True)
        page.screenshot(path=str(OUT_DIR / "video_report_overview.png"), full_page=True)

        for tab_name, fname in [
            ("Objects", "video_report_objects.png"),
            ("Timeline", "video_report_timeline.png"),
            ("Evidence", "video_report_evidence.png"),
        ]:
            tab = page.get_by_role("tab", name=tab_name).first
            tab.click()
            wait_settled(page, 2.0)
            page.screenshot(path=str(OUT_DIR / fname), full_page=True)

        # 4. Security Activity
        click_nav(page, "Security Activity")
        page.screenshot(path=str(OUT_DIR / "security_activity.png"), full_page=True)

        # 5. Search (with Person filter active)
        click_nav(page, "Search")
        person_btn = page.get_by_role("button", name="Person").first
        if person_btn.is_visible():
            person_btn.click()
            wait_settled(page, 2.5)
        page.screenshot(path=str(OUT_DIR / "search.png"), full_page=True)

        # 6. Facility Zones
        click_nav(page, "Facility Zones")
        page.screenshot(path=str(OUT_DIR / "facility_zones.png"), full_page=True)

        # 7. AI Security Analyst (with a real question & response)
        click_nav(page, "AI Security Analyst")
        chat_input = page.locator('[data-testid="stChatInputTextArea"]').first
        if chat_input.is_visible():
            chat_input.fill("What security incidents occurred?")
            chat_input.press("Enter")
            # Wait for Gemini response
            time.sleep(10.0)
            wait_settled(page, 2.0)
        page.screenshot(path=str(OUT_DIR / "ai_analyst.png"), full_page=True)

        # 8. Settings
        click_nav(page, "Settings")
        page.screenshot(path=str(OUT_DIR / "settings.png"), full_page=True)

        browser.close()
    print("Screenshots captured successfully.")


if __name__ == "__main__":
    main()
