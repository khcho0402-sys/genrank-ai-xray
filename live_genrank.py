#!/usr/bin/env python3
"""GenRank API v2 실시간 호출로 X-Ray 스냅샷을 만든다 (LIVE 모드).

- API 키는 서버 환경변수 GENRANK_API_KEY 에서만 읽는다. 클라이언트로 내려보내지 않는다.
- 한 번의 진단에 대략 11~19건(질문 수에 따라)을 쓴다.
  한도: 분당 30건 · 하루 1,000건 · 월 10,000건 (일요일은 하루 100건).
"""
from __future__ import annotations

import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

from snapshot_builder import build_snapshot

BASE = "https://www.genrank.com/api/v2"
TIMEOUT = 40


class GenRankError(Exception):
    def __init__(self, status: int, code: str, message: str, retry_after=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.retry_after = retry_after


class Quota:
    """마지막 응답의 한도 헤더를 기억한다."""

    def __init__(self):
        self.data = {}

    def update(self, headers):
        for k, src in (("per_minute", "X-RateLimit-Limit"), ("minute_remaining", "X-RateLimit-Remaining"),
                       ("day_limit", "X-Quota-Limit"), ("day_remaining", "X-Quota-Remaining"),
                       ("month_limit", "X-Quota-Month-Limit"), ("month_remaining", "X-Quota-Month-Remaining"),
                       ("stale", "X-GenRank-Stale")):
            v = headers.get(src)
            if v is not None:
                self.data[k] = v


def api_key() -> str:
    return os.environ.get("GENRANK_API_KEY", "").strip()


def api_get(path: str, params: dict | None = None, quota: Quota | None = None):
    key = api_key()
    if not key:
        raise GenRankError(503, "LIVE_KEY_MISSING", "서버에 GENRANK_API_KEY가 설정되지 않아 실시간 모드를 쓸 수 없습니다.")
    qs = urllib.parse.urlencode(params or {})
    url = f"{BASE}{urllib.parse.quote(path, safe='/')}" + (f"?{qs}" if qs else "")
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {key}",
        "Accept": "application/json",
        "User-Agent": "genrank-xray/1.0 (GenRank hackathon dev track)",
    })
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as r:
            body = r.read()
            if quota is not None:
                quota.update(dict(r.headers))
            return json.loads(body.decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read()
        if quota is not None:
            quota.update(dict(e.headers))
        code, msg, retry = "UPSTREAM_ERROR", f"GenRank API 오류 ({e.code})", None
        try:
            j = json.loads(body.decode("utf-8"))
            code = j.get("code") or code
            msg = j.get("error") or msg
            retry = j.get("retry_after_seconds") or e.headers.get("Retry-After")
        except Exception:  # noqa: BLE001
            pass
        raise GenRankError(e.code, code, msg, retry)
    except TimeoutError as e:
        raise GenRankError(504, "UPSTREAM_TIMEOUT",
                           "GenRank API 응답이 40초를 넘어 요청을 끊었습니다. 잠시 뒤 다시 시도해 주세요.")
    except Exception as e:  # noqa: BLE001
        if "timed out" in str(e).lower() or "timeout" in str(e).lower():
            raise GenRankError(504, "UPSTREAM_TIMEOUT",
                               "GenRank API 응답이 40초를 넘어 요청을 끊었습니다. 잠시 뒤 다시 시도해 주세요.")
        raise GenRankError(502, "UPSTREAM_UNREACHABLE", f"GenRank API에 연결하지 못했습니다: {e}")


_MODELS_CACHE = {"ts": 0.0, "data": None}


def get_models(language="ko", quota=None):
    now = time.time()
    if _MODELS_CACHE["data"] is not None and now - _MODELS_CACHE["ts"] < 3600:
        return _MODELS_CACHE["data"]
    data = api_get("/models", {"language": language}, quota=quota)
    _MODELS_CACHE.update({"ts": now, "data": data})
    return data


def _search_entity(brand_name: str, language="ko", quota=None):
    if not brand_name or len(brand_name.strip()) < 2:
        return None
    res = api_get("/entities/search", {"q": brand_name.strip(), "language": language, "limit": "5"}, quota=quota)
    ents = res.get("entities") or []
    if not ents:
        return None
    import re

    def n(s):
        return re.sub(r"[\s\-_:()·/.,'\"\[\]]", "", (s or "")).lower()

    q = n(brand_name)
    for e in ents:
        if n(e["name"]) == q or any(n(a) == q for a in (e.get("aliases") or [])):
            return e
    return ents[0]


def build_live_snapshot(category_key: str, brand_name: str | None = None, brand_id: str | None = None,
                        language: str = "ko", max_questions: int = 8):
    """GenRank API를 호출해 스냅샷(dict)과 호출 요약을 돌려준다."""
    quota = Quota()
    calls = {"count": 0}

    def get(path, params=None):
        calls["count"] += 1
        return api_get(path, params, quota=quota)

    cat_detail = get(f"/categories/{category_key}", {"language": language})
    cat = cat_detail["category"]

    rankings = get(f"/categories/{category_key}/rankings", {"language": language, "limit": "50"})
    questions = get(f"/categories/{category_key}/questions", {"language": language, "limit": "200"})

    active = [q for q in questions.get("questions", []) if q.get("status") == "active"]
    active.sort(key=lambda q: (-((q.get("rank") or {}).get("score") or 0)))
    active = active[:max_questions]
    if not active:
        raise GenRankError(422, "NO_ACTIVE_QUESTIONS",
                           "이 카테고리에는 측정 중인 활성 질문이 없어 진단할 수 없습니다.")

    # brand entity
    ent = None
    if brand_id:
        ent = {"id": brand_id, "name": brand_name or brand_id, "slug": None}
    elif brand_name:
        ent = _search_entity(brand_name, language, quota=quota)

    matrix_params = {"language": language, "limit": "15"}
    if ent and ent.get("id"):
        matrix_params["pin"] = ent["id"]
    matrix = get(f"/categories/{category_key}/matrix", matrix_params)

    slugs = ",".join(q["slug"] for q in active)
    calls["count"] += len(active)  # /questions/results 는 질문 수만큼 일일 한도를 쓴다
    qresults = api_get("/questions/results", {"slugs": slugs, "language": language}, quota=quota)

    citations = get(f"/categories/{category_key}/citations", {"language": language, "limit": "20", "urls": "3"})
    graph = get(f"/categories/{category_key}/graph", {"language": language, "nodes": "20", "domains": "10"})
    models = get_models(language, quota=quota)

    overviews = []
    ids = []
    if ent and ent.get("id"):
        ids.append(ent["id"])
    if rankings.get("rankings"):
        leader_id = rankings["rankings"][0]["id"]
        if leader_id not in ids:
            ids.append(leader_id)
    for eid in ids[:2]:
        try:
            overviews.append(get(f"/entities/{eid}/overview", {"language": language}))
        except GenRankError as e:
            if e.status in (404, 410):
                continue
            raise

    # brand summary for the snapshot (category object from /categories/{key})
    raw = {
        "language": language,
        "category_summary": cat,
        "rankings": rankings,
        "matrix": matrix,
        "questions": {"questions": questions.get("questions", [])},
        "citations": citations,
        "graph": graph,
        "qresults": qresults,
        "models": models,
        "overviews": overviews,
    }
    snap = build_snapshot(raw)
    live_meta = {
        "calls": calls["count"],
        "requests": calls["count"] - max(0, len(active) - 1),
        "quota": dict(quota.data),
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "entity_found": ent,
        "questions_measured": len(active),
    }
    return snap, live_meta
