"""Record genuine 1920x1080 Playwright screen capture of 6585382-uhd_2560_1440_30fps.mp4."""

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

        # Scene 1 (0-11s): Dashboard
        page.goto(BASE_URL, wait_until="networkidle")
        page.evaluate(CURSOR_JS)
        page.mouse.move(960, 420, steps=20)
        time.sleep(9.5)

        # Scene 2 (11-24s): Navigate to Analyze Video & select 6585382-uhd_2560_1440_30fps.mp4
        nav_analyze = page.locator('[data-testid="stSidebar"]').get_by_text("Analyze Video", exact=False).first
        move_and_click(page, nav_analyze, pause=0.5)
        page.wait_for_load_state("networkidle")
        page.evaluate(CURSOR_JS)
        time.sleep(2.0)

        # Select 6585382-uhd_2560_1440_30fps.mp4 in the Analyzed Video selectbox
        selectboxes = page.locator('[data-baseweb="select"]')
        if selectboxes.count() > 0:
            sb = selectboxes.last
            move_and_click(page, sb, pause=0.4)
            time.sleep(0.5)
            opt = page.get_by_text("6585382-uhd_2560_1440_30fps.mp4", exact=False).first
            if opt.is_visible():
                move_and_click(page, opt, pause=0.4)
                page.wait_for_load_state("networkidle")
                time.sleep(1.5)

        # Play any <video> element on the page
        vid = page.locator("video").first
        if vid.is_visible():
            vid.scroll_into_view_if_needed()
            page.evaluate("document.querySelector('video') && document.querySelector('video').play()")
            time.sleep(4.0)
        else:
            time.sleep(4.0)

        # Scene 3 & 4 (24-33s): Video Report -> Overview
        overview_tab = page.get_by_role("tab", name="Overview").first
        overview_tab.scroll_into_view_if_needed()
        move_and_click(page, overview_tab, pause=0.5)
        time.sleep(7.5)

        # Scene 5 & 6 (33-50s): Objects tab (Unique=18, Total detections=117, Untracked=43)
        objects_tab = page.get_by_role("tab", name="Objects").first
        move_and_click(page, objects_tab, pause=0.5)
        time.sleep(5.0)
        page.mouse.move(480, 340, steps=25)
        time.sleep(4.0)
        page.mouse.move(860, 340, steps=25)
        time.sleep(4.0)
        page.mouse.wheel(0, 260)
        time.sleep(3.5)

        # Scene 7 & 8 (50-64s): Evidence tab (6585382 annotated frames, timestamps, Track IDs)
        evidence_tab = page.get_by_role("tab", name="Evidence").first
        evidence_tab.scroll_into_view_if_needed()
        move_and_click(page, evidence_tab, pause=0.5)
        time.sleep(5.0)
        page.mouse.wheel(0, 320)
        page.mouse.move(700, 520, steps=25)
        time.sleep(7.5)

        # Scene 9 (64-71s): Closing view
        nav_dash = page.locator('[data-testid="stSidebar"]').get_by_text("Dashboard", exact=False).first
        move_and_click(page, nav_dash, pause=0.5)
        page.wait_for_load_state("networkidle")
        page.evaluate(CURSOR_JS)
        time.sleep(6.0)

        video_path = page.video.path()
        context.close()
        browser.close()
        print("Raw recording saved:", video_path)


if __name__ == "__main__":
    main()
