"""Record genuine 1920x1080 Playwright screen capture of SkyGuard AI for Demo 03."""

from pathlib import Path
import time
from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:8501"
RAW_DIR = Path(r"D:\SkyGuard AI\submission\videos\raw")
RAW_DIR.mkdir(parents=True, exist_ok=True)

CURSOR_JS = """
(() => {
  if (document.getElementById('sg-cursor')) return;
  const el = document.createElement('div');
  el.id = 'sg-cursor';
  el.style.cssText = 'position:fixed;top:0;left:0;width:22px;height:22px;pointer-events:none;z-index:999999;transform:translate(-2px,-2px);transition:transform 0.04s linear;';
  el.innerHTML = `<svg viewBox="0 0 24 24" width="22" height="22" xmlns="http://www.w3.org/2000/svg">
    <path d="M4 2 L4 19 L9 14.5 L13 21 L15.5 19.5 L11.5 13 L18 13 Z" fill="#0f172a" stroke="#ffffff" stroke-width="1.6"/>
  </svg>`;
  document.body.appendChild(el);
  window.addEventListener('mousemove', (e) => {
    el.style.left = e.clientX + 'px';
    el.style.top = e.clientY + 'px';
  });
})();
"""


def move_and_click(page, locator, pause: float = 0.5) -> None:
    box = locator.bounding_box()
    if box:
        tx = box["x"] + box["width"] * 0.5
        ty = box["y"] + box["height"] * 0.5
        page.mouse.move(tx, ty, steps=25)
        time.sleep(pause)
        page.mouse.click(tx, ty)
    else:
        locator.click()


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            record_video_dir=str(RAW_DIR),
            record_video_size={"width": 1920, "height": 1080},
        )
        page = context.new_page()

        # Scene 1 (0-9s): Dashboard -> Search
        page.goto(BASE_URL, wait_until="networkidle")
        page.evaluate(CURSOR_JS)
        page.mouse.move(960, 400, steps=20)
        time.sleep(4.0)
        nav_search = page.locator('[data-testid="stSidebar"]').get_by_text("Search", exact=False).first
        move_and_click(page, nav_search, pause=0.5)
        page.wait_for_load_state("networkidle")
        page.evaluate(CURSOR_JS)
        time.sleep(3.5)

        # Scene 2 & 3 (9-24s): Frame indexing & Search by Person
        person_btn = page.get_by_role("button", name="Person").first
        if person_btn.is_visible():
            move_and_click(page, person_btn, pause=0.5)
            page.wait_for_load_state("networkidle")
            page.evaluate(CURSOR_JS)
        time.sleep(5.0)
        page.mouse.wheel(0, 280)
        page.mouse.move(650, 480, steps=25)
        time.sleep(8.0)

        # Scene 4, 5, 6 (24-43s): Session Analytics & Detection/Tracking Metrics (Overview + Objects)
        nav_analyze = page.locator('[data-testid="stSidebar"]').get_by_text("Analyze Video", exact=False).first
        move_and_click(page, nav_analyze, pause=0.5)
        page.wait_for_load_state("networkidle")
        page.evaluate(CURSOR_JS)
        overview_tab = page.get_by_role("tab", name="Overview").first
        overview_tab.scroll_into_view_if_needed()
        move_and_click(page, overview_tab, pause=0.5)
        time.sleep(6.0)
        objects_tab = page.get_by_role("tab", name="Objects").first
        move_and_click(page, objects_tab, pause=0.5)
        page.mouse.move(500, 340, steps=25)
        time.sleep(10.0)

        # Scene 7 (43-51.5s): Facility Zones
        nav_zones = page.locator('[data-testid="stSidebar"]').get_by_text("Facility Zones", exact=False).first
        move_and_click(page, nav_zones, pause=0.5)
        page.wait_for_load_state("networkidle")
        page.evaluate(CURSOR_JS)
        page.mouse.move(700, 420, steps=25)
        time.sleep(7.5)

        # Scene 8 & 9 (51.5-68s): Architecture diagram will be composited in ffmpeg; hold Settings/Dashboard cleanly
        time.sleep(16.5)

        # Scene 10 (68-76s): Settings (recorded-video prototype)
        nav_settings = page.locator('[data-testid="stSidebar"]').get_by_text("Settings", exact=False).first
        move_and_click(page, nav_settings, pause=0.5)
        page.wait_for_load_state("networkidle")
        page.evaluate(CURSOR_JS)
        time.sleep(7.0)

        # Scene 11 (76-87s): Closing Dashboard
        nav_dash = page.locator('[data-testid="stSidebar"]').get_by_text("Dashboard", exact=False).first
        move_and_click(page, nav_dash, pause=0.5)
        page.wait_for_load_state("networkidle")
        page.evaluate(CURSOR_JS)
        time.sleep(9.0)

        video_path = page.video.path()
        context.close()
        browser.close()
        print("Raw recording saved:", video_path)


if __name__ == "__main__":
    main()
