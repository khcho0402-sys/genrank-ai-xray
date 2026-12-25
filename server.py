#!/usr/bin/env python3
"""AI 사각지대 X-Ray — 웹앱 서버 (Flask).

역할
  · public/ 정적 파일(진단서 UI) 제공
  · /api/diagnose : DEMO(캐시 스냅샷) 또는 LIVE(GenRank API 실시간) 진단
  · GenRank API 키(GENRANK_API_KEY)는 오직 이 서버에서만 읽는다. 브라우저로 나가지 않는다.

실행
  GENRANK_API_KEY=grk_... python3 server.py --port 8787
  (키가 없어도 DEMO 모드는 동작한다)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import threading
import time

from flask import Flask, jsonify, request, send_from_directory

import analysis
import live_genrank
from live_genrank import GenRankError

ROOT = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(ROOT, "public")
DEMO_DIR = os.path.join(ROOT, "data", "demo")

app = Flask(__name__, static_folder=None)
app.json.ensure_ascii = False

_lock = threading.Lock()
_demo_snapshots: dict[str, dict] = {}
_demo_index: list[dict] = []
_demo_brands: dict[str, list[dict]] = {}
_categories_index: list[dict] = []
_live_cache: dict[tuple, tuple[float, dict, dict]] = {}
LIVE_TTL = 600  # seconds


def _load_demo():
    global _demo_index
    idx_path = os.path.join(DEMO_DIR, "snapshots_index.json")
    if not os.path.exists(idx_path):
        return
    with open(idx_path, encoding="utf-8") as f:
        _demo_index = json.load(f)
    for item in _demo_index:
        p = os.path.join(DEMO_DIR, item["file"])
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as f:
            snap = json.load(f)
        _demo_snapshots[item["category_key"]] = snap
        _demo_brands[item["category_key"]] = _brand_index_from_snapshot(snap)


def _brand_index_from_snapshot(snap) -> list[dict]:
    seen = {}

    def put(eid, name, rank=None, slug=None):
        if not eid or not name:
            return
        cur = seen.get(eid)
        if cur is None:
            seen[eid] = {"id": eid, "name": name, "rank": rank, "slug": slug}
        else:
            if rank is not None and cur["rank"] is None:
                cur["rank"] = rank
            if name and len(name) < len(cur["name"]):
                cur["name"] = name

    for r in snap["rankings"]["rows"]:
        put(r["id"], r["name"], r["rank"], r.get("slug"))
    for qr in snap["question_results"]:
        for e in qr.get("entities", []):
            put(e["id"], e["name"], None, e.get("slug"))
        for resp in qr["responses"]:
            for e in resp.get("entities", []):
                put(e["id"], e["name"], None, e.get("slug"))
    rows = list(seen.values())
    rows.sort(key=lambda x: (0 if x["rank"] is not None else 1, x["rank"] or 9999, x["name"]))
    return rows


def _load_categories():
    global _categories_index
    p = os.path.join(DEMO_DIR, "categories_index.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            _categories_index = json.load(f)


_load_demo()
_load_categories()


# ------------------------------------------------------------------ routes

@app.route("/")
def index():
    return send_from_directory(PUBLIC, "index.html")


@app.route("/public/<path:path>")
def static_files(path):
    return send_from_directory(PUBLIC, path)


@app.route("/favicon.ico")
def favicon():
    return send_from_directory(PUBLIC, "favicon.svg", mimetype="image/svg+xml")


@app.route("/api/health")
def health():
    return jsonify({
        "ok": True,
        "demo_snapshots": list(_demo_snapshots.keys()),
        "categories": len(_categories_index),
        "live_key_configured": bool(live_genrank.api_key()),
    })


@app.route("/api/bootstrap")
def bootstrap():
    live = bool(live_genrank.api_key())
    demo = []
    for item in _demo_index:
        snap = _demo_snapshots.get(item["category_key"])
        if not snap:
            continue
        demo.append({
            "category_key": item["category_key"], "name_ko": item["name_ko"],
            "week_start": snap["week"].get("week_start"),
            "methodology_version": snap["week"].get("methodology_version"),
            "brands": snap["rankings"]["total"],
            "questions": len([q for q in snap["questions"] if q["status"] == "active"]),
            "surfaces": [{"name": s["name"], "weight": s["weight"]} for s in snap["surfaces"]],
            "presets": item.get("presets", []),
        })
    return jsonify({
        "ok": True,
        "demo": demo,
        "live_available": live,
        "demo_snapshots": list(_demo_snapshots.keys()),
        "categories": [{"key": c["key"], "name_ko": c["name_ko"], "level": c["level"],
                        "parent_key": c["parent_key"], "questions": c["questions"], "brands": c["brands"]}
                       for c in _categories_index],
    })


@app.route("/api/brands")
def brands():
    cat = request.args.get("category_key", "")
    if cat in _demo_brands:
        return jsonify({"ok": True, "brands": _demo_brands[cat]})
    return jsonify({"ok": True, "brands": []})


@app.route("/api/diagnose", methods=["POST"])
def diagnose_route():
    body = request.get_json(silent=True) or {}
    mode = (body.get("mode") or "demo").lower()
    category_key = (body.get("category_key") or "").strip()
    brand = (body.get("brand") or "").strip()
    brand_id = (body.get("brand_id") or "").strip() or None
    if not category_key:
        return _error(400, "CATEGORY_REQUIRED", "업종·카테고리를 골라 주세요."), 400

    if mode == "demo":
        snap = _demo_snapshots.get(category_key)
        if snap is None:
            return _error(404, "DEMO_SNAPSHOT_MISSING",
                          "데모 캐시에는 이 카테고리가 없습니다. ‘실시간 API’ 모드로 바꾸면 지금 바로 조회합니다."), 404
        if not brand and not brand_id:
            brand_id = None
            return _error(400, "BRAND_REQUIRED", "브랜드명을 입력해 주세요."), 400
        t0 = time.time()
        result = analysis.diagnose(snap, brand or None, brand_id, mode="demo")
        result["meta"]["elapsed_ms"] = int((time.time() - t0) * 1000)
        result["meta"]["data_note"] = "DEMO 캐시 — 2026-12-25 수집분 (GenRank API v2 응답 원본을 data/raw에 보관)"
        return jsonify({"ok": True, "diagnosis": result})

    if mode == "live":
        if not live_genrank.api_key():
            return _error(503, "LIVE_KEY_MISSING",
                          "서버에 GenRank API 키가 설정되지 않아 실시간 모드를 쓸 수 없습니다. 데모 모드를 사용해 주세요."), 503
        ck = (category_key, brand_id or "", (brand or "").lower())
        now = time.time()
        with _lock:
            hit = _live_cache.get(ck)
        if hit and now - hit[0] < LIVE_TTL:
            return jsonify({"ok": True, "diagnosis": hit[1], "live_meta": {**hit[2], "cached": True}})
        try:
            snap, live_meta = live_genrank.build_live_snapshot(category_key, brand or None, brand_id)
        except GenRankError as e:
            return _error(e.status, e.code, e.message, retry_after=e.retry_after), e.status
        t0 = time.time()
        result = analysis.diagnose(snap, brand or None, brand_id, mode="live", quota=live_meta.get("quota"))
        result["meta"]["elapsed_ms"] = int((time.time() - t0) * 1000)
        result["meta"]["data_note"] = "LIVE — 방금 GenRank API v2에서 조회"
        with _lock:
            _live_cache[ck] = (now, result, live_meta)
            # keep the cache small
            if len(_live_cache) > 40:
                for k in sorted(_live_cache, key=lambda k: _live_cache[k][0])[:10]:
                    _live_cache.pop(k, None)
        return jsonify({"ok": True, "diagnosis": result, "live_meta": live_meta})

    return _error(400, "BAD_MODE", "mode는 demo 또는 live만 됩니다."), 400


def _error(status, code, message, retry_after=None):
    payload = {"ok": False, "error": {"code": code, "message": message}}
    if retry_after is not None:
        payload["error"]["retry_after"] = retry_after
    return jsonify(payload)


@app.errorhandler(404)
def not_found(e):
    if request.path.startswith("/api/"):
        return _error(404, "NOT_FOUND", "없는 API 경로입니다."), 404
    return send_from_directory(PUBLIC, "index.html")


@app.after_request
def no_store(resp):
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    args = ap.parse_args()
    print(f"AI 사각지대 X-Ray: http://{args.host}:{args.port} "
          f"(demo={list(_demo_snapshots.keys())}, live_key={'yes' if live_genrank.api_key() else 'no'})")
    app.run(host=args.host, port=args.port, threaded=True, debug=False)


if __name__ == "__main__":
    main()
