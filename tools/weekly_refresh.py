#!/usr/bin/env python3
"""주간 자동 갱신 — 새 측정주가 나오면 데모 스냅샷을 GenRank.com API v2에서 다시 받아 저장한다.

GitHub Actions(.github/workflows/weekly-refresh.yml)가 매주 일요일 21:00 UTC
(= 월요일 06:00 KST, GenRank 주간 측정이 일요일에 끝난 뒤)에 실행한다.
  · /runs 로 가장 최근 완료 측정주를 확인한다 (1건).
  · 저장된 스냅샷의 측정주보다 새로우면 카테고리 1개(스포츠 영양 보충제)를 다시 받아
    data/demo/snapshot_products-health-sports-nutrition.json 과 snapshots_index.json 을 갱신한다
    (약 16건). 이미 최신이면 아무것도 받지 않고 상태만 기록한다.
  · 결과는 data/weekly/status.json 에 남고, 커밋되면 Vercel 자동 배포로 화면 숫자·측정주가 바뀐다.

API 키는 환경변수 GENRANK_API_KEY 에서만 읽으며 어디에도 기록하지 않는다.
실행: GENRANK_API_KEY=... python3 tools/weekly_refresh.py [--force]
"""
from __future__ import annotations

import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import live_genrank  # noqa: E402

CATEGORY_KEY = "products-health-sports-nutrition"
PRESET_BRAND = "빙그레 - 더단백 (드링크)"
PRESET_ID = "6bdffd2a-9fb9-4249-94bc-56f2e4624ab6"
DEMO_DIR = os.path.join(ROOT, "data", "demo")
SNAP_PATH = os.path.join(DEMO_DIR, f"snapshot_{CATEGORY_KEY}.json")
INDEX_PATH = os.path.join(DEMO_DIR, "snapshots_index.json")
STATUS_PATH = os.path.join(ROOT, "data", "weekly", "status.json")
KST = datetime.timezone(datetime.timedelta(hours=9))


def now_kst() -> str:
    return datetime.datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")


def main() -> int:
    force = "--force" in sys.argv
    os.makedirs(os.path.dirname(STATUS_PATH), exist_ok=True)
    status: dict = {}
    if os.path.exists(STATUS_PATH):
        with open(STATUS_PATH, encoding="utf-8") as f:
            status = json.load(f)

    with open(SNAP_PATH, encoding="utf-8") as f:
        snap = json.load(f)
    current_week = snap["week"]["week_start"]

    if not live_genrank.api_key():
        print("GENRANK_API_KEY is not set — skipping (nothing written)")
        return 2

    runs = live_genrank.api_get("/runs", {"language": "ko", "weeks": "2"})
    done = [r for r in (runs.get("runs") or []) if r.get("status") == "completed" and r.get("week_start")]
    done.sort(key=lambda r: r["week_start"], reverse=True)
    latest = done[0]["week_start"] if done else current_week

    refreshed = False
    if latest > current_week or force:
        print(f"new measurement week: {current_week} -> {latest}. rebuilding snapshot ...")
        new_snap, meta = live_genrank.build_live_snapshot(CATEGORY_KEY, PRESET_BRAND, PRESET_ID)
        actual = new_snap["week"]["week_start"]
        if not force and actual < latest:
            print(f"WARNING: snapshot week {actual} is older than /runs latest {latest}; keeping as is")
        with open(SNAP_PATH, "w", encoding="utf-8") as f:
            json.dump(new_snap, f, ensure_ascii=False, separators=(",", ":"))
        # snapshots_index.json 의 주차 정보도 함께 갱신
        with open(INDEX_PATH, encoding="utf-8") as f:
            idx = json.load(f)
        for it in idx:
            if it.get("category_key") == CATEGORY_KEY:
                it["week_start"] = actual
                it["methodology_version"] = new_snap["week"].get("methodology_version")
                it["brands"] = new_snap["rankings"]["total"]
                it["questions"] = len([q for q in new_snap["questions"] if q.get("status") == "active"])
        with open(INDEX_PATH, "w", encoding="utf-8") as f:
            json.dump(idx, f, ensure_ascii=False, separators=(",", ":"))
        refreshed = True
        status["last_refresh_at"] = now_kst()
        status["last_refresh_week"] = actual
        status["last_refresh_api_calls"] = meta.get("calls")
        current_week = actual
        print(f"refreshed: week={actual}, calls={meta.get('calls')}, quota={meta.get('quota')}")
    else:
        print(f"already latest: snapshot={current_week}, api latest={latest} (no API calls spent)")

    status.update({
        "checked_at": now_kst(),
        "current_week": current_week,
        "api_latest_week": latest,
        "refreshed": refreshed,
        "workflow": ".github/workflows/weekly-refresh.yml",
        "schedule": "매주 월요일 06:00 KST (일요일 21:00 UTC)",
        "source": "GenRank.com API v2 /runs → /categories · /questions · /questions/results · /citations · /graph",
    })
    status.setdefault("last_refresh_at", "2026-12-25 초기 수집")
    status.setdefault("last_refresh_week", current_week)
    with open(STATUS_PATH, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)
    print("status:", json.dumps(status, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
