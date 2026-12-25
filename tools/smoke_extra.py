#!/usr/bin/env python3
"""추가 스모크: 미등재 브랜드 진단, 1위 브랜드 진단, 체크박스 저장, 복사 버튼."""
import json
import os
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WS = os.path.dirname(os.path.dirname(ROOT))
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
    os.makedirs(TMP, exist_ok=True)
    srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "server.py"), "--port", str(PORT)],
                           cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert wait_health(), "server did not start"
        errors = []
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 1440, "height": 950}, device_scale_factor=1.5, locale="ko-KR")
            ctx.grant_permissions(["clipboard-read", "clipboard-write"])
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(f"pageerror:{e}"))
            page.on("console", lambda m: errors.append(f"console:{m.type}:{m.text}") if m.type == "error" else None)

            # 1) unranked brand via preset 3
            page.goto(BASE, wait_until="networkidle")
            page.add_style_tag(content="html{scroll-behavior:auto !important}")
            page.click("[data-preset='2']")
            page.wait_for_selector("#report:not([hidden]) .heatmap", timeout=15000)
            page.wait_for_timeout(500)
            page.add_style_tag(content="html{scroll-behavior:auto !important}")
            page.evaluate("window.scrollTo(0, document.querySelector('#report').offsetTop - 70)")
            page.wait_for_timeout(300)
            page.screenshot(path=os.path.join(TMP, "shot_unranked_top.png"))
            print("UNRANKED verdict:", page.inner_text(".verdict p")[:160])
            print("UNRANKED kpis:", [x.strip().replace("\n", " ") for x in page.locator(".kpi").all_inner_texts()])

            # 2) leader brand via preset 2
            page.goto(BASE, wait_until="networkidle")
            page.add_style_tag(content="html{scroll-behavior:auto !important}")
            page.click("[data-preset='1']")
            page.wait_for_selector("#report:not([hidden]) .heatmap", timeout=15000)
            page.wait_for_timeout(500)
            page.add_style_tag(content="html{scroll-behavior:auto !important}")
            page.evaluate("window.scrollTo(0, document.querySelector('#report').offsetTop - 70)")
            page.wait_for_timeout(300)
            page.screenshot(path=os.path.join(TMP, "shot_leader_top.png"))
            print("LEADER title:", page.inner_text("#report h2").replace("\n", " "))
            print("LEADER verdict:", page.inner_text(".verdict p")[:200])

            # 3) checkbox + copy
            page.evaluate("window.scrollTo(0, document.querySelector('#sec-actions').offsetTop - 100)")
            page.wait_for_timeout(200)
            page.click("#chk-0", force=True)
            page.wait_for_timeout(200)
            print("PROGRESS after check:", page.inner_text("#act-done"))
            page.click("[data-copy]")
            page.wait_for_timeout(300)
            cb = page.evaluate("navigator.clipboard.readText()")
            print("CLIPBOARD head:", cb[:60].replace("\n", " / "))
            page.reload(wait_until="networkidle")
            page.click("[data-preset='1']")
            page.wait_for_selector("#report:not([hidden]) .heatmap", timeout=15000)
            page.wait_for_timeout(400)
            print("PROGRESS after reload:", page.inner_text("#act-done"))
            # clear for clean state
            page.evaluate("localStorage.removeItem('xray_checked_v1')")

            # 4) demo missing category -> error panel with go-live button
            page.goto(BASE, wait_until="networkidle")
            page.fill("#cat-input", "헬스장")
            page.dispatch_event("#cat-input", "change")
            page.fill("#brand-input", "스포애니")
            page.click("#submit-btn")
            page.wait_for_selector("#err-panel", timeout=5000)
            print("DEMO MISSING:", page.inner_text("#err-panel h4"), "| go-live btn:", page.locator("#btn-go-live").count())
            ctx.close()
            b.close()
        print("ERRORS:", errors if errors else "none")
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except Exception:
            srv.kill()


if __name__ == "__main__":
    main()
