#!/usr/bin/env python3
"""AI 사각지대 X-Ray — 웹앱 서버 (Flask).

역할
  · 서버 렌더링(SSR) 페이지: /  ·  /b/<카테고리>/<브랜드>  ·  /c/<카테고리>  ·  /q/<질문>
    — 첫 HTML에 진단 수치·36칸 히트맵·갭·처방·2주 캘린더를 그대로 담는다(검색엔진·AI 심사용).
    — 페이지마다 제목·설명·og:image·canonical을 따로 단다.
  · /api/diagnose : DEMO(캐시 스냅샷) 또는 LIVE(GenRank API 실시간) 진단
  · /api/plan/<카테고리>/<브랜드>.ics : 실행 카드 → 캘린더(.ics) 내보내기
  · /sitemap.xml · /robots.txt
  · GenRank API 키(GENRANK_API_KEY)는 오직 이 서버에서만 읽는다. 브라우저로 나가지 않는다.

실행
  GENRANK_API_KEY=grk_... python3 server.py --port 8787
  (키가 없어도 DEMO 모드는 동작한다)
"""
from __future__ import annotations

import argparse
import json
import os
import threading
import time
import urllib.parse

from flask import Flask, Response, abort, jsonify, redirect, request, send_from_directory

import analysis
import live_genrank
import render
from live_genrank import GenRankError

ROOT = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(ROOT, "public")
DEMO_DIR = os.path.join(ROOT, "data", "demo")
WEEKLY_STATUS = os.path.join(ROOT, "data", "weekly", "status.json")

app = Flask(__name__, static_folder=None)
app.json.ensure_ascii = False

_lock = threading.Lock()
_demo_snapshots: dict[str, dict] = {}
_demo_index: list[dict] = []
_demo_brands: dict[str, list[dict]] = {}
_categories_index: list[dict] = []
_cat_by_key: dict[str, dict] = {}
_live_cache: dict[tuple, tuple[float, dict, dict]] = {}
_diag_cache: dict[tuple, dict] = {}
_maps_cache: dict[str, dict] = {}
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
    global _categories_index, _cat_by_key
    p = os.path.join(DEMO_DIR, "categories_index.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            _categories_index = json.load(f)
        _cat_by_key = {c["key"]: c for c in _categories_index}


def _load_week_status() -> dict:
    if os.path.exists(WEEKLY_STATUS):
        try:
            with open(WEEKLY_STATUS, encoding="utf-8") as f:
                return json.load(f)
        except Exception:  # noqa: BLE001
            return {}
    return {}


_load_demo()
_load_categories()


# ------------------------------------------------------------------ helpers

def _demo_item(cat_key: str | None = None) -> dict | None:
    if not _demo_index:
        return None
    if cat_key is None:
        return _demo_index[0]
    return next((x for x in _demo_index if x["category_key"] == cat_key), None)


def _maps(cat_key: str) -> dict:
    m = _maps_cache.get(cat_key)
    if m is None:
        m = render.build_entity_maps(_demo_snapshots[cat_key])
        _maps_cache[cat_key] = m
    return m


def _diag_demo(cat_key: str, brand_name: str | None = None, brand_id: str | None = None) -> dict:
    key = (cat_key, brand_id or "", (brand_name or "").lower())
    hit = _diag_cache.get(key)
    if hit is not None:
        return hit
    snap = _demo_snapshots[cat_key]
    res = analysis.diagnose(snap, brand_name or None, brand_id, mode="demo")
    res["meta"]["data_note"] = "DEMO 캐시 — 2026-12-25 수집분 (GenRank API v2 응답 원본을 data/raw에 보관)"
    if len(_diag_cache) > 400:
        _diag_cache.clear()
    _diag_cache[key] = res
    return res


def _resolve_brand_from_slug(cat_key: str, slug: str):
    """슬러그 → (brand_name, brand_id). 순위/질문/그래프 엔티티 디렉터리에서 찾고, 없으면 슬러그를 이름으로."""
    maps = _maps(cat_key)
    key = (slug or "").strip().lower()
    row = maps["slug_to_row"].get(key)
    if row is None:
        row = maps["slug_to_row"].get(render.slugify(urllib.parse.unquote(slug)))
    if row is not None:
        return row.get("name"), row.get("id")
    return urllib.parse.unquote(slug).replace("-", " ").strip(), None


def _safe_unquote(s: str) -> str:
    return urllib.parse.unquote(s)


# ------------------------------------------------------------------ SSR pages

@app.route("/")
def index():
    item = _demo_item()
    if not item:
        return send_from_directory(PUBLIC, "_fallback.html")
    cat_key = item["category_key"]
    snap = _demo_snapshots[cat_key]
    presets = item.get("presets") or []
    bname = presets[0]["brand_name"] if presets else None
    bid = presets[0].get("brand_id") if presets else None
    d = _diag_demo(cat_key, bname, bid)
    html_out = render.render_home(d, snap, item, _load_week_status())
    return Response(html_out, mimetype="text/html; charset=utf-8")


@app.route("/b/<cat_key>/<path:brand_slug>")
def brand_page(cat_key, brand_slug):
    item = _demo_item(cat_key)
    if not item:
        cat = _cat_by_key.get(cat_key)
        return Response(render.render_fallback(cat_key=cat_key, kind="brand", slug=_safe_unquote(brand_slug), cat=cat),
                        status=200, mimetype="text/html; charset=utf-8")
    snap = _demo_snapshots[cat_key]
    name, bid = _resolve_brand_from_slug(cat_key, brand_slug)
    d = _diag_demo(cat_key, name, bid)
    b = d["meta"]["brand"]
    # 정식 슬러그로 301 (예: 별칭으로 들어온 경우)
    if b.get("id"):
        canon = render.slugify(b["name"])
        if _safe_unquote(brand_slug) != canon:
            return redirect(f"/b/{cat_key}/{urllib.parse.quote(canon, safe='')}", code=301)
    html_out = render.render_brand(d, snap, item, cat_key, render.slugify(b["name"]), _load_week_status())
    return Response(html_out, mimetype="text/html; charset=utf-8")


@app.route("/c/<cat_key>")
def category_page(cat_key):
    item = _demo_item(cat_key)
    if not item:
        cat = _cat_by_key.get(cat_key)
        return Response(render.render_fallback(cat_key=cat_key, kind="category", cat=cat), status=200, mimetype="text/html; charset=utf-8")
    snap = _demo_snapshots[cat_key]
    presets = item.get("presets") or []
    d = _diag_demo(cat_key, presets[0]["brand_name"] if presets else None, presets[0].get("brand_id") if presets else None)
    html_out = render.render_category(snap, item, d, cat_key)
    return Response(html_out, mimetype="text/html; charset=utf-8")


@app.route("/q/<slug>")
def question_page(slug):
    item = _demo_item()
    if item:
        snap = _demo_snapshots[item["category_key"]]
        qr = next((q for q in snap.get("question_results", []) if q.get("slug") == slug), None)
        if qr is not None:
            map_brands = []
            for p in (item.get("presets") or []):
                d = _diag_demo(item["category_key"], p["brand_name"], p.get("brand_id"))
                map_brands.append({"diag": d})
            html_out = render.render_question(snap, qr, item, slug, map_brands)
            return Response(html_out, mimetype="text/html; charset=utf-8")
    cat = _cat_by_key.get(render.DEFAULT_CAT) if item else None
    return Response(render.render_fallback(cat_key=render.DEFAULT_CAT, kind="question", cat=cat), status=404,
                    mimetype="text/html; charset=utf-8")


@app.route("/sitemap.xml")
def sitemap():
    item = _demo_item()
    urls: list[tuple[str, str]] = [(render.SITE + "/", "1.0"), (render.SITE + "/c/" + render.DEFAULT_CAT, "0.9")]
    if item:
        cat_key = item["category_key"]
        snap = _demo_snapshots[cat_key]
        for p in (item.get("presets") or []):
            urls.append((render.SITE + render.brand_href(cat_key, p["brand_name"]), "0.9"))
        for r in snap["rankings"]["rows"][:30]:
            h = render.SITE + render.brand_href(cat_key, r["name"])
            if all(u != h for u, _ in urls):
                urls.append((h, "0.8"))
        for q in snap["questions"]:
            if q.get("status") == "active":
                urls.append((f"{render.SITE}/q/{urllib.parse.quote(q['slug'], safe='')}", "0.7"))
    body = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    wk = None
    for it in _demo_index:
        wk = it.get("week_start")
    for u, pri in urls:
        lu = f"<lastmod>{wk}</lastmod>" if wk else ""
        body.append(f"<url><loc>{u}</loc>{lu}<priority>{pri}</priority></url>")
    body.append("</urlset>")
    return Response("\n".join(body), mimetype="application/xml; charset=utf-8")


@app.route("/robots.txt")
def robots():
    txt = ("User-agent: *\nAllow: /\n\n"
           f"Sitemap: {render.SITE}/sitemap.xml\n")
    return Response(txt, mimetype="text/plain; charset=utf-8")


# ------------------------------------------------------------------ static / API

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
        "ssr_routes": ["/", "/b/<category>/<brand-slug>", "/c/<category>", "/q/<question-slug>"],
        "weekly_status": _load_week_status(),
    })


@app.route("/api/weekly")
def weekly():
    return jsonify({"ok": True, "status": _load_week_status()})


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
        "weekly_status": _load_week_status(),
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


@app.route("/api/plan/<cat_key>/<path:brand_slug>.ics")
def plan_ics(cat_key, brand_slug):
    item = _demo_item(cat_key)
    if not item:
        abort(404)
    name, bid = _resolve_brand_from_slug(cat_key, brand_slug)
    d = _diag_demo(cat_key, name, bid)
    b = d["meta"]["brand"]
    ics = render.build_ics(d, cat_key, render.slugify(b["name"]))
    fn = urllib.parse.quote(f"xray-plan-{render.slugify(b['name'])}.ics")
    return Response(ics, mimetype="text/calendar",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{fn}", "Cache-Control": "no-store"})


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
            return _error(400, "BRAND_REQUIRED", "브랜드명을 입력해 주세요."), 400
        t0 = time.time()
        result = _diag_demo(category_key, brand or None, brand_id)
        result["meta"]["elapsed_ms"] = int((time.time() - t0) * 1000)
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
    if request.path.startswith("/public/") or request.path.startswith("/og/"):
        return "Not found", 404
    return redirect("/", code=302)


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
