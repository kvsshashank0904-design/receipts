"""Drive the Receipts app in a real browser and record it at 1080p, timed to the voiceover.

Needs: the app running on http://localhost:8501, memory prepared (python -m scripts.prepare_demo),
and video/work/durations.json (video/make_voice.py).

    video\\.venv\\Scripts\\python.exe video\\record_demo.py
Writes video/work/screen.webm and video/work/timeline.json (when each voice line starts).
"""

from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"
URL = "http://localhost:8501"
DUR = json.loads((WORK / "durations.json").read_text(encoding="utf-8"))
GAP = 0.6  # silence after each line

# A visible cursor: recorded browser videos don't show the real mouse pointer.
CURSOR_JS = """
window.addEventListener('DOMContentLoaded', () => {
  const c = document.createElement('div');
  c.id = '__cursor';
  Object.assign(c.style, {position:'fixed', zIndex: 2147483647, width:'22px', height:'22px', borderRadius:'50%',
    background:'rgba(220,38,38,.35)', border:'2px solid rgba(220,38,38,.9)', pointerEvents:'none',
    transform:'translate(-50%,-50%)', left:'-50px', top:'-50px', transition:'width .1s,height .1s'});
  document.body.appendChild(c);
  document.addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
  document.addEventListener('mousedown', () => { c.style.width = c.style.height = '14px'; }, true);
  document.addEventListener('mouseup', () => { c.style.width = c.style.height = '22px'; }, true);
});
"""


class Director:
    def __init__(self, page: Page, t0: float):
        self.page = page
        self.t0 = t0  # when the video recording started
        self.timeline: dict[str, float] = {}

    def now(self) -> float:
        return time.monotonic() - self.t0

    def say(self, seg: str) -> float:
        """Mark that voice line `seg` starts now; return when it ends (absolute)."""
        self.timeline[seg] = round(self.now(), 2)
        return self.timeline[seg] + DUR[seg] + GAP

    def until(self, t_end: float) -> None:
        left = t_end - self.now()
        if left > 0:
            self.page.wait_for_timeout(int(left * 1000))

    def move_click(self, locator, pause: float = 0.35) -> None:
        locator.scroll_into_view_if_needed()
        box = locator.bounding_box()
        self.page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=25)
        self.page.wait_for_timeout(int(pause * 1000))
        locator.click()

    def point_at(self, locator) -> None:
        box = locator.bounding_box()
        if box:
            self.page.mouse.move(box["x"] + min(60, box["width"] / 2), box["y"] + min(20, box["height"] / 2), steps=30)

    def center(self, locator) -> None:
        locator.evaluate("e => e.scrollIntoView({behavior: 'smooth', block: 'center'})")
        self.page.wait_for_timeout(900)

    def scroll_top(self) -> None:
        self.page.evaluate("document.querySelector('section.stMain, [data-testid=\"stMain\"]')?.scrollTo({top: 0, behavior: 'smooth'})")
        self.page.mouse.wheel(0, -3000)
        self.page.wait_for_timeout(900)


def wait_idle(page: Page, timeout: float = 90) -> None:
    """Wait until Streamlit finishes the current run."""
    page.wait_for_timeout(600)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        running = page.locator('[data-testid="stStatusWidget"]').filter(has_text=re.compile("Running|Stop", re.I))
        if running.count() == 0:
            page.wait_for_timeout(400)
            return
        page.wait_for_timeout(300)
    raise TimeoutError("Streamlit stayed busy")


def run_demo(page: Page, d: Director) -> None:
    # ---- clip B: memory OFF
    end = d.say("B1")
    page.wait_for_timeout(2500)
    d.move_click(page.get_by_text("Hindsight memory", exact=True))
    wait_idle(page)
    d.until(end - 3.5)
    d.move_click(page.get_by_role("button", name=re.compile("Analyse with memory OFF")))
    page.get_by_text("Memory-less assistant").wait_for(timeout=90_000)
    d.until(end)
    end = d.say("B2")
    d.point_at(page.get_by_text("Memory-less assistant"))
    d.until(end)

    # ---- clip C: memory ON
    end = d.say("C1")
    d.move_click(page.get_by_text("Hindsight memory", exact=True))
    wait_idle(page)
    d.move_click(page.get_by_role("button", name=re.compile("Analyse with memory ON")))
    page.get_by_text(re.compile(r"change\(s\) need attention")).wait_for(timeout=120_000)
    wait_idle(page)
    d.until(end)

    revenue = page.locator(".card", has_text="Monthly revenue went down").first
    cofounder = page.locator(".card", has_text="Co-founder").first
    team = page.locator(".card", has_text="Team size went down").first
    end = d.say("C2")
    d.center(revenue)
    d.point_at(revenue)
    page.wait_for_timeout(5000)
    d.point_at(revenue.locator(".receipt").first)
    d.until(end)

    end = d.say("C3")
    d.center(cofounder)
    d.point_at(cofounder)
    d.until(end)

    end = d.say("C4")
    d.center(team)
    d.point_at(team)
    d.until(end)

    end = d.say("C5")
    mem = page.get_by_text("Show every memory call")
    d.center(mem)
    d.move_click(mem)
    page.wait_for_timeout(1200)
    d.center(page.locator('[data-testid="stDataFrame"]').last)
    d.until(end)

    end = d.say("C6")
    # Feedback inputs follow the open red/amber cards in order; find the team card's position.
    titles = page.locator(".card.high h4, .card.medium h4").all_inner_texts()
    idx = next(i for i, t in enumerate(titles) if "Team size went down" in t)
    box = page.get_by_placeholder(re.compile("Founder's explanation")).nth(idx)
    d.center(box)
    d.move_click(box)
    box.press_sequentially("Support team outsourced to a partner in Indore", delay=45)
    box.press("Tab")
    wait_idle(page)
    d.move_click(page.get_by_role("button", name=re.compile("Explained")).nth(idx))
    page.get_by_text("Retained your verdict").wait_for(timeout=60_000)
    wait_idle(page)
    d.until(end)

    d.scroll_top()
    btn = page.get_by_role("button", name=re.compile("Analyse with memory ON"))
    btn.wait_for(state="visible")
    d.move_click(btn)
    page.wait_for_timeout(1500)
    page.get_by_text("Not raised again", exact=False).wait_for(timeout=120_000)
    wait_idle(page)
    grey = page.locator(".card.muted").first
    d.center(grey)
    end = d.say("C7")
    d.point_at(grey.locator(".memnote"))
    d.until(end + 0.8)

    # ---- clip D: try to fool it
    d.scroll_top()
    end = d.say("D1")
    d.move_click(page.get_by_role("tab", name=re.compile("Try to fool it")))
    page.wait_for_timeout(1200)
    d.point_at(page.locator("textarea").last)
    d.until(end - 1.5)
    d.move_click(page.get_by_role("button", name=re.compile("Check this statement")))
    page.get_by_text("Live statement").wait_for(timeout=120_000)
    wait_idle(page)
    d.until(end)

    end = d.say("D2")
    first = page.locator('[data-testid="stTabPanel"]:visible .card, .card:visible').first
    d.center(first)
    d.point_at(first)
    d.until(end)

    end = d.say("D3")
    d.scroll_top()
    d.move_click(page.get_by_role("tab", name=re.compile("Founder timeline")))
    wait_idle(page)
    page.wait_for_timeout(1500)
    d.until(end + 1.5)



def main() -> None:
    shutil.rmtree(WORK / "raw_video", ignore_errors=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1536, "height": 864}, device_scale_factor=1.25,
                                  record_video_dir=str(WORK / "raw_video"),
                                  record_video_size={"width": 1536, "height": 864})  # upscaled to 1080p in compose.py
        ctx.add_init_script(CURSOR_JS)
        page = ctx.new_page()
        video_t0 = time.monotonic()
        page.goto(URL)
        page.get_by_role("button", name=re.compile("Analyse with memory")).wait_for(timeout=120_000)
        wait_idle(page)
        page.mouse.move(700, 400)
        page.wait_for_timeout(1500)
        d = Director(page, video_t0)
        start_offset = d.now() - 0.5
        try:
            run_demo(page, d)
        except Exception:
            page.screenshot(path=str(WORK / "fail.png"), full_page=True)
            raise

        stop_offset = d.now()
        video_path = Path(page.video.path())
        ctx.close()
        browser.close()

    shutil.copy(video_path, WORK / "screen.webm")
    (WORK / "timeline.json").write_text(json.dumps(
        {"start": round(start_offset, 2), "stop": round(stop_offset, 2), "lines": d.timeline}, indent=1),
        encoding="utf-8")
    print("recorded", WORK / "screen.webm", f"({stop_offset - start_offset:.0f}s of demo)")


if __name__ == "__main__":
    main()
