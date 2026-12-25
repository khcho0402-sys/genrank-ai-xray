#!/usr/bin/env python3
"""스크린샷 + 스모크 테스트: 서버를 띄우고 Playwright(Chromium)로 화면을 찍는다.

  python3 tools/shoot.py            # 데모 흐름 스크린샷
  python3 tools/shoot.py --live     # 실시간 API 흐름도 1회 호출해 검증
"""
import os
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WS = os.path.dirname(os.path.dirname(ROOT))
DL = os.path.join(WS, "downloads")
TMP = os.path.join(ROOT, "tmp")
PORT = 8787
BASE = f"http://127.0.0.1:{PORT}"
_LIBS = os.path.join(WS, ".libs", "root", "usr", "lib", "x86_64-linux-gnu")
if os.path.isdir(_LIBS):
    os.environ["LD_LIBRARY_PATH"] = _LIBS + ((":" + os.environ["LD_LIBRARY_PATH"]) if os.environ.get("LD_LIBRARY_PATH") else "")


def wait_health(timeout=15):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(BASE + "/api/health", timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.3)
    return False


def main():
    live = "--live" in sys.argv
    os.makedirs(DL, exist_ok=True)
    os.makedirs(TMP, exist_ok=True)
    env = dict(os.environ)
    srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "server.py"), "--port", str(PORT)],
                           cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_health():
            print("server did not start")
            sys.exit(1)
        errors = []
        with sync_playwright() as p:
            browser = p.chromium.launch()
            # ---------------- desktop
            ctx = browser.new_context(viewport={"width": 1440, "height": 950}, device_scale_factor=1.5, locale="ko-KR")
            page = ctx.new_page()
            page.on("console", lambda m: errors.append(f"console:{m.type}:{m.text}") if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(f"pageerror:{e}"))
            page.goto(BASE, wait_until="networkidle")
            page.add_style_tag(content="html{scroll-behavior:auto !important}")
            page.wait_for_timeout(500)
            page.screenshot(path=os.path.join(DL, "genrank_xray_preview_1_landing.png"))
            page.screenshot(path=os.path.join(TMP, "full_landing.png"), full_page=True)

            # click first preset (빙그레 더:단백)
            page.click("[data-preset='0']")
            page.wait_for_selector("#report:not([hidden]) .heatmap", timeout=15000)
            page.wait_for_timeout(700)
            page.add_style_tag(content="html{scroll-behavior:auto !important}")
            page.evaluate("window.scrollTo(0, document.querySelector('#report').offsetTop - 70)")
            page.wait_for_timeout(400)
            page.screenshot(path=os.path.join(DL, "genrank_xray_preview_2_report.png"))
            page.screenshot(path=os.path.join(TMP, "full_report.png"), full_page=True)

            # heatmap section
            page.evaluate("window.scrollTo(0, document.querySelector('#sec-heatmap').offsetTop - 100)")
            page.wait_for_timeout(400)
            page.screenshot(path=os.path.join(DL, "genrank_xray_preview_3_heatmap.png"))

            # gaps
            page.evaluate("window.scrollTo(0, document.querySelector('#sec-gaps').offsetTop - 100)")
            page.wait_for_timeout(400)
            page.screenshot(path=os.path.join(TMP, "shot_gaps.png"))
            page.evaluate("window.scrollTo(0, document.querySelector('#sec-gaps').offsetTop + 900)")
            page.wait_for_timeout(300)
            page.screenshot(path=os.path.join(TMP, "shot_gaps2.png"))

            # actions
            page.evaluate("window.scrollTo(0, document.querySelector('#sec-actions').offsetTop - 100)")
            page.wait_for_timeout(400)
            page.screenshot(path=os.path.join(DL, "genrank_xray_preview_4_actions.png"))
            page.evaluate("window.scrollTo(0, document.querySelector('#sec-actions').offsetTop + 800)")
            page.wait_for_timeout(300)
            page.screenshot(path=os.path.join(TMP, "shot_actions2.png"))

            # evidence section
            page.evaluate("window.scrollTo(0, document.querySelector('#sec-evidence').offsetTop - 100)")
            page.wait_for_timeout(400)
            page.screenshot(path=os.path.join(TMP, "shot_evidence.png"))

            # click a blind cell (GPT-6 Luna x 가성비) and screenshot
            page.evaluate("window.scrollTo(0, document.querySelector('#sec-heatmap').offsetTop - 100)")
            page.wait_for_timeout(300)
            page.click(".cell[data-q='sports-nutrition-supplements-offer-value-ko'][data-m='openai/gpt-6-luna']")
            page.wait_for_timeout(300)
            page.evaluate("window.scrollTo(0, document.querySelector('#cell-detail').offsetTop - 300)")
            page.wait_for_timeout(300)
            page.screenshot(path=os.path.join(TMP, "shot_cell_detail.png"))

            ctx.close()

            # ---------------- mobile
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR", is_mobile=True, has_touch=True)
            mp = mctx.new_page()
            mp.on("pageerror", lambda e: errors.append(f"mobile pageerror:{e}"))
            mp.goto(BASE, wait_until="networkidle")
            mp.add_style_tag(content="html{scroll-behavior:auto !important}")
            mp.wait_for_timeout(500)
            mp.screenshot(path=os.path.join(DL, "genrank_xray_preview_5_mobile_landing.png"))
            mp.click("[data-preset='0']")
            mp.wait_for_selector("#report:not([hidden]) .heatmap", timeout=15000)
            mp.wait_for_timeout(700)
            mp.add_style_tag(content="html{scroll-behavior:auto !important}")
            mp.evaluate("window.scrollTo(0, document.querySelector('#report').offsetTop - 60)")
            mp.wait_for_timeout(400)
            mp.screenshot(path=os.path.join(DL, "genrank_xray_preview_6_mobile_report.png"))
            mp.evaluate("window.scrollTo(0, document.querySelector('#sec-heatmap').offsetTop - 100)")
            mp.wait_for_timeout(400)
            mp.screenshot(path=os.path.join(TMP, "shot_mobile_heatmap.png"))
            mp.evaluate("window.scrollTo(0, document.querySelector('#sec-actions').offsetTop - 100)")
            mp.wait_for_timeout(400)
            mp.screenshot(path=os.path.join(TMP, "shot_mobile_actions.png"))
            mctx.close()

            # ---------------- live mode (optional)
            if live:
                lctx = browser.new_context(viewport={"width": 1440, "height": 950}, device_scale_factor=1.5, locale="ko-KR")
                lp = lctx.new_page()
                lp.on("pageerror", lambda e: errors.append(f"live pageerror:{e}"))
                lp.goto(BASE, wait_until="networkidle")
                lp.add_style_tag(content="html{scroll-behavior:auto !important}")
                lp.click("#mode-live")
                lp.fill("#cat-input", "헬스장")
                lp.wait_for_timeout(200)
                lp.fill("#brand-input", "스포애니")
                lp.click("#submit-btn")
                lp.wait_for_selector("#report:not([hidden]) .heatmap", timeout=90000)
                lp.wait_for_timeout(800)
                lp.add_style_tag(content="html{scroll-behavior:auto !important}")
                lp.evaluate("window.scrollTo(0, document.querySelector('#report').offsetTop - 70)")
                lp.wait_for_timeout(400)
                lp.screenshot(path=os.path.join(TMP, "shot_live_top.png"))
                lp.evaluate("window.scrollTo(0, document.querySelector('#sec-heatmap').offsetTop - 100)")
                lp.wait_for_timeout(400)
                lp.screenshot(path=os.path.join(TMP, "shot_live_heatmap.png"))
                title = lp.inner_text("#report h2")
                verdict = lp.inner_text(".verdict p")
                print("LIVE:", title, "|", verdict[:200])
                lctx.close()
            browser.close()
        print("ERRORS:", errors if errors else "none")
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except Exception:
            srv.kill()


if __name__ == "__main__":
    main()
