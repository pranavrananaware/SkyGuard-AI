"""Record genuine 1920x1080 Playwright screen capture of SkyGuard AI for Demo 02."""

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

        # Scene 1 (0-5s): Dashboard
        page.goto(BASE_URL, wait_until="networkidle")
        page.evaluate(CURSOR_JS)
        page.mouse.move(960, 400, steps=20)
        time.sleep(4.2)

        # Scene 2 (5-14s): Facility Zones (configured security rules & zones)
        nav_zones = page.locator('[data-testid="stSidebar"]').get_by_text("Facility Zones", exact=False).first
        move_and_click(page, nav_zones, pause=0.5)
        page.wait_for_load_state("networkidle")
        page.evaluate(CURSOR_JS)
        page.mouse.move(700, 420, steps=25)
        time.sleep(8.0)

        # Scene 3 (14-21s): Analyze Video -> Evidence tab (VLM descriptions + frames)
        nav_analyze = page.locator('[data-testid="stSidebar"]').get_by_text("Analyze Video", exact=False).first
        move_and_click(page, nav_analyze, pause=0.4)
        page.wait_for_load_state("networkidle")
        page.evaluate(CURSOR_JS)
        evidence_tab = page.get_by_role("tab", name="Evidence").first
        evidence_tab.scroll_into_view_if_needed()
        move_and_click(page, evidence_tab, pause=0.4)
        page.mouse.wheel(0, 260)
        time.sleep(5.5)

        # Scene 4 & 5 (21-35s): Security Activity (severity, timestamps, descriptions, evidence)
        nav_sec = page.locator('[data-testid="stSidebar"]').get_by_text("Security Activity", exact=False).first
        move_and_click(page, nav_sec, pause=0.5)
        page.wait_for_load_state("networkidle")
        page.evaluate(CURSOR_JS)
        page.mouse.move(650, 450, steps=25)
        time.sleep(7.0)
        page.mouse.wheel(0, 260)
        time.sleep(6.0)

        # Scene 6, 7, 8, 9 (35-62s): AI Security Analyst + question + follow-up
        nav_ai = page.locator('[data-testid="stSidebar"]').get_by_text("AI Security Analyst", exact=False).first
        move_and_click(page, nav_ai, pause=0.5)
        page.wait_for_load_state("networkidle")
        page.evaluate(CURSOR_JS)
        time.sleep(2.5)

        chat_input = page.locator('[data-testid="stChatInputTextArea"]').first
        if chat_input.is_visible():
            move_and_click(page, chat_input, pause=0.3)
            chat_input.fill("Summarize the important security incidents in this analyzed video and explain the supporting evidence.")
            chat_input.press("Enter")
            time.sleep(9.0)

            # Follow-up question
            chat_input.fill("Which frames show the highest-severity activity?")
            chat_input.press("Enter")
            time.sleep(9.0)
        else:
            time.sleep(18.0)

        video_path = page.video.path()
        context.close()
        browser.close()
        print("Raw recording saved:", video_path)


if __name__ == "__main__":
    main()
