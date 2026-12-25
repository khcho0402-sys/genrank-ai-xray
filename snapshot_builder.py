#!/usr/bin/env python3
"""GenRank API v2 응답(원본 dict)을 X-Ray 스냅샷으로 정리한다.

DEMO 캐시(tools/build_demo.py)와 LIVE 모드(server.py)가 같은 함수를 쓴다.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))


def trim_quote(text, limit=260):
    """AI 답변의 첫 문장 몇 개만 발췌용으로 남긴다. 마크다운 링크는 라벨만."""
    if not text:
        return ""
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", text)
    t = t.replace("**", "").replace("__", "").replace("`", "")
    t = " ".join(t.split())
    if len(t) <= limit:
        return t
    cut = t[:limit]
    for sep in (". ", "다. ", "요. ", "? ", "! "):
        i = cut.rfind(sep)
        if i > limit * 0.55:
            return cut[: i + len(sep)].strip()
    return cut.rstrip() + "…"


def _overview_subset(d):
    e = d["entity"]
    return {
        "id": e["id"], "slug": e["slug"], "name": e["name"], "type": e.get("type"),
        "website": e.get("website"), "aliases": e.get("aliases") or [],
        "description": e.get("description"),
        "score_summary": e.get("score_summary"),
        "site": e.get("site"),
        "categories": [{"key": c["key"], "name_ko": c["name_ko"], "rank": c["rank"], "total": c["total"],
                        "mentions_4w": c.get("mentions_4w"), "questions": c.get("questions")}
                       for c in d.get("categories", [])],
        "questions": [{
            "slug": q["slug"], "text": q["text"], "inclusion_rate_4w": q.get("inclusion_rate_4w"),
            "mean_rank": q.get("mean_rank"),
            "models": [{"model_id": m["model_id"], "trials": m["trials"], "mentions": m["mentions"],
                        "mean_rank": m.get("mean_rank")} for m in q["models"]],
        } for q in d.get("questions", [])],
        "co_mentions": [{"id": c["id"], "slug": c.get("slug"), "name": c["name"], "answers": c["answers"]}
                        for c in d.get("co_mentions", [])],
        "sources": [{"domain": s["domain"], "type": s["type"], "answers": s["answers"],
                     "questions": s.get("questions"), "surfaces": s.get("surfaces")}
                    for s in d.get("sources", [])],
        "trend": [{"category_key": tr["category"]["key"], "category_name": tr["category"]["name_ko"],
                   "points": tr["points"]} for tr in d.get("trend", [])],
    }


def build_snapshot(raw: dict) -> dict:
    """raw keys: category_summary, rankings, matrix, questions, citations, graph,
    qresults, models, runs(optional), overviews(list of /entities/{id}/overview payloads)."""
    rankings = raw["rankings"]
    matrix = raw["matrix"]
    questions = raw["questions"]
    citations = raw["citations"]
    graph = raw["graph"]
    qresults = raw["qresults"]
    models = raw["models"]
    runs = raw.get("runs")
    cat = raw["category_summary"]

    surfaces = [{
        "model_id": m["model_id"], "name": m["name"], "provider": m["provider"],
        "weight": m["weight"], "web_search": m.get("web_search"), "collection": m.get("collection"),
    } for m in models["models"]]
    surfaces.sort(key=lambda s: -s["weight"])

    q_list = []
    for q in questions["questions"]:
        rk = q.get("rank") or {}
        q_list.append({
            "slug": q["slug"], "text": q["text"], "status": q["status"],
            "intent": q.get("intent"), "topic": q.get("topic"),
            "first_measured_week": q.get("first_measured_week"),
            "weeks_measured": q.get("weeks_measured"),
            "search_score": rk.get("score"), "basis": rk.get("basis"),
            "search_component": rk.get("search_component"),
            "estimate_component": rk.get("estimate_component"),
            "estimates": q.get("estimates") or [],
        })

    qr = []
    for r in qresults["results"]:
        resp = []
        for x in r["responses"]:
            resp.append({
                "model_id": x["model_id"], "status": x["status"],
                "measured_at": x.get("measured_at"),
                "entities": [{"id": e["id"], "slug": e.get("slug"), "name": e["name"], "rank": e["rank"]}
                             for e in (x.get("entities") or [])],
                "citations": [{"url": c.get("url"), "domain": c.get("domain"), "title": c.get("title"),
                               "type": c.get("type")} for c in (x.get("citations") or [])],
                "quote": trim_quote(x.get("response_text")),
            })
        cells = []
        for c in r["cells_4w"]["cells"]:
            row = {"e": c["entity_id"], "m": c["model_id"], "t": c["trials"], "n": c["mentions"]}
            if c.get("mean_rank") is not None:
                row["r"] = c["mean_rank"]
            cells.append(row)
        qr.append({
            "slug": r["question"]["slug"], "text": r["question"]["text"],
            "intent": r["question"].get("intent"), "topic": r["question"].get("topic"),
            "week_start": r["week_start"],
            "responses": resp,
            "cells_4w": {"from_week": r["cells_4w"]["from_week"], "to_week": r["cells_4w"]["to_week"],
                         "cells": cells},
            "entities": [{"id": e["id"], "slug": e.get("slug"), "name": e["name"]} for e in r["entities"]],
        })

    doms = []
    for d in citations["domains"]:
        doms.append({
            "domain": d["domain"], "type": d["type"], "responses": d["responses"],
            "questions": d["questions"], "models": d["models"],
            "by_model": [{"model_id": m["model_id"], "responses": m["responses"],
                          "questions": m["questions"], "answers": m["answers"]} for m in d["by_model"]],
            "urls": [{"url": u.get("url"), "title": u.get("title") or "", "responses": u.get("responses")}
                     for u in (d.get("urls") or [])[:3]],
        })
    types = []
    for t in citations["types"]:
        types.append({
            "type": t["type"],
            "by_model": [{"model_id": m["model_id"], "responses": m["responses"],
                          "questions": m["questions"], "answers": m["answers"]} for m in t["by_model"]],
        })

    overviews = {}
    for d in raw.get("overviews") or []:
        sub = _overview_subset(d)
        overviews[sub["id"]] = sub

    week = {"week_start": rankings["week_start"], "previous_week": rankings.get("previous_week"),
            "methodology_version": rankings.get("methodology_version"), "run_status": None}
    if runs and runs.get("runs"):
        lr = runs["runs"][0]
        if lr.get("week_start") == rankings["week_start"]:
            week["run_status"] = lr.get("status")

    return {
        "snapshot_version": 1,
        "language": raw.get("language", "ko"),
        "built_at": datetime.now(KST).isoformat(timespec="seconds"),
        "source": "GenRank.com API v2 (docs 2.13.1) — Source: GenRank.com",
        "category_key": cat["key"],
        "category": {
            "key": cat["key"], "name_ko": cat["name_ko"], "name_en": cat.get("name_en"),
            "level": cat.get("level"), "parent_key": cat.get("parent_key"),
            "questions": cat.get("questions"), "brands": cat.get("brands"),
            "leaders": [{"id": l["id"], "slug": l.get("slug"), "name": l["name"], "score": l.get("score")}
                        for l in (cat.get("leaders") or [])],
        },
        "week": week,
        "surfaces": surfaces,
        "rankings": {
            "total": rankings["total"],
            "rows": [{"id": x["id"], "slug": x["slug"], "name": x["name"], "rank": x["rank"],
                      "score": x["score"], "previous_rank": x.get("previous_rank")}
                     for x in rankings["rankings"]],
        },
        "matrix": {
            "window": matrix.get("window"),
            "surfaces": [{"model_id": s["model_id"], "name": s["name"], "weight": s["weight"]}
                         for s in matrix["surfaces"]],
            "rows": [{
                "id": x["id"], "slug": x["slug"], "name": x["name"], "rank": x.get("rank"),
                "cells": [{"model_id": c["model_id"], "trials": c["trials"], "mentions": c["mentions"]}
                          for c in x["cells"]],
                "total": x["total"],
            } for x in matrix["rows"]],
        },
        "questions": q_list,
        "question_results": qr,
        "citations": {
            "week_start": citations.get("week_start"), "weeks": (citations.get("weeks") or [])[:6],
            "answers": citations.get("answers", []), "types": types, "domains": doms,
        },
        "graph": {
            "window": graph.get("window"),
            "nodes": [{"id": n["id"], "slug": n["slug"], "name": n["name"], "rank": n["rank"],
                       "answers": n["answers"]} for n in graph["nodes"]],
            "edges": graph["edges"],
            "sources": graph["sources"],
        },
        "entity_overviews": overviews,
    }
