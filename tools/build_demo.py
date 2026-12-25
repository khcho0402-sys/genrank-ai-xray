#!/usr/bin/env python3
"""Turn the raw GenRank API cache (data/raw) into the compact demo snapshot
used by the AI 사각지대 X-Ray app in DEMO mode.

Outputs
  data/demo/categories_index.json          (업종/카테고리 자동완성용, 전체 622개)
  data/demo/snapshot_products-health-sports-nutrition.json
  data/demo/snapshots_index.json           (데모로 바로 진단 가능한 스냅샷 목록)

Raw files were fetched with tools/fetch_genrank.py on 2026-12-25 (KST).
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from snapshot_builder import build_snapshot  # noqa: E402

RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "data", "demo")
CATEGORY_KEY = "products-health-sports-nutrition"


def load(name):
    with open(os.path.join(RAW, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def build_categories_index():
    cats = load("categories_all_ko")["categories"]
    out = []
    for c in cats:
        out.append({
            "key": c["key"], "name_ko": c["name_ko"], "level": c["level"],
            "parent_key": c["parent_key"], "questions": c["questions"],
            "brands": c["brands"],
            "leaders": [{"id": l["id"], "slug": l["slug"], "name": l["name"], "score": l.get("score")}
                        for l in (c.get("leaders") or [])],
        })
    out.sort(key=lambda x: (x["level"], x["name_ko"] or ""))
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    cats = build_categories_index()
    with open(os.path.join(OUT, "categories_index.json"), "w", encoding="utf-8") as f:
        json.dump(cats, f, ensure_ascii=False, separators=(",", ":"))

    cats_all = load("categories_all_ko")["categories"]
    cat_summary = next(c for c in cats_all if c["key"] == CATEGORY_KEY)

    raw = {
        "language": "ko",
        "category_summary": cat_summary,
        "rankings": load("sn_rankings"),
        "matrix": load("sn_matrix"),
        "questions": load("sn_questions"),
        "citations": load("sn_citations"),
        "graph": load("sn_graph"),
        "qresults": load("sn_qresults"),
        "models": load("models_ko"),
        "runs": load("runs_ko"),
        "overviews": [load("sn_entity_binggrae"), load("sn_entity_optimum")],
    }
    snap = build_snapshot(raw)
    path = os.path.join(OUT, f"snapshot_{CATEGORY_KEY}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, separators=(",", ":"))

    idx = [{
        "category_key": snap["category_key"], "name_ko": snap["category"]["name_ko"],
        "week_start": snap["week"]["week_start"], "methodology_version": snap["week"]["methodology_version"],
        "brands": snap["rankings"]["total"],
        "questions": len([q for q in snap["questions"] if q["status"] == "active"]),
        "file": f"snapshot_{CATEGORY_KEY}.json",
        "presets": [
            {"brand_id": "6bdffd2a-9fb9-4249-94bc-56f2e4624ab6", "brand_name": "빙그레 - 더단백 (드링크)",
             "label": "빙그레 더:단백 (4위 · 갭 진단 예시)"},
            {"brand_id": "250e728c-0a3a-4202-8bb8-060920a004a9", "brand_name": "옵티멈 뉴트리션",
             "label": "옵티멈 뉴트리션 (1위 · 벤치마크)"},
            {"brand_id": None, "brand_name": "루덴 프로틴",
             "label": "내 브랜드 예시: 루덴 프로틴 (인덱스 미등재)"},
        ],
    }]
    with open(os.path.join(OUT, "snapshots_index.json"), "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, separators=(",", ":"))
    print("categories_index:", len(cats), "items")
    print("snapshot:", path, round(os.path.getsize(path) / 1024, 1), "KB")


if __name__ == "__main__":
    main()
