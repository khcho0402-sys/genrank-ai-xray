#!/usr/bin/env python3
"""AI 사각지대 X-Ray — 진단 엔진.

스냅샷(GenRank API v2 응답을 정리한 dict)과 브랜드명을 받아
진단 결과(dict)를 돌려준다. 외부 호출·LLM 없이 결정론적으로 동작한다.

스냅샷 스키마는 tools/build_demo.py 참고.
DEMO 모드와 LIVE 모드 모두 같은 스냅샷 스키마를 만들어 이 엔진에 넣는다.
"""
from __future__ import annotations

import re
from collections import defaultdict

# ---------------------------------------------------------------- labels

TYPE_KO = {
    "portal": "포털·블로그",
    "social": "소셜·영상",
    "community": "커뮤니티",
    "directory": "디렉토리·랭킹",
    "shopping": "쇼핑",
    "media": "미디어",
    "reference": "학술·레퍼런스",
    "public": "공공기관",
    "other": "브랜드·기타",
}

TYPE_ADVICE = {
    "portal": "검색 상위에 노출되는 블로그·포털 글",
    "social": "유튜브·쇼츠 같은 영상 콘텐츠",
    "community": "카페·커뮤니티·Q&A의 실제 대화",
    "directory": "영양제 랭킹·비교 디렉토리 등재 정보",
    "shopping": "네이버쇼핑·구글쇼핑 상품 페이지",
    "media": "의약일보 같은 기사형 리스트",
    "reference": "논문·학술 근거",
    "public": "공공기관·정부 자료",
    "other": "브랜드 공식몰·제품 페이지",
}

STATE_ORDER = {"blind": 0, "weak": 1, "mid": 2, "strong": 3}
STATE_KO = {"blind": "사각지대", "weak": "약함", "mid": "보통", "strong": "강함"}

# 제품명 분산(이름 쪼개짐) 계산에서 제외할 흔한 단어
VARIANT_STOP = {
    "드링크", "음료", "프로틴", "브랜드", "스포츠", "영양", "보충제", "제품", "뉴트리션", "랩스",
    "코리아", "짐", "스튜디오", "클리닉", "필라테스", "헬스장", "헬스", "다이어트", "영양제", "파우더",
}


# ---------------------------------------------------------------- helpers

def norm(s: str) -> str:
    return re.sub(r"[\s\-_:()·/.,'\"\[\]]", "", (s or "")).lower()


def question_keyword(text: str) -> str:
    t = (text or "").strip().rstrip("?？.").strip()
    t = re.sub(r"(추천해\s*줘|추천해줘|추천해 주세요|알려\s*줘|알려줘)$", "", t).strip()
    for a, b in (("헬스할 때", "헬스"), ("있어도 먹기 편한", ""), ("있어도 마시기 편한", ""),
                 ("먹기 좋은", ""), ("먹기 편한", ""), ("가장 좋은", ""), ("좋은", ""),
                 ("마시기 좋은", ""), ("찾는", "")):
        t = t.replace(a, b)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > 3 and t[-1] in "는은":
        t = t[:-1].strip()
    if len(t) > 3 and t[-1] in "을를":
        t = t[:-1].strip()
    return t or (text or "").strip()


def pct(x):
    return round(x * 100, 1)


def _has_batchim(word: str) -> bool:
    w = (word or "").strip()
    i = len(w) - 1
    while i >= 0 and w[i] in ")]}”\"'’>":
        i -= 1
    if i < 0:
        return False
    ch = w[i]
    if "가" <= ch <= "힣":
        return (ord(ch) - 0xAC00) % 28 != 0
    if ch.isdigit():
        return ch in "013678"
    if ch.isalpha():
        return ch.lower() not in "aeiouy"
    return False


def josa(word: str, kind: str) -> str:
    """받침에 맞는 조사 (eul: 을/를, eun: 은/는, i: 이/가, wa: 과/와)."""
    table = {"eul": ("을", "를"), "eun": ("은", "는"), "i": ("이", "가"), "wa": ("과", "와")}
    a, b = table[kind]
    return a if _has_batchim(word) else b


def hashtag(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]", "", s or "")


def clean_quote(s: str) -> str:
    """Strip markdown noise from an AI answer excerpt for display."""
    t = s or ""
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", t)
    t = t.replace("**", "").replace("__", "").replace("`", "")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def weighted_rate(mentions, trials, weight):
    return (mentions * weight) / (trials * weight) if trials else 0.0


# ---------------------------------------------------------------- entity lookup

def build_entity_directory(snap):
    """id -> {id, name, slug, aliases, rank, ranked}"""
    d = {}

    def put(eid, name, slug=None, rank=None, aliases=None):
        cur = d.get(eid)
        if cur is None:
            d[eid] = {"id": eid, "name": name, "slug": slug, "rank": rank, "aliases": list(aliases or [])}
        else:
            if name and (not cur["name"] or len(name) < len(cur["name"])):
                cur["name"] = name
            if slug and not cur.get("slug"):
                cur["slug"] = slug
            if rank is not None and cur.get("rank") is None:
                cur["rank"] = rank
            for a in (aliases or []):
                if a not in cur["aliases"]:
                    cur["aliases"].append(a)

    for r in snap["rankings"]["rows"]:
        put(r["id"], r["name"], r["slug"], r["rank"])
    for r in snap["matrix"]["rows"]:
        put(r["id"], r["name"], r["slug"], r.get("rank"))
    for qr in snap["question_results"]:
        for e in qr.get("entities", []):
            put(e["id"], e["name"], e.get("slug"))
        for resp in qr["responses"]:
            for e in resp.get("entities", []):
                put(e["id"], e["name"], e.get("slug"))
    for eid, ov in (snap.get("entity_overviews") or {}).items():
        put(eid, ov["name"], ov.get("slug"), None, ov.get("aliases"))
    return d


def resolve_brand(snap, brand_name=None, brand_id=None):
    directory = build_entity_directory(snap)
    if brand_id and brand_id in directory:
        e = directory[brand_id]
        return {"id": e["id"], "name": e["name"], "slug": e.get("slug"), "matched": True,
                "ranked": e.get("rank") is not None, "match_kind": "id"}
    q = norm(brand_name)
    if not q:
        return {"id": None, "name": brand_name or "", "slug": None, "matched": False, "ranked": False,
                "match_kind": "none"}
    # 1) exact on name / alias
    for e in directory.values():
        if norm(e["name"]) == q or any(norm(a) == q for a in e["aliases"]):
            return {"id": e["id"], "name": e["name"], "slug": e.get("slug"), "matched": True,
                    "ranked": e.get("rank") is not None, "match_kind": "exact"}
    # 2) containment (prefer ranked & shorter name)
    cands = []
    for e in directory.values():
        n = norm(e["name"])
        al = [norm(a) for a in e["aliases"]]
        if (len(q) >= 2 and (q in n or (len(n) >= 2 and n in q))) or any(len(q) >= 2 and (q in a or (len(a) >= 2 and a in q)) for a in al):
            cands.append(e)
    if cands:
        cands.sort(key=lambda e: (0 if e.get("rank") is not None else 1, e.get("rank") or 9999, len(e["name"])))
        e = cands[0]
        return {"id": e["id"], "name": e["name"], "slug": e.get("slug"), "matched": True,
                "ranked": e.get("rank") is not None, "match_kind": "contains"}
    return {"id": None, "name": brand_name.strip(), "slug": None, "matched": False, "ranked": False,
            "match_kind": "none"}


# ---------------------------------------------------------------- core build

def build_context(snap):
    """Pre-compute structures reused for any brand."""
    surfaces = sorted(snap["surfaces"], key=lambda s: -s["weight"])
    smap = {s["model_id"]: s for s in surfaces}
    wmap = {s["model_id"]: s["weight"] for s in surfaces}
    directory = build_entity_directory(snap)

    active_qs = [q for q in snap["questions"] if q["status"] == "active"]
    qmeta = {q["slug"]: q for q in active_qs}
    qr_by_slug = {qr["slug"]: qr for qr in snap["question_results"]}
    # keep original question order (search priority)
    active_slugs = [q["slug"] for q in active_qs if q["slug"] in qr_by_slug]

    # trials per (q, m) and mention table: mentions[(q,m)][entity_id]
    trials = {}
    mentions = defaultdict(dict)
    for slug in active_slugs:
        qr = qr_by_slug[slug]
        for c in qr["cells_4w"]["cells"]:
            key = (slug, c["m"])
            trials.setdefault(key, c["t"])
            if c["n"]:
                mentions[key][c["e"]] = c["n"]
    # make sure every (q,m) has a trials value
    for slug in active_slugs:
        for s in surfaces:
            trials.setdefault((slug, s["model_id"]), 4)

    return {
        "surfaces": surfaces, "smap": smap, "wmap": wmap, "directory": directory,
        "active_qs": active_qs, "qmeta": qmeta, "qr_by_slug": qr_by_slug, "active_slugs": active_slugs,
        "trials": trials, "mentions": mentions,
        "snap_matrix_rows": snap["matrix"]["rows"],
    }


def _brand_cells(ctx, entity_id):
    """(q,m) -> mentions for entity (0 if none)."""
    out = {}
    for slug in ctx["active_slugs"]:
        for s in ctx["surfaces"]:
            key = (slug, s["model_id"])
            out[key] = ctx["mentions"][key].get(entity_id, 0) if entity_id else 0
    return out


def _top_entities_for(ctx, key, n=3):
    mm = ctx["mentions"].get(key) or {}
    rows = sorted(mm.items(), key=lambda kv: -kv[1])[:n]
    return [{"id": eid, "name": ctx["directory"].get(eid, {}).get("name", eid), "mentions": m} for eid, m in rows]


def _question_leaders(ctx, slug, n=3):
    """'이 질문에서 AI가 가장 많이 부른 브랜드' — 가중 합산."""
    score = defaultdict(float)
    raw = defaultdict(int)
    for s in ctx["surfaces"]:
        key = (slug, s["model_id"])
        for eid, m in (ctx["mentions"].get(key) or {}).items():
            score[eid] += m * s["weight"]
            raw[eid] += m
    ranked = sorted(score.items(), key=lambda kv: -kv[1])[:n]
    return [{"id": eid, "name": ctx["directory"].get(eid, {}).get("name", eid),
             "mentions": raw[eid], "weighted": round(score[eid], 3)} for eid, _ in ranked]


def _surface_cited_domains(snap, model_id, n=5):
    counts = defaultdict(int)
    types = {}
    for qr in snap["question_results"]:
        for resp in qr["responses"]:
            if resp["model_id"] == model_id:
                for c in resp.get("citations", []):
                    counts[c["domain"]] += 1
                    types[c["domain"]] = c.get("type")
    rows = sorted(counts.items(), key=lambda kv: -kv[1])[:n]
    return [{"domain": d, "responses": c, "type": types.get(d)} for d, c in rows]


def _find_variants(ctx, brand, brand_mentions):
    """같은 브랜드·제품 이름을 공유하는 다른 엔티티(제품명 분산)를 찾는다.
    GenRank 순위는 엔티티별로 계산되므로, 합산치는 공식 순위가 아닌 참고치다."""
    if not brand.get("id"):
        return {"count": 0, "items": [], "tokens": []}
    toks = [t for t in re.split(r"[\s\-_/()·:.]+", brand["name"]) if len(t) >= 2 and t not in VARIANT_STOP]
    chosen = []
    ids = {}
    for t in toks:
        nt = norm(t)
        hits = [e for e in ctx["directory"].values() if nt in norm(e["name"])]
        if 2 <= len(hits) <= 30:
            chosen.append(t)
            for e in hits:
                ids[e["id"]] = e
    ids.pop(brand["id"], None)
    items = []
    for eid, e in ids.items():
        m = sum(ctx["mentions"][(q, s["model_id"])].get(eid, 0) for q in ctx["active_slugs"] for s in ctx["surfaces"])
        if m > 0 or e.get("rank"):
            items.append({"id": eid, "name": e["name"], "rank": e.get("rank"), "mentions": m})
    items.sort(key=lambda x: (-x["mentions"], x["rank"] or 9999))
    total = brand_mentions + sum(i["mentions"] for i in items)
    top_matrix = max((r["total"]["mentions"] for r in ctx["snap_matrix_rows"]), default=0)
    return {
        "tokens": chosen,
        "count": len(items),
        "items": items[:8],
        "family_mentions": total,
        "brand_mentions": brand_mentions,
        "top_single_entity_mentions": top_matrix,
    }


def _cite_profile_of_surface(snap, model_id):
    out = []
    for t in snap["citations"]["types"]:
        for bm in t["by_model"]:
            if bm["model_id"] == model_id and bm.get("answers"):
                out.append({"type": t["type"], "type_ko": TYPE_KO.get(t["type"], t["type"]),
                            "responses": bm["responses"], "answers": bm["answers"],
                            "share": round(bm["responses"] / bm["answers"], 3) if bm["answers"] else 0})
    out.sort(key=lambda x: -x["share"])
    return [x for x in out if x["responses"] > 0]


# ---------------------------------------------------------------- verdict

def _verdict(snap, ctx, brand, summary):
    b = brand["name"]
    n_q = len(ctx["active_slugs"])
    n_s = len(ctx["surfaces"])
    total_cells = n_q * n_s
    if not brand["matched"] or not brand["ranked"]:
        if brand["matched"]:
            lead = (f"‘{b}’{josa(b, 'eun')} 이 카테고리 GenRank 인덱스에 이름이 있지만 아직 순위권 밖이에요. "
                    f"4주간 {n_q}개 질문 × {n_s}개 AI 엔진, {total_cells}칸 측정에서 언급 {summary['mentions']}회"
                    f"({summary['presence_cells']}칸)뿐입니다.")
        else:
            lead = (f"‘{b}’{josa(b, 'eun')} 이 카테고리 GenRank 인덱스에 아직 없어요. "
                    f"4주간 {n_q}개 질문 × {n_s}개 AI 엔진, {total_cells}칸 측정에서 이름이 한 번도 불리지 않았습니다.")
    else:
        rk = brand["rank"]
        lead = (f"카테고리 순위는 {ctx['n_total_brands']}개 중 {rk}위. "
                f"그런데 {n_q}개 질문 × {n_s}개 AI 엔진, {total_cells}칸 중 이름이 불린 칸은 "
                f"{summary['presence_cells']}칸({pct(summary['presence_cells'] / total_cells)}%)뿐입니다.")
        if summary.get("top_question") and summary["top_question"]["share"] >= 0.6:
            tq = summary["top_question"]
            lead += (f" 노출 {summary['mentions']}회 중 {tq['mentions']}회({pct(tq['share'])}%)가 "
                     f"‘{tq['text']}’ 한 질문에 몰려 있어요.")
    if summary["blind_surface_count"]:
        bs = summary["blind_surfaces"][0]
        lead += (f" 비중이 가장 큰 {bs['name']}({pct(bs['weight'])}%)는 "
                 f"{summary['trials_per_surface']}번 측정에서 {b}{josa(b, 'eul')} 0번 불렀습니다.")
    elif summary["blind_question_count"]:
        lead += f" 이름이 빠진 질문이 {summary['blind_question_count']}/{n_q}개입니다."
    return lead


# ---------------------------------------------------------------- actions

def _action_blind_surface(snap, ctx, brand, surf, cited_domains, top_question_detail):
    w = pct(surf["weight"])
    doms = ", ".join(f"{d['domain']}({d['responses']}회)" for d in cited_domains[:4]) or "공식 제품 페이지·인증 DB"
    ev = [f"{surf['name']}가 이 카테고리에서 인용한 도메인: {doms}"]
    if top_question_detail:
        ev.append(f"실제 답변 발췌 — ‘{top_question_detail['question']}’: “{clean_quote(top_question_detail['quote'])}”")
    steps = [
        "자사몰·판매처 제품 상세페이지 맨 위에 ‘사실 블록’ 6줄을 넣는다 (아래 초안).",
        "수치는 실제 제품 표기 기준으로만 채운다. 과장·효능 표현은 넣지 않는다.",
        "같은 블록을 스마트스토어·네이버쇼핑·쿠팡 상세 상단에도 그대로 복사한다.",
        "페이지 하단에 질문 3개짜리 FAQ를 넣고 FAQPage 구조화 데이터를 붙인다.",
    ]
    draft = (
        f"■ {brand['name']} 제품 페이지 상단 ‘사실 블록’ 초안\n"
        f"· 1회 제공량: [ ]g · 단백질 [ ]g · 당류 [ ]g\n"
        f"· 단백질 1g당 가격: [ ]원 (정가 [ ]원 / [ ]g 기준)\n"
        f"· 원료·인증: [유청/식물성 구분] · [NSF / Informed Sport / HACCP / 해당 없음]\n"
        f"· 유당·소화: [유당 함량/락토프리 여부]\n"
        f"· 추천 섭취: 1일 [ ]회, [ ]g을 물 [ ]ml에\n"
        f"· 공식 구매처: [자사몰 URL] · [네이버쇼핑 URL]\n"
        f"\n[FAQ]\n"
        f"Q. {brand['name']}{josa(brand['name'], 'eun')} 어떤 사람에게 맞나요?\n"
        f"A. [운동 목적·하루 단백질 목표에 맞춰 2문장으로]\n"
        f"Q. 단백질 1g당 가격은 얼마인가요?\n"
        f"A. [ ]원입니다. [비교 기준 1문장]\n"
        f"Q. 다른 제품과 무엇이 다른가요?\n"
        f"A. [원료·인증·용량 중 실제로 다른 점 1가지만, 수치와 함께]"
    )
    return {
        "id": f"surface-{surf['model_id'].split('/')[-1]}",
        "priority": "P1",
        "channel": "공식몰·판매처 제품 페이지",
        "title": f"{surf['name']}가 믿는 건 공식 페이지 — 제품 페이지에 ‘AI가 읽는 사실 블록’ 넣기",
        "hours": 1,
        "target": {"type": "surface", "id": surf["model_id"], "name": surf["name"],
                   "label": f"엔진 가중치 {w}% · 4주 0회 언급"},
        "why": (f"{surf['name']}는 이 카테고리의 비중이 {w}%로 가장 큰 엔진인데, {brand['name']}{josa(brand['name'], 'eun')} "
                f"{snap['question_results'][0]['cells_4w']['to_week']} 기준 4주간 0회 언급됐어요. "
                f"이 엔진은 블로그가 아니라 공식 제품 페이지와 인증 DB를 인용합니다."),
        "evidence": ev,
        "steps": steps,
        "draft": {"label": "제품 페이지에 붙일 사실 블록 + FAQ", "text": draft},
    }


def _action_question_gap(snap, ctx, brand, q, q_detail, priority):
    kw = question_keyword(q["text"])
    leaders = q_detail["leaders"]
    lead_txt = ", ".join(f"{l['name']}({l['mentions']}회)" for l in leaders[:3]) or "뚜렷한 1위 없음"
    # best cited blog / portal example
    portal_example = None
    for d in snap["citations"]["domains"]:
        if d["type"] in ("portal", "media", "other") and d.get("urls"):
            for u in d["urls"]:
                if u.get("title") and portal_example is None:
                    portal_example = (d["domain"], u["title"])
    ev = [f"‘{q['text']}’ 4주 측정 {q_detail['trials']}회 중 {brand['name']} 언급 {q_detail['brand_mentions']}회"]
    ev.append(f"같은 질문에서 많이 불린 브랜드: {lead_txt}")
    if portal_example:
        ev.append(f"실제로 인용된 글 제목 예시: “{portal_example[1]}” ({portal_example[0]})")
    score = q.get("search_score")
    if score is not None:
        ev.append(f"질문 검색 관심도 점수 {score}/100 (기준: {q.get('basis') or '-'})")
    steps = [
        "제목과 첫 문단에 질문 문장을 거의 그대로 넣는다.",
        "브랜드 4~5개를 [단백질 g · 1g당 가격 · 인증 · 유당 여부] 비교표로 정리한다.",
        "비교 기준 옆에 공신력 있는 출처(학회·공공기관·기사) 링크를 단다.",
        "글 끝에 내 제품의 위치와 공식 구매처 링크를 적는다.",
        "같은 내용을 스마트스토어 상세·FAQ에 3줄 요약으로 복사한다.",
    ]
    draft = (
        f"■ 네이버 블로그 초안\n"
        f"제목: {kw} 총정리 — [브랜드 4개] 단백질 함량·가격 비교표 (2026)\n"
        f"\n"
        f"첫 문단: “{q['text']}”로 검색하는 분들이 가장 많이 헷갈리는 건 [실제로 헷갈리는 기준 1개]. "
        f"가격표만 보고 고르면 [흔한 실수]가 생겨요. 이 글에서는 [기준 3개]로 비교했습니다.\n"
        f"\n"
        f"1. 한눈에 비교표 — [브랜드 A·B·{brand['name']}] × 1회 단백질 g / 단백질 1g당 가격 / 인증 / 유당\n"
        f"2. {kw} 고르는 기준 3가지\n"
        f"   - 기준①: [ ]   - 기준②: [ ]   - 기준③: [ ]\n"
        f"3. {brand['name']}{josa(brand['name'], 'eun')} 이런 경우에 고르세요 — [상황 2가지]\n"
        f"4. 자주 묻는 질문 3개 (본문 아래 FAQ가 그대로 답이 됩니다)\n"
        f"   Q1. {q['text']}\n"
        f"   A1. [2~3문장, 수치 포함]\n"
        f"   Q2. {kw}, 하루에 얼마나 먹나요?\n"
        f"   A2. [제품 표기 기준으로]\n"
        f"   Q3. {brand['name']}{josa(brand['name'], 'eun')} 어디서 사나요?\n"
        f"   A3. [공식 구매처 URL]\n"
        f"5. 정리 + 공식 구매처 링크\n"
        f"\n"
        f"# {hashtag(kw)} #{hashtag(brand['name'])} #[대표제품키워드]"
    )
    return {
        "id": f"question-{q['slug']}",
        "priority": priority,
        "channel": "네이버 블로그",
        "title": f"‘{kw}’ 질문 답변에 들어가기 — 비교글 1편",
        "hours": 1,
        "target": {"type": "question", "id": q["slug"], "text": q["text"],
                   "label": f"이 질문 4주 언급 {q_detail['brand_mentions']}회 · 1위 {leaders[0]['name'] if leaders else '-'}"},
        "why": (f"질문 ‘{q['text']}’에서 {brand['name']}{josa(brand['name'], 'eun')} 4주 동안 {q_detail['brand_mentions']}번 불렸어요. "
                + (f"같은 질문에서 {leaders[0]['name']}{josa(leaders[0]['name'], 'i')} {leaders[0]['mentions']}번 불렸습니다." if leaders else "4주 동안 한 번도 불리지 않았어요.")),
        "evidence": ev,
        "steps": steps,
        "draft": {"label": "네이버 블로그 초안 (제목·목차·FAQ·해시태그)", "text": draft},
    }


def _action_shopping(snap, ctx, brand, surf_profile_rows):
    dom = "product.shopping.naver.com"
    ans = next((a for a in snap["citations"]["answers"] if a["model_id"] == "serpapi/naver-ai-mode"), None)
    ev = []
    if ans:
        ev.append(f"네이버 AI 탭: 이 카테고리 {ans['answers']}개 답변 중 {ans['cited_answers']}개가 출처를 인용 — 대부분 {dom}")
    q = next((q for q in ctx["active_qs"] if "가성비" in q["text"]), None)
    kw = question_keyword(q["text"]) if q else "가성비"
    draft = (
        f"■ 네이버쇼핑 상품명·속성 초안\n"
        f"상품명(앞쪽 30자에 키워드): {brand['name']} [제품명] {kw.replace('스포츠 ', '')} [핵심 스펙] [용량]g\n"
        f"  예) {brand['name']} [제품명] 가성비 프로틴 [단백질 1회 20g] [용량]g\n"
        f"속성/태그: [가성비] [유당불내증] [크레아틴] [단백질보충제] [헬스보충제]\n"
        f"상세 첫 3줄: 1회 단백질 [ ]g · 단백질 1g당 [ ]원 · 인증 [ ]\n"
        f"리뷰 요청 문구(구매자에게):\n"
        f"  “{brand['name']} 드셔보시고 [맛·소화·가성비] 중 어떤 점이 제일 좋았는지 한 줄만 남겨주세요. "
        f"다음 제품 만들 때 그대로 반영하겠습니다.”"
    )
    return {
        "id": "shopping-naver",
        "priority": "P2",
        "channel": "네이버쇼핑 상품 페이지",
        "title": "네이버 AI 탭은 쇼핑 상품만 본다 — 상품명 앞쪽·속성 키워드 정리",
        "hours": 0.5,
        "target": {"type": "surface", "id": "serpapi/naver-ai-mode", "name": "Naver AI Tab",
                   "label": "질문 6/6 답변에서 product.shopping.naver.com 인용"},
        "why": (f"네이버 AI 탭(가중치 {pct(ctx['wmap'].get('serpapi/naver-ai-mode', 0))}%)은 이 카테고리 6개 질문 "
                f"6개 답변 모두에서 product.shopping.naver.com만 인용했어요. 상품명 첫머리와 속성에 질문 키워드가 없으면 고를 수가 없습니다."),
        "evidence": ev + ["질문 키워드 후보: " + ", ".join(question_keyword(q["text"]) for q in ctx["active_qs"][:4])],
        "steps": [
            "상품명 앞쪽 20~30자 안에 질문 키워드 1개 + 대표 스펙 1개를 넣는다.",
            "속성·태그에 질문에 나온 표현(예: 가성비, 유당불내증, 크레아틴)을 그대로 적는다.",
            "상세 첫 3줄에 사실 블록(1회 함량·1g당 가격·인증)을 복사한다.",
            "최근 구매자 10명에게 한 줄 리뷰를 요청한다 (아래 문구).",
        ],
        "draft": {"label": "상품명·속성·리뷰 요청 문구", "text": draft},
    }


def _action_community(snap, ctx, brand):
    # find cited community answers in question responses (count answers, not urls)
    urls = []
    dom_counts = defaultdict(int)
    for qr in snap["question_results"]:
        for resp in qr["responses"]:
            seen_dom = set()
            for c in resp.get("citations", []):
                if c.get("type") == "community" and c.get("url"):
                    if c["domain"] not in seen_dom:
                        dom_counts[c["domain"]] += 1
                        seen_dom.add(c["domain"])
                    if c["url"] not in [u["url"] for u in urls]:
                        urls.append({"url": c["url"], "domain": c["domain"], "title": c.get("title") or "",
                                     "question": qr["text"], "model_id": resp["model_id"]})
    # prefer Q&A pages (a-ha.io) as the example
    urls.sort(key=lambda u: (0 if u["domain"].endswith("a-ha.io") else 1))
    top = sorted(dom_counts.items(), key=lambda kv: -kv[1])[:3]
    ex = urls[0] if urls else None
    total = sum(dom_counts.values())
    ev = ["커뮤니티 출처 인용: " + ", ".join(f"{d}({c}개 답변)" for d, c in top)]
    if ex:
        ev.append(f"실제 인용된 글: “{ex['title'] or ex['question']}” — {ex['url']}")
    if len(urls) > 1:
        ev.append("다른 인용 글: " + " / ".join(u["url"] for u in urls[1:3]))
    draft = (
        f"■ 커뮤니티 답변 초안 (광고 티 안 나게)\n"
        f"1문단 — 공감: “[질문자 상황] 저도 그때 [같은 고민] 했어요.”\n"
        f"2문단 — 내가 비교해 본 기준: “1회 단백질 g, 1g당 가격, 유당 여부를 먼저 봤어요.”\n"
        f"3문단 — 실제 사용: “{brand['name']} [제품명]{josa('[제품명]', 'eun')} [수치/상황 1가지]가 좋았어요.”\n"
        f"4문단 — 주의점 한 줄: “[단점·주의사항]” → 광고 냄새를 줄이고 신뢰를 얻는 문장\n"
        f"※ 링크는 본문에 1개만. 질문 하나당 답변 하나만."
    )
    return {
        "id": "community-answer",
        "priority": "P3",
        "channel": "커뮤니티·Q&A",
        "title": "AI가 인용하는 커뮤니티 질문에 실제 경험 답변 달기",
        "hours": 0.5,
        "target": {"type": "type", "id": "community", "name": "커뮤니티", "label": f"커뮤니티 답변 인용 {total}건"},
        "why": (f"이 카테고리 AI 답변에서 커뮤니티 글이 {total}건 인용됐어요. 비중은 작지만 "
                f"질문이 1~2개로 좁아서 답변 1개가 그 질문의 답변에 들어갈 수 있어요."),
        "evidence": ev,
        "steps": [
            "위 실제 인용된 질문 링크를 연다.",
            "질문자 상황에 맞는 경험·수치 위주로 4문단 답변을 쓴다.",
            "브랜드명은 1회만, 링크도 1개만 넣는다.",
            "답변 후 2주 뒤 해당 질문이 AI 답변에 인용되는지 다시 진단한다.",
        ],
        "draft": {"label": "커뮤니티 답변 초안", "text": draft},
    }


def _action_video(snap, ctx, brand):
    # youtube cited answers per surface (an answer counts once even if it cites several clips)
    yt = {m: 0 for m in ctx["wmap"]}
    for qr in snap["question_results"]:
        for resp in qr["responses"]:
            if any(c.get("domain") in ("youtube.com", "www.youtube.com", "m.youtube.com") for c in resp.get("citations", [])):
                yt[resp["model_id"]] += 1
    top_models = sorted(yt.items(), key=lambda kv: -kv[1])[:2]
    ev = [f"youtube.com 인용 답변: " + ", ".join(f"{ctx['smap'][m]['name']} {c}개" for m, c in top_models if c > 0)]
    kw = question_keyword(ctx["active_qs"][0]["text"]) if ctx["active_qs"] else "보충제"
    draft = (
        f"■ 15초 세로 쇼츠 대본 (9:16)\n"
        f"0–3초 훅: “{kw}, AI한테 물어봤더니 [반전 1줄]?”\n"
        f"3–8초: 비교 화면 — {brand['name']} vs [경쟁 1개] · 1회 단백질 g / 1g당 가격 자막으로\n"
        f"8–12초: “내가 고른 기준은 딱 [기준]개” — 수치 자막 + 제품 클로즈업\n"
        f"12–15초: “더 자세한 비교표는 프로필 링크” + 출처 표기\n"
        f"캡션: {kw} 비교표는 고정댓글에 ⬇️\n"
        f"#헬스보충제 #프로틴 #크레아틴 #{hashtag(brand['name'])}"
    )
    return {
        "id": "video-shorts",
        "priority": "P2",
        "channel": "유튜브 쇼츠",
        "title": "쇼츠 1편: 질문을 그대로 훅으로 쓰는 15초 비교 컷",
        "hours": 1,
        "target": {"type": "type", "id": "social", "name": "소셜·영상", "label": "youtube.com 인용 상위"},
        "why": (f"youtube.com은 이 카테고리에서 답변 {sum(yt.values())}개에 인용됐어요. "
                f"특히 {', '.join(ctx['smap'][m]['name'] for m, c in top_models if c > 0)}가 자주 인용합니다."),
        "evidence": ev,
        "steps": [
            "훅 첫 문장에 실제 질문 문장을 넣는다.",
            "화면에는 숫자만 크게 (1회 단백질 g, 1g당 가격).",
            "설명란 첫 줄에 비교표 링크를 둔다.",
            "같은 영상을 인스타 릴스·틱톡에 그대로 올린다.",
        ],
        "draft": {"label": "쇼츠 15초 대본", "text": draft},
    }


def _action_directory(snap, ctx, brand):
    rows = []
    for d in snap["citations"]["domains"]:
        if d["type"] == "directory":
            rows.append(d)
    if not rows:
        return None
    d = rows[0]
    urls = [u for u in d.get("urls", []) if u.get("url")]
    ev = [f"{d['domain']} — {d['responses']}개 답변·{d['questions']}개 질문에서 인용 (인용 AI {d['models']}개)"]
    for u in urls[:2]:
        ev.append(f"인용 페이지: {(u.get('title') or '')[:60]} — {u['url']}")
    draft = (
        f"■ 디렉토리 등재 정보 점검 체크리스트\n"
        f"· 제품명 표기: {brand['name']} [제품명] [용량] — 통일\n"
        f"· 영양성분: 1회 [ ]g · 단백질 [ ]g · 칼로리 [ ]kcal\n"
        f"· 가격: [ ]원 (등재 시점 기준)\n"
        f"· 리뷰·평점이 비어 있으면 등록 요청 메일 1통\n"
        f"· 랭킹 상위 10개 제품과 비교했을 때 빠진 항목: [ ]"
    )
    return {
        "id": "directory-listing",
        "priority": "P3",
        "channel": TYPE_KO["directory"],
        "title": f"{d['domain']} 랭킹 페이지에 내 제품 정보 확인·보완",
        "hours": 0.5,
        "target": {"type": "type", "id": "directory", "name": "디렉토리·랭킹", "label": f"{d['responses']}개 답변에서 인용"},
        "why": (f"{d['domain']}{josa(d['domain'], 'eun')} {d['responses']}개 AI 답변에서 인용됐어요. "
                f"이런 랭킹 페이지에 내 제품 정보가 비어 있으면 AI가 비교표를 만들 때 빠집니다."),
        "evidence": ev,
        "steps": [
            "인용된 랭킹 페이지에서 내 제품이 있는지 검색한다.",
            "없으면 등록 문의 메일을 보낸다 (제품명·용량·가격·영양성분·판매 링크 첨부).",
            "있으면 가격·리뷰·성분 표기가 실제와 같은지 수정 요청한다.",
        ],
        "draft": {"label": "등재 정보 점검 체크리스트", "text": draft},
    }


# ---------------------------------------------------------------- main

def diagnose(snap, brand_name=None, brand_id=None, mode="demo", generated_at=None, quota=None):
    """스냅샷 → 진단 결과 dict."""
    from datetime import datetime, timezone, timedelta

    ctx = build_context(snap)
    directory = ctx["directory"]
    brand = resolve_brand(snap, brand_name, brand_id)
    surfaces = ctx["surfaces"]
    active_slugs = ctx["active_slugs"]
    qmeta = ctx["qmeta"]
    qr_by_slug = ctx["qr_by_slug"]

    rank_row = None
    if brand.get("id"):
        rank_row = next((r for r in snap["rankings"]["rows"] if r["id"] == brand["id"]), None)
        if rank_row:
            brand.update({"rank": rank_row["rank"], "score": rank_row["score"],
                          "previous_rank": rank_row.get("previous_rank")})
        brand["ranked"] = brand.get("rank") is not None
        ov = (snap.get("entity_overviews") or {}).get(brand["id"])
        if ov:
            brand["description"] = ov.get("description")
            brand["type"] = ov.get("type")
            brand["website"] = ov.get("website")
            brand["aliases"] = ov.get("aliases") or []
            brand["inclusion_rate_4w"] = (ov.get("score_summary") or {}).get("inclusion_rate_4w")
        if brand.get("previous_rank") and brand.get("rank"):
            brand["rank_delta"] = brand["previous_rank"] - brand["rank"]
    brand.setdefault("rank", None)
    brand.setdefault("score", None)
    brand.setdefault("previous_rank", None)
    ctx["n_total_brands"] = snap["rankings"]["total"]

    # --- benchmark: category #1 (or #2 when brand is #1)
    bench = None
    for r in snap["rankings"]["rows"]:
        if brand.get("id") and r["id"] == brand["id"]:
            continue
        bench = {"id": r["id"], "name": r["name"], "slug": r.get("slug"), "rank": r["rank"], "score": r["score"]}
        break
    bench_ov = (snap.get("entity_overviews") or {}).get(bench["id"]) if bench else None
    brand_ov = (snap.get("entity_overviews") or {}).get(brand.get("id")) if brand.get("id") else None

    # --- brand mention cells
    cells = _brand_cells(ctx, brand.get("id"))
    n_q, n_s = len(active_slugs), len(surfaces)
    total_cells = n_q * n_s

    mentions_total = sum(cells.values())
    trials_total = sum(ctx["trials"][(q, s["model_id"])] for q in active_slugs for s in surfaces)
    num = sum(cells[(q, s["model_id"])] * s["weight"] for q in active_slugs for s in surfaces)
    den = sum(ctx["trials"][(q, s["model_id"])] * s["weight"] for q in active_slugs for s in surfaces)
    vis = round(num / den * 100, 1) if den else 0.0

    presence_cells = sum(1 for v in cells.values() if v > 0)

    # --- heatmap
    hm_cells = []
    hm_surface_rows = []
    hm_question_cols = []

    per_q = {}
    for q in active_slugs:
        m_q = 0
        t_q = 0
        pres = 0
        blind_s = 0
        for s in surfaces:
            key = (q, s["model_id"])
            mn = cells[key]
            tr = ctx["trials"][key]
            m_q += mn
            t_q += tr
            if mn > 0:
                pres += 1
            else:
                blind_s += 1
            rate = mn / tr if tr else 0
            state = "blind" if mn == 0 else ("weak" if rate < 0.25 else ("mid" if rate < 0.5 else "strong"))
            qr = qr_by_slug[q]
            resp = next((r for r in qr["responses"] if r["model_id"] == s["model_id"]), None)
            top = ([{"name": e["name"], "rank": e.get("rank"), "id": e["id"]} for e in (resp or {}).get("entities", [])[:4]])
            cites = [c["domain"] for c in (resp or {}).get("citations", [])][:4]
            hm_cells.append({
                "q": q, "m": s["model_id"], "mentions": mn, "trials": tr, "rate": round(rate, 2),
                "state": state, "top": top, "citations": cites,
                "quote": (resp or {}).get("quote", ""), "resp_status": (resp or {}).get("status"),
            })
        leaders = _question_leaders(ctx, q, 3)
        per_q[q] = {"mentions": m_q, "trials": t_q, "presence_cells": pres, "blind_cells": blind_s, "leaders": leaders}
        qm = qmeta[q]
        hm_question_cols.append({
            "slug": q, "text": qm["text"], "keyword": question_keyword(qm["text"]),
            "status": qm["status"], "intent": qm.get("intent"), "topic": qm.get("topic"),
            "search_score": qm.get("search_score"), "basis": qm.get("basis"),
            "mentions": m_q, "trials": t_q, "rate": round(m_q / t_q, 3) if t_q else 0,
            "blind": m_q == 0, "presence_cells": pres,
            "leader": leaders[0] if leaders else None,
        })

    for s in surfaces:
        m_s = 0
        t_s = 0
        pres_q = 0
        for q in active_slugs:
            key = (q, s["model_id"])
            m_s += cells[key]
            t_s += ctx["trials"][key]
            if cells[key] > 0:
                pres_q += 1
        # top entity on this surface from matrix
        matrix = snap["matrix"]
        mx = None
        for row in matrix["rows"]:
            for c in row["cells"]:
                if c["model_id"] == s["model_id"] and (mx is None or c["mentions"] > mx["mentions"]):
                    mx = {"name": row["name"], "mentions": c["mentions"], "trials": c["trials"]}
        hm_surface_rows.append({
            "model_id": s["model_id"], "name": s["name"], "provider": s.get("provider"),
            "weight": s["weight"], "mentions": m_s, "trials": t_s,
            "rate": round(m_s / t_s, 3) if t_s else 0, "blind": m_s == 0,
            "presence_questions": pres_q,
            "top_entity": mx,
            "is_brand_leader": bool(mx and brand.get("name") and mx["name"] == brand.get("name")),
        })

    # --- summary
    blind_questions = [c for c in hm_question_cols if c["blind"]]
    blind_surfaces = [s for s in hm_surface_rows if s["blind"]]
    top_q = max(hm_question_cols, key=lambda c: c["mentions"]) if hm_question_cols else None
    summary = {
        "visibility_score": vis,
        "unweighted_rate": round(mentions_total / trials_total * 100, 1) if trials_total else 0.0,
        "mentions": mentions_total,
        "trials": trials_total,
        "presence_cells": presence_cells,
        "blind_cells": total_cells - presence_cells,
        "cells_total": total_cells,
        "blind_question_count": len(blind_questions),
        "blind_surface_count": len(blind_surfaces),
        "blind_questions": [{"slug": c["slug"], "text": c["text"], "keyword": c["keyword"],
                             "search_score": c["search_score"], "leader": c["leader"]} for c in blind_questions],
        "blind_surfaces": [{"model_id": s["model_id"], "name": s["name"], "weight": s["weight"]} for s in blind_surfaces],
        "trials_per_surface": trials_total // n_s if n_s else 0,
        "top_question": ({"slug": top_q["slug"], "text": top_q["text"], "keyword": top_q["keyword"],
                          "mentions": top_q["mentions"],
                          "share": round(top_q["mentions"] / mentions_total, 3) if mentions_total else 0}
                         if top_q and mentions_total else None),
        "concentration": round(top_q["mentions"] / mentions_total, 3) if top_q and mentions_total else 0,
    }
    summary["verdict"] = _verdict(snap, ctx, brand, summary)

    # --- gaps: questions
    gap_questions = []
    for c in hm_question_cols:
        pq = per_q[c["slug"]]
        leader = pq["leaders"][0] if pq["leaders"] else None
        gap_questions.append({
            "slug": c["slug"], "text": c["text"], "keyword": c["keyword"],
            "search_score": c["search_score"], "basis": c["basis"],
            "brand_mentions": pq["mentions"], "brand_trials": pq["trials"],
            "brand_rate": round(pq["mentions"] / pq["trials"], 3) if pq["trials"] else 0,
            "blind": pq["mentions"] == 0,
            "leader": leader,
            "delta": (leader["mentions"] - pq["mentions"]) if leader else None,
            "top_brands": pq["leaders"],
            "engine_split": [{
                "model_id": s["model_id"], "name": s["name"], "mentions": cells[(c["slug"], s["model_id"])],
                "trials": ctx["trials"][(c["slug"], s["model_id"])],
            } for s in surfaces],
        })

    # --- gaps: surfaces (with citation profile)
    gap_surfaces = []
    for s in hm_surface_rows:
        prof = _cite_profile_of_surface(snap, s["model_id"])
        doms = _surface_cited_domains(snap, s["model_id"], 6)
        gap_surfaces.append({
            **s,
            "source_types": prof,
            "cited_domains": doms,
        })

    # --- gaps: keywords
    keywords = []
    for g in gap_questions:
        keywords.append({"keyword": g["keyword"], "question_slug": g["slug"], "question_text": g["text"],
                         "covered": not g["blind"], "mentions": g["brand_mentions"],
                         "search_score": g["search_score"]})

    # --- gaps: sources
    cat_types = []
    total_answers = sum(a.get("answers", 0) for a in snap["citations"].get("answers", [])) or 1
    for t in snap["citations"]["types"]:
        resp = sum(m["responses"] for m in t["by_model"])
        cat_types.append({"type": t["type"], "type_ko": TYPE_KO.get(t["type"], t["type"]),
                          "responses": resp, "share": round(resp / total_answers, 3)})
    cat_types.sort(key=lambda x: -x["responses"])

    brand_doms = {s["domain"] for s in (brand_ov or {}).get("sources", [])}
    bench_doms = {s["domain"] for s in (bench_ov or {}).get("sources", [])}
    cat_domains = []
    for d in snap["citations"]["domains"]:
        url = next((u for u in d.get("urls", []) if u.get("url")), None)
        cat_domains.append({
            "domain": d["domain"], "type": d["type"], "type_ko": TYPE_KO.get(d["type"], d["type"]),
            "responses": d["responses"], "questions": d["questions"], "models": d["models"],
            "share": round(d["responses"] / total_answers, 3),
            "by_model": [{"model_id": m["model_id"], "responses": m["responses"]} for m in d.get("by_model", [])],
            "url": url,
            "brand_cited": d["domain"] in brand_doms,
            "benchmark_cited": d["domain"] in bench_doms,
        })

    leader_only = [{"domain": s["domain"], "type": s["type"], "type_ko": TYPE_KO.get(s["type"], s["type"]),
                    "answers": s["answers"]} for s in (bench_ov or {}).get("sources", [])
                   if s["domain"] not in brand_doms]
    leader_sources = [{"domain": s["domain"], "type": s["type"], "type_ko": TYPE_KO.get(s["type"], s["type"]),
                       "answers": s["answers"]} for s in (bench_ov or {}).get("sources", [])]
    brand_sources = [{"domain": s["domain"], "type": s["type"], "type_ko": TYPE_KO.get(s["type"], s["type"]),
                      "answers": s["answers"]} for s in (brand_ov or {}).get("sources", [])]

    # co-mentions
    co = {"brand": (brand_ov or {}).get("co_mentions", [])[:8],
          "benchmark": (bench_ov or {}).get("co_mentions", [])[:8]}
    if not co["brand"] and brand.get("id"):
        # fallback: graph edges
        nm = {n["id"]: n["name"] for n in snap["graph"]["nodes"]}
        nbr = defaultdict(int)
        for e in snap["graph"]["edges"]:
            if e["a"] == brand["id"]:
                nbr[e["b"]] += e["answers"]
            elif e["b"] == brand["id"]:
                nbr[e["a"]] += e["answers"]
        co["brand"] = [{"id": k, "name": nm.get(k, k), "answers": v}
                       for k, v in sorted(nbr.items(), key=lambda kv: -kv[1])[:8]]

    trend = None
    if brand_ov:
        tr = next((t for t in brand_ov.get("trend", []) if t["category_key"] == snap["category_key"]), None)
        if tr:
            trend = {"category_name": tr.get("category_name"), "points": tr.get("points", [])}

    bench_trend = None
    if bench_ov:
        tr = next((t for t in bench_ov.get("trend", []) if t["category_key"] == snap["category_key"]), None)
        if tr:
            bench_trend = {"category_name": tr.get("category_name"), "points": tr.get("points", [])}

    gaps = {
        "questions": gap_questions,
        "surfaces": gap_surfaces,
        "keywords": keywords,
        "sources": {
            "category_types": cat_types,
            "category_domains": cat_domains,
            "leader_only_domains": leader_only,
            "leader_sources": leader_sources,
            "brand_sources": brand_sources,
            "answers": snap["citations"].get("answers", []),
            "week_start": snap["citations"].get("week_start"),
        },
        "co_mentions": co,
        "trend": trend,
        "benchmark_trend": bench_trend,
        "variants": _find_variants(ctx, brand, mentions_total),
    }

    # --- question details (for "AI가 실제로 뭐라고 했나")
    q_details = []
    for c in hm_question_cols:
        q = c["slug"]
        qm = qmeta[q]
        qr = qr_by_slug[q]
        pq = per_q[q]
        per_model = []
        for s in surfaces:
            resp = next((r for r in qr["responses"] if r["model_id"] == s["model_id"]), None)
            key = (q, s["model_id"])
            per_model.append({
                "model_id": s["model_id"], "name": s["name"], "weight": s["weight"],
                "brand_mentions": cells[key], "trials": ctx["trials"][key],
                "top": [{"name": e["name"], "rank": e.get("rank")} for e in (resp or {}).get("entities", [])[:4]],
                "citations": [{"domain": x.get("domain"), "title": x.get("title") or "", "url": x.get("url"),
                               "type": x.get("type")} for x in (resp or {}).get("citations", [])[:5]],
                "quote": (resp or {}).get("quote", ""), "status": (resp or {}).get("status"),
            })
        q_details.append({
            "slug": q, "text": qm["text"], "keyword": c["keyword"], "intent": qm.get("intent"),
            "topic": qm.get("topic"), "status": qm["status"], "search_score": qm.get("search_score"),
            "brand_mentions": pq["mentions"], "trials": pq["trials"],
            "leaders": pq["leaders"], "blind": pq["mentions"] == 0,
            "per_model": per_model,
            "engine_blind_count": sum(1 for m in per_model if m["brand_mentions"] == 0),
        })

    # --- actions
    actions = []
    # 1) blind surface (biggest weight)
    if blind_surfaces:
        bs = blind_surfaces[0]
        doms = _surface_cited_domains(snap, bs["model_id"], 6)
        # a question where this surface named nobody (or where brand is blind) — for a quote
        qd = None
        for q in q_details:
            pm = next((m for m in q["per_model"] if m["model_id"] == bs["model_id"]), None)
            if pm and pm.get("quote") and (q["blind"] or not pm["top"]):
                qd = {"question": q["text"], "quote": pm["quote"][:210]}
                if not pm["top"]:
                    break
        actions.append(_action_blind_surface(snap, ctx, brand, bs, doms, qd))

    # 2) top blind questions by search score
    bqs = [g for g in gap_questions if g["blind"]]
    bqs.sort(key=lambda g: (-(g["search_score"] or 0), g["slug"]))
    for i, g in enumerate(bqs[:2]):
        q = qmeta[g["slug"]]
        qd = next(d for d in q_details if d["slug"] == g["slug"])
        actions.append(_action_question_gap(snap, ctx, brand, q, qd, "P1" if i == 0 else "P2"))

    # 3) shopping (Naver AI Tab) if brand weak there or generally
    nt = next((s for s in hm_surface_rows if s["model_id"] == "serpapi/naver-ai-mode"), None)
    nb = next((s for s in hm_surface_rows if s["model_id"] == "serpapi/naver-ai-overview"), None)
    if nt or nb:
        actions.append(_action_shopping(snap, ctx, brand, []))

    # 4) video / community / directory
    if any(d["domain"] in ("youtube.com",) for d in cat_domains):
        actions.append(_action_video(snap, ctx, brand))
    act_com = _action_community(snap, ctx, brand)
    if act_com and sum(1 for d in cat_domains if d["type"] == "community") > 0:
        actions.append(act_com)
    act_dir = _action_directory(snap, ctx, brand)
    if act_dir:
        actions.append(act_dir)

    # number them
    for i, a in enumerate(actions, 1):
        a["rank"] = i

    meta = {
        "generated_at": generated_at or datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
        "mode": mode,
        "language": snap.get("language", "ko"),
        "category": {
            "key": snap["category"]["key"], "name_ko": snap["category"]["name_ko"],
            "name_en": snap["category"].get("name_en"), "level": snap["category"].get("level"),
            "parent_key": snap["category"].get("parent_key"), "brands": snap["rankings"]["total"],
            "questions": n_q, "retired_questions": len(snap["questions"]) - n_q,
        },
        "week": snap.get("week") or {},
        "window_4w": snap["question_results"][0]["cells_4w"] if snap["question_results"] else None,
        "brand": brand,
        "benchmark": bench,
        "allocation": {
            "surfaces": [{"model_id": s["model_id"], "name": s["name"], "provider": s.get("provider"),
                          "weight": s["weight"]} for s in surfaces],
            "questions": [{"slug": q["slug"], "text": q["text"], "keyword": question_keyword(q["text"]),
                           "status": q["status"]} for q in ctx["active_qs"]],
        },
        "attribution": "Source: GenRank.com",
        "source_note": "GenRank.com API v2 데이터를 가공한 진단 결과입니다. GenRank.com의 공식 입장이나 보증이 아닙니다.",
        "quota": quota,
    }

    return {
        "meta": meta,
        "summary": summary,
        "heatmap": {
            "surfaces": hm_surface_rows,
            "questions": hm_question_cols,
            "cells": hm_cells,
            "states": STATE_KO,
        },
        "gaps": gaps,
        "actions": actions,
        "question_details": q_details,
    }


# ---------------------------------------------------------------- CLI

if __name__ == "__main__":
    import argparse
    import json
    import os

    ap = argparse.ArgumentParser()
    ap.add_argument("brand", nargs="?")
    ap.add_argument("--brand-id")
    ap.add_argument("--snapshot", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--brief", action="store_true")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    snap_path = args.snapshot or os.path.join(here, "data", "demo", "snapshot_products-health-sports-nutrition.json")
    snap = json.load(open(snap_path, encoding="utf-8"))
    res = diagnose(snap, args.brand, args.brand_id, mode="demo")
    if args.out:
        json.dump(res, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if args.brief or not args.out:
        s = res["summary"]
        print("brand:", res["meta"]["brand"]["name"], "rank:", res["meta"]["brand"].get("rank"))
        print("visibility:", s["visibility_score"], "% | mentions", s["mentions"], "/", s["trials"],
              "| presence cells", s["presence_cells"], "/", s["cells_total"])
        print("blind questions:", s["blind_question_count"], "| blind surfaces:", [x["name"] for x in s["blind_surfaces"]])
        print("verdict:", s["verdict"])
        for a in res["actions"]:
            print(f"  [{a['priority']}] {a['channel']} · {a['title']}")
