#!/usr/bin/env python3
"""SSR v2 스크린샷 + 스모크: 서버를 띄우고 Playwright(Chromium)로 데스크톱·모바일 화면을 찍는다.

  python3 tools/shoot_v2.py            # 데모(SSR) 흐름만 — GenRank API 호출 0건
  python3 tools/shoot_v2.py --live     # 실시간 API 흐름도 1회 호출해 검증 (약 16건 사용)

출력
  downloads/genrank_resubmit_v2/*.png     (확인용 프리뷰)
  work/genrank_xray/docs/screenshots/*.png (README용, 커밋 대상)
"""
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WS = os.path.dirname(os.path.dirname(ROOT))
DL = os.path.join(WS, "downloads", "genrank_resubmit_v2")
DOCS = os.path.join(ROOT, "docs", "screenshots")
PORT = 8788
BASE = f"http://127.0.0.1:{PORT}"
_LIBS = os.path.join(WS, ".libs", "root", "usr", "lib", "x86_64-linux-gnu")
if os.path.isdir(_LIBS):
    os.environ["LD_LIBRARY_PATH"] = _LIBS + ((":" + os.environ["LD_LIBRARY_PATH"]) if os.environ.get("LD_LIBRARY_PATH") else "")


def wait_health(timeout=20):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(BASE + "/api/health", timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.3)
    return False


def shot(page, path_dl, path_docs=None, full=False):
    page.screenshot(path=path_dl, full_page=full)
    if path_docs:
        page.screenshot(path=path_docs, full_page=full)


def main():
    live = "--live" in sys.argv
    os.makedirs(DL, exist_ok=True)
    os.makedirs(DOCS, exist_ok=True)
    srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "server.py"), "--port", str(PORT)],
                           cwd=ROOT, env=dict(os.environ), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    errors = []
    checks = []
    try:
        if not wait_health():
            print("server did not start")
            sys.exit(1)
        with sync_playwright() as p:
            browser = p.chromium.launch()

            # ---------------- desktop
            ctx = browser.new_context(viewport={"width": 1440, "height": 950}, device_scale_factor=1.5, locale="ko-KR")
            page = ctx.new_page()
            page.on("console", lambda m: errors.append(f"console:{m.type}:{m.text}") if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(f"pageerror:{e}"))
            page.goto(BASE + "/", wait_until="networkidle")
            page.add_style_tag(content="html{scroll-behavior:auto !important}")
            page.wait_for_timeout(500)
            checks.append(("hero 8.0", "8.0" in page.inner_text("#hero-proof")))
            checks.append(("hero 4위", "4위" in page.inner_text("#hero-proof")))
            shot(page, os.path.join(DL, "01_home_hero_desktop.png"), os.path.join(DOCS, "desktop-01-home-hero.png"))
            page.screenshot(path=os.path.join(DL, "02_home_full_desktop.png"), full_page=True)

            page.evaluate("window.scrollTo(0, document.querySelector('#report').offsetTop - 70)")
            page.wait_for_timeout(400)
            shot(page, os.path.join(DL, "03_report_top_desktop.png"), os.path.join(DOCS, "desktop-02-report-ledger.png"))

            page.evaluate("window.scrollTo(0, document.querySelector('#sec-heatmap').offsetTop - 90)")
            page.wait_for_timeout(400)
            shot(page, os.path.join(DL, "04_heatmap_desktop.png"), os.path.join(DOCS, "desktop-03-heatmap.png"))
            t0_detail = page.inner_text("#cell-detail")

            # 칸 클릭 → 상세 갱신 + 점령 시뮬레이터
            page.click(".cell[data-q='sports-nutrition-brands'][data-m='openai/gpt-6-luna']")
            page.wait_for_timeout(300)
            t1_detail = page.inner_text("#cell-detail")
            checks.append(("cell click updates detail", t0_detail != t1_detail))
            checks.append(("sim-add button present", page.locator("#cell-detail .sim-add").count() == 1))
            before = page.inner_text("#sim-next")
            page.click("#cell-detail .sim-add")
            page.wait_for_timeout(300)
            after = page.inner_text("#sim-next")
            checks.append(("simulator changes score", before != after))
            checks.append(("sim target chip", page.locator("#sim-targets .sim-tag").count() == 1))
            page.evaluate("window.scrollTo(0, document.querySelector('#sec-heatmap').offsetTop + 520)")
            page.wait_for_timeout(300)
            shot(page, os.path.join(DL, "05_cell_detail_desktop.png"))
            page.evaluate("window.scrollTo(0, document.querySelector('#sec-sim').offsetTop - 90)")
            page.wait_for_timeout(300)
            shot(page, os.path.join(DL, "06_simulator_desktop.png"), os.path.join(DOCS, "desktop-04-simulator.png"))

            page.evaluate("window.scrollTo(0, document.querySelector('#sec-gaps').offsetTop - 90)")
            page.wait_for_timeout(400)
            shot(page, os.path.join(DL, "07_gaps_desktop.png"), os.path.join(DOCS, "desktop-05-gaps.png"))

            page.evaluate("window.scrollTo(0, document.querySelector('#sec-actions').offsetTop - 90)")
            page.wait_for_timeout(400)
            shot(page, os.path.join(DL, "08_actions_desktop.png"), os.path.join(DOCS, "desktop-06-actions.png"))
            # 체크박스 저장 확인
            page.check("[data-check='surface-gpt-6-luna']", force=True)
            page.wait_for_timeout(200)
            checks.append(("checkbox progress", page.inner_text("#act-done") == "1"))
            page.reload(wait_until="networkidle")
            page.wait_for_timeout(500)
            checks.append(("checkbox persists after reload", page.is_checked("[data-check='surface-gpt-6-luna']")))
            page.uncheck("[data-check='surface-gpt-6-luna']", force=True)

            page.evaluate("window.scrollTo(0, document.querySelector('#sec-calendar').offsetTop - 90)")
            page.wait_for_timeout(400)
            shot(page, os.path.join(DL, "09_calendar_desktop.png"), os.path.join(DOCS, "desktop-07-calendar.png"))
            n_cal = page.locator("#sec-calendar tbody tr").count()
            checks.append(("calendar rows = actions", n_cal == 7))

            page.evaluate("window.scrollTo(0, document.querySelector('#sec-evidence').offsetTop - 90)")
            page.wait_for_timeout(400)
            shot(page, os.path.join(DL, "10_evidence_desktop.png"))

            page.evaluate("window.scrollTo(0, document.querySelector('#methodology').offsetTop - 90)")
            page.wait_for_timeout(400)
            shot(page, os.path.join(DL, "11_methodology_desktop.png"))

            # GenRank 링크 점검
            gr = page.evaluate("Array.from(document.querySelectorAll('a[href^=\"https://www.genrank.com\"]')).length")
            checks.append(("GenRank external links on home", gr > 100))
            checks.append(("no '한눈에' in page text", "한눈에" not in page.inner_text("body")))

            # 폼으로 다른 브랜드 → SSR 브랜드 페이지 이동
            page.evaluate("window.scrollTo(0, 0)")
            page.fill("#brand-input", "옵티멈 뉴트리엉")
            page.fill("#brand-input", "옵티멈 뉴트리션")
            page.click("#submit-btn")
            page.wait_for_url("**/b/products-health-sports-nutrition/**", timeout=15000)
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(500)
            checks.append(("form navigates to brand SSR page", "/b/products-health-sports-nutrition/" in page.url))
            checks.append(("optimum page h2", "옵티멈 뉴트리션" in page.inner_text(".report-head h2")))
            page.add_style_tag(content="html{scroll-behavior:auto !important}")
            shot(page, os.path.join(DL, "12_brand_optimum_desktop.png"), os.path.join(DOCS, "desktop-08-brand-page.png"))

            page.goto(BASE + "/c/products-health-sports-nutrition", wait_until="networkidle")
            page.wait_for_timeout(400)
            shot(page, os.path.join(DL, "13_category_desktop.png"), os.path.join(DOCS, "desktop-09-category.png"))
            checks.append(("category links to brand pages", page.locator("a[href^='/b/']").count() >= 10))

            page.goto(BASE + "/q/sports-nutrition-brands", wait_until="networkidle")
            page.wait_for_timeout(400)
            shot(page, os.path.join(DL, "14_question_desktop.png"), os.path.join(DOCS, "desktop-10-question.png"))
            checks.append(("question page has quotes", page.locator("blockquote.quote").count() >= 4))
            ctx.close()

            # ---------------- mobile
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR", is_mobile=True, has_touch=True)
            mp = mctx.new_page()
            mp.on("console", lambda m: errors.append(f"mobile console:{m.type}:{m.text}") if m.type == "error" else None)
            mp.on("pageerror", lambda e: errors.append(f"mobile pageerror:{e}"))
            mp.goto(BASE + "/", wait_until="networkidle")
            mp.add_style_tag(content="html{scroll-behavior:auto !important}")
            mp.wait_for_timeout(500)
            shot(mp, os.path.join(DL, "15_mobile_home_hero.png"), os.path.join(DOCS, "mobile-01-home-hero.png"))
            mp.screenshot(path=os.path.join(DL, "16_mobile_home_full.png"), full_page=True)
            mp.evaluate("window.scrollTo(0, document.querySelector('#report').offsetTop - 60)")
            mp.wait_for_timeout(400)
            shot(mp, os.path.join(DL, "17_mobile_report_top.png"), os.path.join(DOCS, "mobile-02-report-ledger.png"))
            mp.evaluate("window.scrollTo(0, document.querySelector('#sec-heatmap').offsetTop - 70)")
            mp.wait_for_timeout(400)
            shot(mp, os.path.join(DL, "18_mobile_heatmap.png"), os.path.join(DOCS, "mobile-03-heatmap.png"))
            # 모바일 가로 넘침 점검
            ow = mp.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            checks.append(("mobile no horizontal overflow", ow <= 1))
            mp.evaluate("window.scrollTo(0, document.querySelector('#sec-actions').offsetTop - 70)")
            mp.wait_for_timeout(400)
            shot(mp, os.path.join(DL, "19_mobile_actions.png"), os.path.join(DOCS, "mobile-04-actions.png"))
            mp.evaluate("window.scrollTo(0, document.querySelector('#sec-calendar').offsetTop - 70)")
            mp.wait_for_timeout(400)
            shot(mp, os.path.join(DL, "20_mobile_calendar.png"), os.path.join(DOCS, "mobile-05-calendar.png"))
            mctx.close()

            # ---------------- live mode (optional, 1회)
            if live:
                lctx = browser.new_context(viewport={"width": 1440, "height": 950}, device_scale_factor=1.5, locale="ko-KR")
                lp = lctx.new_page()
                lp.on("pageerror", lambda e: errors.append(f"live pageerror:{e}"))
                lp.goto(BASE + "/", wait_until="networkidle")
                lp.add_style_tag(content="html{scroll-behavior:auto !important}")
                lp.click("#mode-live")
                lp.fill("#cat-input", "헬스장")
                lp.wait_for_timeout(200)
                lp.fill("#brand-input", "스포애니")
                lp.click("#submit-btn")
                lp.wait_for_selector("#report .heatmap", timeout=90000)
                lp.wait_for_timeout(800)
                lp.add_style_tag(content="html{scroll-behavior:auto !important}")
                lp.evaluate("window.scrollTo(0, document.querySelector('#report').offsetTop - 70)")
                lp.wait_for_timeout(400)
                lp.screenshot(path=os.path.join(DL, "21_live_top.png"))
                title = lp.inner_text("#report h2")
                verdict = lp.inner_text(".verdict p")
                print("LIVE:", title, "|", verdict[:180])
                checks.append(("live report rendered", "헬스장" in title))
                lctx.close()
            browser.close()

        print("CHECKS:")
        for name, ok in checks:
            print(("  PASS " if ok else "  FAIL ") + name)
        print("ERRORS:", errors if errors else "none")
        failed = [n for n, ok in checks if not ok]
        if failed or errors:
            sys.exit(1)
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except Exception:
            srv.kill()


if __name__ == "__main__":
    main()
