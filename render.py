#!/usr/bin/env python3
"""AI 사각지대 X-Ray — 서버 렌더링(SSR) 페이지.

검색엔진과 AI 심사위원은 자바스크립트를 실행하지 않고 배포 페이지의 첫 HTML을 읽는다.
그래서 첫 화면(above the fold)의 진단 수치, 36칸 히트맵, 갭 분석, 실행 카드, 2주 캘린더를
모두 서버에서 HTML로 그려 넣는다. 브랜드·카테고리·질문마다 따로 열리는 주소
(/b/…, /c/…, /q/…)를 만들고, 페이지마다 제목·설명·og:image를 따로 단다.
모든 데이터 블록 옆에는 그 숫자가 나온 GenRank.com 페이지 링크를 붙인다.

JS(public/app.js)는 이 HTML 위에 상호작용(칸 클릭·점령 시뮬레이터·복사·체크·실시간 진단)만 얹는다.
"""
from __future__ import annotations

import html
import json
import re
import urllib.parse
from datetime import datetime, timedelta, timezone

import analysis

KST = timezone(timedelta(hours=9))
SITE = "https://genrank-ai-xray.vercel.app"
GR = "https://www.genrank.com/ko-kr"
GR_ROOT = "https://www.genrank.com"
REPO = "https://github.com/khcho0402-sys/genrank-ai-xray"
DEFAULT_CAT = "products-health-sports-nutrition"
DEFAULT_BRAND_SLUG = "빙그레-더단백-드링크"

WEEKDAY_KO = ["월", "화", "수", "목", "금", "토", "일"]

TYPE_KO = {
    "portal": "포털·블로그", "social": "소셜·영상", "community": "커뮤니티",
    "directory": "디렉토리·랭킹", "shopping": "쇼핑", "media": "미디어",
    "reference": "학술·레퍼런스", "public": "공공기관", "other": "브랜드·기타",
}


# ---------------------------------------------------------------- helpers

def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def att(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def _norm(s: str) -> str:
    return re.sub(r"[\s\-_:()·/.,'\"\[\]]", "", (s or "")).lower()


def slugify(name: str) -> str:
    s = (name or "").strip().lower()
    s = re.sub(r"[^0-9a-z가-힣]+", "-", s)
    return s.strip("-") or "brand"


def pc(x, d=1) -> str:
    try:
        return f"{float(x) * 100:.{d}f}%"
    except Exception:  # noqa: BLE001
        return "-"


def today_kst() -> datetime:
    return datetime.now(KST)


def fmt_date(d: datetime) -> str:
    return f"{d.strftime('%Y-%m-%d')} ({WEEKDAY_KO[d.weekday()]})"


def iso_date(d: datetime) -> str:
    return d.strftime("%Y%m%d")


def next_measure_date(week_start: str) -> str:
    """측정주(일요일 날짜) 다음 측정주 일요일."""
    try:
        y, m, dd = (int(x) for x in week_start.split("-"))
        base = datetime(y, m, dd, tzinfo=KST)
        return fmt_date(base + timedelta(days=7))
    except Exception:  # noqa: BLE001
        return "-"


# ---------------------------------------------------------------- GenRank.com links

def gr_cat(key: str) -> str:
    return f"{GR}/c/{urllib.parse.quote(key, safe='-')}"


def gr_q(slug: str) -> str:
    return f"{GR}/q/{urllib.parse.quote(slug, safe='-')}"


def gr_e(slug: str) -> str:
    return f"{GR}/e/{urllib.parse.quote(slug, safe='')}"


def gr_sources() -> str:
    return f"{GR}/sources"


def gr_method() -> str:
    return f"{GR_ROOT}/methodology"


def ext(url: str, label: str, cls: str = "gr-ext") -> str:
    return f'<a class="{cls}" href="{att(url)}" target="_blank" rel="noopener">{esc(label)}</a>'


def build_entity_maps(snap: dict) -> dict:
    """id → {id, name, slug}, 이름(정규화) → 엔티티, 슬러그 → 순위행."""
    by_id: dict[str, dict] = {}
    by_name: dict[str, dict] = {}
    slug_to_row: dict[str, dict] = {}

    def put(eid, name, slug=None, rank=None):
        if not eid and not name:
            return None
        e = by_id.get(eid) if eid else None
        if e is None:
            e = {"id": eid, "name": name, "slug": slug, "rank": rank}
            if eid:
                by_id[eid] = e
        else:
            if slug and not e.get("slug"):
                e["slug"] = slug
            if rank is not None and e.get("rank") is None:
                e["rank"] = rank
            if name and not e.get("name"):
                e["name"] = name
        if name:
            by_name.setdefault(_norm(name), e)
        if slug:
            slug_to_row.setdefault(slug.lower(), e)
        if name:
            slug_to_row.setdefault(slugify(name), e)
        return e

    for r in (snap.get("rankings", {}).get("rows") or []):
        put(r.get("id"), r.get("name"), r.get("slug"), r.get("rank"))
    for qr in (snap.get("question_results") or []):
        for resp in (qr.get("responses") or []):
            for en in (resp.get("entities") or []):
                put(en.get("id"), en.get("name"), en.get("slug"))
    for n in ((snap.get("graph") or {}).get("nodes") or []):
        put(n.get("id"), n.get("name"), n.get("slug"))
    for ov_id, ov in (snap.get("entity_overviews") or {}).items():
        put(ov_id, ov.get("name"), ov.get("slug"))
    return {"by_id": by_id, "by_name": by_name, "slug_to_row": slug_to_row}


def entity_url(maps: dict, eid: str | None = None, name: str | None = None) -> str | None:
    e = maps["by_id"].get(eid) if eid else None
    if e is None and name:
        e = maps["by_name"].get(_norm(name))
    if e and e.get("slug"):
        return gr_e(e["slug"])
    return None


def brand_href(cat_key: str, name: str) -> str:
    return f"/b/{urllib.parse.quote(cat_key, safe='-')}/{urllib.parse.quote(slugify(name), safe='')}"


# ---------------------------------------------------------------- small pieces

LOGO_SVG = """<svg width="26" height="26" viewBox="0 0 26 26" fill="none" aria-hidden="true">
        <rect x="1" y="1" width="24" height="24" rx="7" fill="#0B3D74"/>
        <path d="M7 6.5l12 13M19 6.5l-12 13" stroke="#fff" stroke-width="2" stroke-linecap="round"/>
        <circle cx="13" cy="13" r="3.1" fill="#0B3D74" stroke="#F3F0E9" stroke-width="1.8"/>
      </svg>"""


def topbar(active: str = "") -> str:
    def nav(href, label, key):
        cls = ' class="is-on"' if active == key else ""
        return f'<a{cls} href="{href}">{esc(label)}</a>'

    return f"""<header class="topbar">
  <div class="topbar-inner">
    <a class="logo" href="/" aria-label="AI 사각지대 X-Ray 홈">
      {LOGO_SVG}
      <span class="logo-name">AI 사각지대 X-Ray</span>
      <span class="logo-sub">by 루덴</span>
    </a>
    <nav class="top-nav" aria-label="주요 메뉴">
      {nav("/", "진단서", "home")}
      {nav("/c/" + DEFAULT_CAT, "카테고리", "cat")}
      {nav("/#methodology", "방법론", "method")}
    </nav>
    <div class="topbar-right">
      <div class="mode-switch" role="tablist" aria-label="데이터 모드">
        <button id="mode-demo" class="mode-btn is-active" role="tab" aria-selected="true" type="button">데모 데이터</button>
        <button id="mode-live" class="mode-btn" role="tab" aria-selected="false" type="button">실시간 API</button>
      </div>
      <a class="top-link" href="{REPO}" target="_blank" rel="noopener">GitHub</a>
    </div>
  </div>
</header>"""


def diag_form(cat_name: str, brand_name: str, cat_hint: str, brand_hint: str) -> str:
    return f"""<div class="form-strip card" id="diag-card">
  <div class="fs-head">
    <h2 id="diag-title">다른 업종·브랜드도 같은 잣대로 진단</h2>
    <p>업종은 GenRank 한국어 인덱스 카테고리 622개 중에서 고릅니다. 브랜드가 인덱스에 없어도 36칸 전부 ‘사각지대’로 진단됩니다.</p>
  </div>
  <form id="diag-form" class="diag-form" autocomplete="off" novalidate>
    <div class="field">
      <label for="cat-input">업종 · 카테고리</label>
      <input id="cat-input" list="cat-list" placeholder="예: 스포츠 영양 보충제" required value="{att(cat_name)}">
      <datalist id="cat-list"></datalist>
      <p class="hint" id="cat-hint">{esc(cat_hint)}</p>
    </div>
    <div class="field">
      <label for="brand-input">내 브랜드 (또는 경쟁사)</label>
      <input id="brand-input" list="brand-list" placeholder="예: 빙그레 더:단백" required value="{att(brand_name)}">
      <datalist id="brand-list"></datalist>
      <p class="hint" id="brand-hint">{esc(brand_hint)}</p>
    </div>
    <button type="submit" class="btn-primary" id="submit-btn">
      <span id="submit-label">사각지대 진단하기</span>
      <svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M4 10h11M11 5l5 5-5 5" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
    </button>
  </form>
  <div class="presets">
    <span class="presets-label">바로 열어 보는 진단서 (별도 주소)</span>
    <div class="preset-chips" id="preset-chips">{{presets}}</div>
  </div>
</div>"""


def preset_chips(demo: dict) -> str:
    out = []
    for p in (demo.get("presets") or []):
        out.append(f'<a class="chip" href="{att(brand_href(demo["category_key"], p["brand_name"]))}"><span class="chip-k">{esc(p["label"].split(" (")[0])}</span> {esc("(" + p["label"].split(" (", 1)[1] if " (" in p["label"] else "")}</a>')
    return "".join(out)


def method_card(d: dict, snap: dict, week_status: dict | None = None) -> str:
    m = d["meta"]
    week = m["week"]
    cats = m["category"]
    ws = week_status or {}
    refreshed = ws.get("last_refresh_at") or "-"
    next_w = next_measure_date(week["week_start"])
    return f"""<section id="methodology" class="method card">
  <h3>이 진단서의 숫자는 어디서 왔나</h3>
  <div class="method-grid">
    <div class="mbox">
      <h5>01 · 데이터</h5>
      <p>GenRank.com 공개 API v2의 한국어 인덱스(측정주 {esc(week["week_start"])}, 방법론 v{esc(week["methodology_version"])})를 그대로 읽습니다. 카테고리 순위, 질문별·엔진별 4주 언급 수, AI 답변이 인용한 출처, 함께 언급된 브랜드, 최근 1주 실제 답변 발췌를 씁니다.</p>
    </div>
    <div class="mbox">
      <h5>02 · 점수</h5>
      <p>AI 가시성 점수는 엔진 가중치로 가중한 노출률입니다. 질문별·엔진별 언급 수를 그 엔진의 측정 횟수로 나눠 가중 평균합니다.</p>
      <div class="formula">Σ(언급 × 엔진 가중치) / Σ(측정 × 엔진 가중치) × 100</div>
    </div>
    <div class="mbox">
      <h5>03 · 해석</h5>
      <p>사각지대 히트맵·갭 분석·처방·점령 시뮬레이터는 이 점수와 원본 데이터에서 규칙 기반으로 계산한 <b>해석</b>입니다. 대괄호 <b>[ ]</b>가 있는 초안은 실제 제품 수치로 채워 넣는 틀입니다.</p>
    </div>
  </div>
  <div class="method-grid method-grid-2">
    <div class="mbox">
      <h5>04 · 매주 자동 갱신</h5>
      <p>GenRank.com 주간 측정이 끝나는 <b>일요일 밤</b> 다음 <b>월요일 06:00(KST)</b>에 GitHub Actions(<code>.github/workflows/weekly-refresh.yml</code> → <code>tools/weekly_refresh.py</code>)가 새 측정주를 확인합니다. 새 주가 나오면 이 페이지가 읽는 스냅샷의 순위·언급 수를 다시 받아 저장하고, 화면 숫자와 ‘측정주’가 함께 바뀝니다. 다음 측정주: <b>{esc(next_w)}</b> · 마지막 자동 확인: <b>{esc(refreshed)}</b>.</p>
    </div>
    <div class="mbox">
      <h5>05 · 원본 링크</h5>
      <p>화면의 모든 숫자 옆에 그 숫자가 나온 GenRank.com 페이지를 붙였습니다. {ext(gr_cat(cats["key"]), f"GenRank.com · {cats['name_ko']} 지수")} · {ext(gr_sources(), "GenRank.com · AI가 인용한 출처")} · {ext(gr_method(), "GenRank.com 방법론")}. 실시간 모드는 서버(Flask)가 같은 API를 호출해 같은 스냅샷 구조로 바꿉니다(키는 서버 환경변수에만 있고 응답·화면에 노출되지 않습니다).</p>
    </div>
  </div>
  <div class="method-foot">
    <b>출처: GenRank.com</b> · 데이터 이용은 GenRank.com 약관 제3조에 따라 출처를 표기합니다. 이 화면은 GenRank.com 데이터를 가공한 진단 리포트이며, GenRank.com의 공식 입장이나 보증이 아닙니다. 순위·점수·언급 수는 GenRank.com의 원래 값을 바꾸지 않고 그대로 보여줍니다.
  </div>
</section>"""


# ---------------------------------------------------------------- heatmap

def _pick_default_cell(d: dict) -> dict | None:
    cells = d["heatmap"]["cells"]
    w = {s["model_id"]: s["weight"] for s in d["heatmap"]["surfaces"]}
    score = {q["slug"]: (q.get("search_score") or 0) for q in d["heatmap"]["questions"]}
    blind = [c for c in cells if c["state"] == "blind"]
    pool = blind[:] if blind else cells[:]
    pool.sort(key=lambda c: ((len(c.get("top") or []) == 0), w.get(c["m"], 0), score.get(c["q"], 0)), reverse=True)
    return pool[0] if pool else None


def heatmap_table(d: dict, maps: dict) -> str:
    hm = d["heatmap"]
    questions, surfaces, cells = hm["questions"], hm["surfaces"], hm["cells"]
    cmap = {(c["q"], c["m"]): c for c in cells}
    brand = d["meta"]["brand"]
    head = ['<thead><tr><th class="hm-corner">AI 엔진 <small>가중치</small></th>']
    for q in questions:
        head.append(
            f'<th class="hm-q"><button type="button" data-q="{att(q["slug"])}" title="{att(q["text"])}">'
            f'<span class="q-kw">{esc(q["keyword"])}</span>'
            f'<span class="q-score {"hot" if (q.get("search_score") or 0) >= 50 else ""}">관심 {q["search_score"] if q.get("search_score") is not None else "-"}</span>'
            f'</button><span class="q-links"><a href="/q/{urllib.parse.quote(q["slug"], safe="")}">질문 진단</a>'
            f'{ext(gr_q(q["slug"]), "GenRank")}</span></th>')
    head.append('<th class="hm-total">합계</th></tr></thead>')

    body = []
    for sf in surfaces:
        tds = []
        for q in questions:
            c = cmap.get((q["slug"], sf["model_id"])) or {"mentions": 0, "trials": 4, "state": "blind"}
            title = f'{q["text"]} · {sf["name"]} · {c["mentions"]}/{c["trials"]}'
            tds.append(
                f'<td><button type="button" class="cell state-{c["state"]}" data-q="{att(q["slug"])}" data-m="{att(sf["model_id"])}" '
                f'title="{att(title)}" aria-label="{att(title)}">{c["mentions"]}<small>/{c["trials"]}</small></button></td>')
        top = sf.get("top_entity")
        if top:
            url = entity_url(maps, name=top["name"])
            nm = (f'<a href="{att(url)}" target="_blank" rel="noopener">{esc(top["name"])}</a>' if url else esc(top["name"]))
            top_txt = f'1위 {nm} {top["mentions"]}회' + (" (나)" if brand.get("id") and top["name"] == brand.get("name") else "")
        else:
            top_txt = ""
        blind_tag = '<span class="tag coral" style="padding:1px 6px;font-size:10.5px">사각지대</span>' if sf.get("blind") else ""
        body.append(
            f'<tr><th class="hm-s {"is-blind" if sf.get("blind") else ""}">'
            f'<span class="sname">{esc(sf["name"])}</span>'
            f'<div class="smeta"><span class="wbar"><i style="width:{round(sf["weight"] * 100)}%"></i></span>'
            f'<span class="wpct">{round(sf["weight"] * 100)}%</span>{blind_tag}</div>'
            f'<div class="srank">{top_txt}</div></th>'
            f'{"".join(tds)}'
            f'<td class="hm-rowtotal {"is-blind" if sf.get("blind") else ""}">{sf["mentions"]}/{sf["trials"]}</td></tr>')
    cols = '<col class="col-s">' + "".join("<col>" for _ in questions) + '<col class="col-t">'
    return f'<table class="heatmap"><colgroup>{cols}</colgroup>{"".join(head)}<tbody>{"".join(body)}</tbody></table>'


def sim_gain(d: dict, q: str, m: str) -> float:
    """이 칸을 4/4로 채우면 오르는 AI 가시성 점수(가정)."""
    hm = d["heatmap"]
    w = {s["model_id"]: s["weight"] for s in hm["surfaces"]}
    den = sum(c["trials"] * w.get(c["m"], 0) for c in hm["cells"])
    c = next((x for x in hm["cells"] if x["q"] == q and x["m"] == m), None)
    if not c or not den:
        return 0.0
    return (c["trials"] - c["mentions"]) * w.get(m, 0) / den * 100


def cell_detail(d: dict, maps: dict, q_slug: str, m_id: str) -> str:
    hm = d["heatmap"]
    q = next((x for x in hm["questions"] if x["slug"] == q_slug), None)
    sf = next((x for x in hm["surfaces"] if x["model_id"] == m_id), None)
    c = next((x for x in hm["cells"] if x["q"] == q_slug and x["m"] == m_id), None)
    if not q or not sf or not c:
        return ""
    brand = d["meta"]["brand"]
    tops = c.get("top") or []
    cites = []
    for x in (c.get("citations") or []):
        if x not in cites:
            cites.append(x)
    top_html = ""
    if tops:
        lis = []
        for i, t in enumerate(tops):
            url = entity_url(maps, eid=t.get("id"), name=t.get("name"))
            is_mine = brand.get("id") and t.get("id") == brand.get("id")
            nm = f'<span class="rname {"is-brand" if is_mine else ""}">{esc(t["name"])}{" (내 브랜드)" if is_mine else ""}</span>'
            gl = f' {ext(url, "GenRank ↗", "gr-mini")}' if url else ""
            lis.append(f'<li><span class="rk">{t.get("rank") or i + 1}</span>{nm}{gl}</li>')
        top_html = f'<ol class="rank-list">{"".join(lis)}</ol>'
    else:
        top_html = (f'<p class="cd-empty">이 엔진은 이 질문에서 브랜드를 한 명도 부르지 않았어요.'
                    f'{" 그래서 위 칸이 사각지대입니다." if c["mentions"] == 0 else ""}</p>')
    if cites:
        chips = "".join('<span class="cite-chip">' + esc(x) + '</span>' for x in cites)
        cite_html = '<div class="cite-chips">' + chips + '</div>'
    else:
        cite_html = '<p class="cd-empty">이 답변은 출처를 인용하지 않았어요.</p>'
    quote_html = ""
    if c.get("quote"):
        quote_html = (f'<blockquote class="quote"><span class="qsrc">실제 답변 발췌 · {esc(sf["name"])} · ‘{esc(q["text"])}’ · 최근 1주 (GenRank.com 측정)</span>'
                      f'{esc(analysis.clean_quote(c["quote"]))}</blockquote>')
    gain = sim_gain(d, q_slug, m_id)
    add_btn = (f'<button type="button" class="btn-ghost sim-add" data-q="{att(q_slug)}" data-m="{att(m_id)}">'
               f'점령 대상에 넣기 · 4/4 채우면 +{gain:.1f}점</button>')
    return f"""
      <div class="cd-head">
        <div>
          <div class="cd-q">질문 · <a href="/q/{urllib.parse.quote(q["slug"], safe="")}">{esc(q["text"])}</a> {ext(gr_q(q["slug"]), "GenRank.com에서 이 질문 보기 ↗", "gr-ext")}</div>
          <h4 class="cd-title">{esc(q["keyword"])} <span style="font-weight:600;color:var(--muted);font-size:14px">× {esc(sf["name"])}</span></h4>
          <div class="cd-sub">엔진 가중치 {round(sf["weight"] * 100)}% · 4주 측정 {c["trials"]}회 중 내 브랜드 언급 {c["mentions"]}회 · 질문 검색 관심도 {q.get("search_score") if q.get("search_score") is not None else "-"}</div>
        </div>
        <div class="cd-mstat"><span class="tag {"coral" if c["mentions"] == 0 else "teal"}">{"사각지대" if c["mentions"] == 0 else f"노출 {c['mentions']}/{c['trials']}"}</span>{add_btn}</div>
      </div>
      <div class="cd-grid">
        <div class="cd-box"><h5>이 엔진이 이 질문에서 고른 브랜드</h5>{top_html}</div>
        <div class="cd-box"><h5>이 답변이 인용한 출처 <a class="gr-mini" href="{att(gr_sources())}" target="_blank" rel="noopener">GenRank 출처 지수 ↗</a></h5>{cite_html}</div>
      </div>
      {quote_html}"""


def sim_section(d: dict) -> str:
    base = float(d["summary"]["visibility_score"])
    sel = _pick_default_cell(d)
    example = ""
    if sel:
        q = next((x for x in d["heatmap"]["questions"] if x["slug"] == sel["q"]), None)
        sf = next((x for x in d["heatmap"]["surfaces"] if x["model_id"] == sel["m"]), None)
        g = sim_gain(d, sel["q"], sel["m"])
        if q and sf:
            example = (f'예: 가중치가 가장 큰 사각지대 <b>{esc(sf["name"])}({round(sf["weight"] * 100)}%) × ‘{esc(q["text"])}’</b>을 '
                       f'4주 중 4번 모두 부르게 만들면 <b>{base:.1f} → {min(100, base + g):.1f} (+{g:.1f})</b>. '
                       f'1번만 불려도 +{g / max(1, sel["trials"]):.2f}점입니다.')
    return f"""
    <section class="sec" id="sec-sim">
      <div class="sec-head"><span class="sec-num">02</span><h3>점령 시뮬레이터 — 빈 칸 하나를 잡으면 점수가 얼마나 오르나</h3>
        <p>히트맵에서 빈 칸을 누르면 상세 아래 <b>‘점령 대상에 넣기’</b> 버튼이 나옵니다. 고른 칸을 4주 측정 4회 모두 우리 브랜드로 채운다고 가정했을 때 AI 가시성 점수가 얼마로 오르는지 합산합니다. 어느 빈 칸부터 손댈지 정하는 우선순위 계산이고, 과거 측정을 바꾸는 예측이 아닙니다.</p>
      </div>
      <div class="card sim-card">
        <div class="sim-nums">
          <div class="sim-now"><span>지금 AI 가시성</span><b id="sim-base">{base:.1f}</b><small>/100</small></div>
          <div class="sim-arrow" aria-hidden="true">→</div>
          <div class="sim-next"><span>점령 후</span><b id="sim-next">{base:.1f}</b><small>/100</small><em id="sim-delta"></em></div>
        </div>
        <div class="sim-targets" id="sim-targets"><p class="cd-empty">아직 고른 칸이 없습니다. {example}</p></div>
        <p class="sim-note">계산: AI 가시성 = Σ(언급 × 엔진 가중치) ÷ Σ(측정 × 엔진 가중치) × 100. 지금 분모는 24.0(36칸 × 4회 측정 × 엔진 가중치 합 1.0). 칸 하나에서 4회 중 1회 불리면 엔진 가중치만큼 오릅니다(GPT-6 Luna 1회 = +1.04점 · Naver AI Briefing 1회 = +0.96점 · Naver AI Tab 1회 = +0.33점).</p>
      </div>
    </section>"""


# ---------------------------------------------------------------- gaps

def _gap_variants(d: dict) -> str:
    v = d["gaps"].get("variants")
    if not v or not v.get("count"):
        return ""
    tok = (v.get("tokens") or [""])[0]
    chips = "".join(f'<span class="oc">{esc(x["name"])} <small>{str(x["rank"]) + "위 · " if x.get("rank") else ""}{x["mentions"]}회</small></span>' for x in v["items"])
    more = f'<span class="oc">외 {v["count"] - len(v["items"])}개</span>' if v["count"] > len(v["items"]) else ""
    return f"""<div class="card variant-card">
      <div class="vc-flag" aria-hidden="true">!</div>
      <div class="vc-body">
        <h4>제품명 분산 — ‘{esc(tok)}’ 이름이 GenRank 인덱스에 <b>{v["count"] + 1}개</b>로 나뉘어 있어요</h4>
        <p>내 엔티티 <b>{esc(d["meta"]["brand"]["name"])}</b>은 4주 <b>{v["brand_mentions"]}회</b> 불리는 동안, 같은 이름을 쓰는 다른 제품명이 {v["count"]}개 있습니다. 합치면 <b>{v["family_mentions"]}회</b>로 이 카테고리 단일 엔티티 최다({v["top_single_entity_mentions"]}회)보다 많아요. <small>(진단용 참고 합산 · GenRank 공식 순위 아님)</small></p>
        <p>AI가 답할 때 다른 제품명을 쓰면 이 진단에선 0회로 잡히니, 공식몰·쇼핑 상품명을 ‘{esc(tok)} [대표 제품명]’ 하나로 통일하는 게 먼저예요.</p>
        <div class="only-chips">{chips}{more}</div>
      </div>
    </div>"""


def _g_question(d: dict, maps: dict, cat_key: str) -> str:
    list_ = sorted(d["gaps"]["questions"], key=lambda x: (x["brand_mentions"], x.get("search_score") or 0), reverse=True)
    mx = max([1] + [max(x["brand_mentions"], (x["leader"]["mentions"] if x.get("leader") else 0)) for x in list_])
    rows = []
    for x in list_:
        lm = x["leader"]["mentions"] if x.get("leader") else 0
        lead_name = (x["leader"]["name"] if x.get("leader") else "-")
        if x.get("leader") and x["leader"]["name"] == d["meta"]["brand"]["name"]:
            lead_name = "나"
        qlink = f'/q/{urllib.parse.quote(x["slug"], safe="")}'
        rows.append(
            f'<div class="g-row"><div class="g-top">'
            f'<span class="g-name"><a href="{qlink}">{esc(x["keyword"])}</a> <small>관심 {x.get("search_score") if x.get("search_score") is not None else "-"}</small> {ext(gr_q(x["slug"]), "GenRank ↗", "gr-mini")}</span>'
            f'<span class="g-nums">{"" if not x.get("blind") else "<span class=mine-blind>사각지대</span> · "}내 <b>{x["brand_mentions"]}</b> · 1위 <b>{esc(lead_name)}</b> {lm}</span>'
            f'</div><div class="bar2"><div class="b2 mine"><i style="width:{x["brand_mentions"] / mx * 100:.1f}%"></i></div>'
            f'<div class="b2 lead"><i style="width:{lm / mx * 100:.1f}%"></i></div></div></div>')
    rows_html = "".join(rows).replace("<span class=mine-blind>", '<span class="mine-blind">')
    return f"""<div class="card gap-card">
      <h4>질문 커버리지 <span class="tag coral" style="margin-left:4px">{d["summary"]["blind_question_count"]}개 질문 사각지대</span></h4>
      <p class="g-desc">질문마다 4주 언급 수(6개 엔진 합). ‘관심’은 GenRank 질문 검색 관심도 점수(0~100). 질문 이름을 누르면 그 질문만 따로 보는 페이지로 갑니다.</p>
      <div class="g-list">{rows_html}</div>
      <div class="b2-legend"><span class="mine">내 브랜드 언급</span><span>같은 질문 1위 브랜드</span></div>
    </div>"""


def _g_surface(d: dict, maps: dict) -> str:
    rows = []
    for sf in d["gaps"]["surfaces"]:
        prof = " · ".join(f'{esc(t["type_ko"])} {round(t["share"] * 100)}%' for t in (sf.get("source_types") or [])[:3])
        eds = ", ".join(esc(x["domain"]) for x in (sf.get("cited_domains") or [])[:3])
        top = sf.get("top_entity")
        if top:
            url = entity_url(maps, name=top["name"])
            nm = f'<a href="{att(url)}" target="_blank" rel="noopener">{esc(top["name"])}</a>' if url else esc(top["name"])
            top_html = f'이 엔진 1위 <b>{nm}</b> {top["mentions"]}회'
        else:
            top_html = "이 엔진 1위 <b>-</b>"
        rows.append(
            f'<div class="g-row"><div class="g-top">'
            f'<span class="g-name">{esc(sf["name"])} <small>가중치 {round(sf["weight"] * 100)}%</small></span>'
            f'<span class="g-nums">{"" if not sf.get("blind") else "<span class=mine-blind>사각지대</span> · "}내 <b>{sf["mentions"]}</b>/{sf["trials"]}</span></div>'
            f'<div class="bar"><i class="mine {"" if sf["mentions"] else "zero"}" style="width:{max(0.0, min(100.0, sf["rate"] * 100)):.1f}%"></i></div>'
            f'<div class="sprofile">{top_html}{f" · 주로 인용 <b>{prof}</b>" if prof else ""}{f" · {eds}" if eds else ""}</div></div>')
    rows_html = "".join(rows).replace("<span class=mine-blind>", '<span class="mine-blind">')
    return f"""<div class="card gap-card">
      <h4>엔진 커버리지</h4>
      <p class="g-desc">엔진(가중치)별 4주 언급 수. ‘주로 인용’은 이 엔진이 이 카테고리 답변에서 인용한 출처 유형 비중입니다. 엔진 이름·가중치는 GenRank.com 측정 패널과 같습니다.</p>
      <div class="g-list">{rows_html}</div>
    </div>"""


def _g_sources(d: dict) -> str:
    types = d["gaps"]["sources"].get("category_types") or []
    mx = max([1] + [t["responses"] for t in types])
    rows = "".join(
        f'<div class="tb"><span class="tb-name">{esc(t["type_ko"])}</span>'
        f'<span class="tb-bar"><i style="width:{t["responses"] / mx * 100:.1f}%"></i></span>'
        f'<span class="tb-val"><b>{t["responses"]}</b>답변 · {round(t["share"] * 100)}%</span></div>' for t in types)
    answers = sum((x.get("answers") or 0) for x in (d["gaps"]["sources"].get("answers") or []))
    return f"""<div class="card gap-card">
      <h4>출처 유형 — AI 답변 {answers}개가 인용한 것 <a class="gr-mini" href="{att(gr_sources())}" target="_blank" rel="noopener">GenRank 출처 지수 ↗</a></h4>
      <p class="g-desc">최근 1주({esc(d["gaps"]["sources"].get("week_start") or "")}) 답변의 인용 출처를 유형별로 묶었습니다. 한 답변이 여러 유형을 인용하면 유형마다 셉니다.</p>
      <div class="type-bars">{rows}</div>
    </div>"""


def _g_domains(d: dict) -> str:
    doms = (d["gaps"]["sources"].get("category_domains") or [])[:12]
    rows = []
    for x in doms:
        u = x.get("url") or {}
        title = f' · “{esc(str(u.get("title"))[:34])}”' if u.get("title") else ""
        rows.append(
            f'<tr><td class="dom">{esc(x["domain"])}<small>{esc(x["type_ko"])}{title}</small></td>'
            f'<td class="num">{x["responses"]}</td>'
            f'<td class="c {"yes" if x.get("benchmark_cited") else "no"}">{"✓" if x.get("benchmark_cited") else "·"}</td>'
            f'<td class="c {"yes" if x.get("brand_cited") else "no"}">{"✓" if x.get("brand_cited") else "·"}</td></tr>')
    only = "".join(f'<span class="oc">{esc(x["domain"])} <small>{x["answers"]}답변</small></span>' for x in (d["gaps"]["sources"].get("leader_only_domains") or [])[:10])
    mine = "".join(f'<span class="oc mine">{esc(x["domain"])} <small>{x["answers"]}답변</small></span>' for x in (d["gaps"]["sources"].get("brand_sources") or [])[:10])
    n_only = len(d["gaps"]["sources"].get("leader_only_domains") or [])
    bench = d["meta"].get("benchmark")
    return f"""<div class="card gap-card">
      <h4>도메인 갭 — 1위만 가진 출처</h4>
      <p class="g-desc">최근 1주 답변에 가장 많이 인용된 도메인. ‘1위’는 카테고리 1위 브랜드({esc(bench["name"] if bench else "-")})가 불린 답변, ‘나’는 내 브랜드가 불린 답변에서 인용된 비율입니다.</p>
      <div style="overflow-x:auto"><table class="src-table">
        <thead><tr><th>도메인</th><th class="num">인용 답변</th><th class="c">1위</th><th class="c">나</th></tr></thead>
        <tbody>{"".join(rows)}</tbody>
      </table></div>
      <div class="subhead">1위만 가진 출처 ({n_only}개)</div>
      <div class="only-chips">{only or '<span class="cd-empty">없음</span>'}</div>
      <div class="subhead">내가 이미 가진 출처</div>
      <div class="only-chips">{mine or '<span class="cd-empty">아직 AI 답변에 내 브랜드가 불린 적이 없어 인용 출처가 없습니다.</span>'}</div>
    </div>"""


def _g_keywords(d: dict) -> str:
    kws = d["gaps"].get("keywords") or []
    blind = [k for k in kws if not k["covered"]]
    cov = [k for k in kws if k["covered"]]

    def chip(k, cls):
        href = f'/q/{urllib.parse.quote(k["question_slug"], safe="")}'
        extra = f'<small>{k.get("search_score") if k.get("search_score") is not None else "-"}점</small>' if cls == "blind" else f'<small>{k["mentions"]}회</small>'
        return f'<a class="kw {cls}" href="{href}">{esc(k["keyword"])} {extra}</a>'

    return f"""<div class="card gap-card">
      <h4>키워드 갭</h4>
      <p class="g-desc">질문 문장에서 뽑은 키워드입니다. 빨간 키워드가 내 이름 없이 답변이 만들어지는 질문입니다. 키워드를 누르면 그 질문 단독 페이지로 갑니다.</p>
      <div class="subhead">사각지대 키워드 {len(blind)}개</div>
      <div class="kw-chips">{"".join(chip(k, "blind") for k in blind) or '<span class="cd-empty">없음</span>'}</div>
      <div class="subhead">내가 들어가 있는 키워드 {len(cov)}개</div>
      <div class="kw-chips">{"".join(chip(k, "covered") for k in cov) or '<span class="cd-empty">없음</span>'}</div>
    </div>"""


def _g_comentions(d: dict, maps: dict) -> str:
    co = d["gaps"].get("co_mentions") or {"brand": [], "benchmark": []}
    bn = {x["name"] for x in co.get("benchmark", [])}

    def chip(x):
        url = entity_url(maps, eid=x.get("id"), name=x.get("name"))
        nm = f'<a href="{att(url)}" target="_blank" rel="noopener">{esc(x["name"])}</a>' if url else esc(x["name"])
        return f'<span class="co {"overlap" if x["name"] in bn else ""}">{nm} <b>{x["answers"]}</b></span>'

    b_html = "".join(chip(x) for x in (co.get("brand") or [])) or '<span class="cd-empty">아직 함께 불린 브랜드가 없습니다.</span>'
    m_html = "".join(chip(x) for x in (co.get("benchmark") or [])) or '<span class="cd-empty">-</span>'
    return f"""<div class="card gap-card">
      <h4>함께 불리는 경쟁사</h4>
      <p class="g-desc">같은 답변에서 나란히 언급된 횟수(최근 4주). 노란 칩은 나와 1위가 함께 언급한 상대입니다. 브랜드 이름을 누르면 그 브랜드의 GenRank.com 페이지로 갑니다.</p>
      <div class="co-cols">
        <div><div class="subhead" style="margin-top:0">나와 함께 불리는 브랜드</div><div class="co-list">{b_html}</div></div>
        <div><div class="subhead" style="margin-top:0">1위와 함께 불리는 브랜드</div><div class="co-list">{m_html}</div></div>
      </div>
    </div>"""


# ---------------------------------------------------------------- actions + calendar

def action_card(a: dict, i: int, maps: dict) -> str:
    ev = "".join(f"<li>{esc(e)}</li>" for e in a["evidence"])
    st = "".join(f"<li>{esc(s)}</li>" for s in a["steps"])
    tgt = a.get("target") or {}
    tgt_link = ""
    if tgt.get("type") == "question" and tgt.get("id"):
        tgt_link = " " + ext(gr_q(tgt["id"]), "GenRank 질문 페이지 ↗", "gr-mini")
    return f"""<article class="action card" data-action="{att(a["id"])}">
      <div class="act-main">
        <div class="act-check">
          <input type="checkbox" id="chk-{i}" data-check="{att(a["id"])}">
          <label class="box" for="chk-{i}" aria-label="완료 표시"><svg viewBox="0 0 16 16" fill="none"><path d="M3 8.5l3.2 3.2L13 4.5" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg></label>
        </div>
        <div class="act-content">
          <div class="act-meta"><span class="prio {att(a["priority"])}">{esc(a["priority"])}</span><span class="act-chan">{esc(a["channel"])}</span><span class="act-hours">약 {a["hours"]}시간</span></div>
          <h4>{esc(a["title"])}</h4>
          <p class="act-why">{esc(a["why"])}</p>
          <span class="act-target">겨냥: {esc(tgt.get("label", ""))}</span>{tgt_link}
        </div>
      </div>
      <div class="act-body">
        <details {"open" if i == 0 else ""}>
          <summary>근거 {len(a["evidence"])} · 실행 {len(a["steps"])}단계 · 복붙 초안 보기</summary>
          <div class="act-grid">
            <div><div class="subhead">왜 이 카드인가</div><ul class="ev-list">{ev}</ul></div>
            <div><div class="subhead">실행 순서</div><ol class="steps-list">{st}</ol></div>
            <div class="draft">
              <div class="draft-head"><span>복붙 초안 — {esc(a["draft"]["label"])}</span><button type="button" class="copy-btn" data-copy="{att(a["id"])}">복사</button></div>
              <pre>{esc(a["draft"]["text"])}</pre>
            </div>
          </div>
        </details>
      </div>
    </article>"""


PRIO_OFFSETS = {"P1": [0, 1], "P2": [2, 3, 4], "P3": [5, 7, 9]}


def plan_items(d: dict, today: datetime | None = None) -> list[dict]:
    """실행 카드 → 오늘부터 2주 날짜 배치. P1은 오늘·내일, P2는 +2~4일, P3는 +5~9일."""
    today = (today or today_kst()).replace(hour=0, minute=0, second=0, microsecond=0)
    counters = {"P1": 0, "P2": 0, "P3": 0}
    items = []
    last_off = 0
    for a in d["actions"]:
        pr = a.get("priority") if a.get("priority") in PRIO_OFFSETS else "P3"
        idx = counters[pr]
        offs = PRIO_OFFSETS[pr]
        off = offs[min(idx, len(offs) - 1)]
        counters[pr] += 1
        off = max(off, last_off)
        last_off = off
        items.append({"date": today + timedelta(days=off), "offset": off, "action": a})
    return items


def calendar_section(d: dict, cat_key: str, brand_slug: str, today: datetime | None = None) -> str:
    items = plan_items(d, today)
    today = (today or today_kst())
    rows = []
    for it in items:
        a = it["action"]
        dt = it["date"]
        tag = "오늘" if it["offset"] == 0 else ("내일" if it["offset"] == 1 else f"+{it['offset']}일")
        rows.append(
            f'<tr><td class="cal-date"><b>{dt.strftime("%m.%d")}</b><span>{WEEKDAY_KO[dt.weekday()]} · {tag}</span></td>'
            f'<td class="cal-act"><span class="prio {att(a["priority"])}">{esc(a["priority"])}</span> {esc(a["title"])}'
            f'<small>{esc(a["channel"])} · 약 {a["hours"]}시간</small></td></tr>')
    ics = f"/api/plan/{urllib.parse.quote(cat_key, safe='-')}/{urllib.parse.quote(brand_slug, safe='')}.ics"
    return f"""
    <section class="sec" id="sec-calendar">
      <div class="sec-head"><span class="sec-num">05</span><h3>2주 실행 캘린더 — 오늘({today.strftime("%Y-%m-%d")})부터 날짜로 배치</h3>
        <p>위 실행 카드를 우선순위(P1 지금 → P2 오늘 → P3 이번 주) 순서로 날짜에 배치했습니다. 캘린더 앱으로 내보내면 일정과 함께 초안 링크가 들어갑니다.</p>
      </div>
      <div class="card cal-card">
        <table class="cal"><caption class="sr-only">2주 실행 일정</caption><tbody>{"".join(rows)}</tbody></table>
        <a class="btn-ghost cal-ics" href="{att(ics)}">캘린더 파일(.ics) 내려받기 — 일정 {len(items)}개</a>
      </div>
    </section>"""


def build_ics(d: dict, cat_key: str, brand_slug: str, today: datetime | None = None) -> str:
    """RFC 5545 일정 파일. 실행 카드마다 하루 종일 일정 1개."""
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    brand = d["meta"]["brand"]["name"]
    cat = d["meta"]["category"]["name_ko"]
    page_url = f"{SITE}/b/{urllib.parse.quote(cat_key, safe='-')}/{urllib.parse.quote(brand_slug, safe='')}"

    def fold(line: str) -> str:
        # 75 octets per line, continuation starts with a space
        out, cur, n = [], b"", 0
        for ch in line:
            b = ch.encode("utf-8")
            if n + len(b) > 74:
                out.append(cur)
                cur, n = b"", 0
            cur += b
            n += len(b)
        out.append(cur)
        return "\r\n ".join(x.decode("utf-8") for x in out)

    def esc_ics(s: str) -> str:
        return (s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//luden//genrank-ai-xray//KO",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             fold(f"X-WR-CALNAME:AI 사각지대 X-Ray · {brand} 실행 캘린더")]
    for n, it in enumerate(plan_items(d, today)):
        a = it["action"]
        dt = it["date"]
        desc = f"{a['why']}\n\n실행: " + " / ".join(a["steps"]) + f"\n\n진단서: {page_url}\n출처: GenRank.com"
        lines += [
            "BEGIN:VEVENT",
            fold(f"UID:xray-{slugify(brand)}-{dt.strftime('%Y%m%d')}-{n}@genrank-ai-xray.vercel.app"),
            f"DTSTAMP:{now}",
            f"DTSTART;VALUE=DATE:{iso_date(dt)}",
            f"DTEND;VALUE=DATE:{iso_date(dt + timedelta(days=1))}",
            fold(f"SUMMARY:[{a['priority']}] {a['title']}"),
            fold(f"DESCRIPTION:{esc_ics(desc)}"),
            fold(f"LOCATION:AI 사각지대 X-Ray · {cat} / {brand}"),
            f"URL:{page_url}" if len(page_url) < 72 else fold(f"URL:{page_url}"),
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


# ---------------------------------------------------------------- evidence

def question_detail(q: dict, i: int, maps: dict) -> str:
    per = []
    for pm in q["per_model"]:
        if pm.get("top"):
            parts = []
            for j, t in enumerate(pm["top"]):
                url = entity_url(maps, name=t.get("name"))
                nm = f'<a href="{att(url)}" target="_blank" rel="noopener">{esc(t["name"])}</a>' if url else esc(t["name"])
                parts.append(f'<b>{t.get("rank") or j + 1}. {nm}</b>')
            top = "고른 브랜드: " + " · ".join(parts)
        else:
            top = "이 엔진은 이 질문에서 브랜드를 한 명도 부르지 않았어요."
        seen, cites_raw = set(), []
        for c in (pm.get("citations") or []):
            if c["domain"] not in seen:
                seen.add(c["domain"])
                cites_raw.append(c)
        if cites_raw:
            cchips = "".join('<span class="cite-chip" title="' + att(c.get("title") or "") + '">' + esc(c["domain"]) + '</span>' for c in cites_raw)
            cites = '<div class="qm-cites">' + cchips + '</div>'
        else:
            cites = ""
        quote = (f'<blockquote class="quote"><span class="qsrc">답변 발췌 · {esc(pm["name"])} · 최근 1주</span>{esc(pm.get("quote"))}</blockquote>'
                 if pm.get("quote") else "")
        per.append(
            f'<div class="qm {"is-blind" if pm["brand_mentions"] == 0 else ""}">'
            f'<div class="qm-head"><span class="qm-name">{esc(pm["name"])}</span><span class="qm-w">{round(pm["weight"] * 100)}%</span>'
            f'<span class="qm-m">내 브랜드 {pm["brand_mentions"]}/{pm["trials"]}</span></div>'
            f'<div class="qm-top">{top}</div>{cites}{quote}</div>')
    lead = (q.get("leaders") or [{}])[0]
    slug = q["slug"]
    return f"""<details class="qacc card" {"open" if i == 0 else ""}>
      <summary>
        <span class="chev" aria-hidden="true"><svg width="10" height="10" viewBox="0 0 10 10" fill="none"><path d="M3 1.5L7 5l-4 3.5" stroke="#3B4753" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></span>
        <div class="q-main">
          <div class="q-kw">{esc(q["keyword"])} {"<span class=\"tag coral\">사각지대</span>" if q.get("blind") else "<span class=\"tag teal\">노출</span>"}<span class="qm-w">관심 {q.get("search_score") if q.get("search_score") is not None else "-"}</span></div>
          <div class="q-txt">“{esc(q["text"])}” · {q["engine_blind_count"]}/6 엔진에서 0회</div>
        </div>
        <div class="q-side">내 언급 <b>{q["brand_mentions"]}/{q["trials"]}</b> · 1위 <b>{esc(lead.get("name", "-"))}</b> {str(lead.get("mentions", "")) + "회" if lead.get("mentions") else ""}</div>
      </summary>
      <div class="q-body">
        <div class="q-links-row"><a href="/q/{urllib.parse.quote(slug, safe="")}">이 질문만 따로 보는 진단 페이지</a>{ext(gr_q(slug), "GenRank.com에서 이 질문의 답변 보기 ↗", "gr-ext")}</div>
        {"".join(per)}
      </div>
    </details>"""


# ---------------------------------------------------------------- full report

def report_html(d: dict, snap: dict, cat_key: str, brand_slug: str, *, today: datetime | None = None) -> str:
    m, s, b = d["meta"], d["summary"], d["meta"]["brand"]
    week, w4, bench = m["week"], m["window_4w"], m.get("benchmark")
    g = d["gaps"]
    maps = build_entity_maps(snap)
    cat_url = gr_cat(cat_key)
    brand_eurl = entity_url(maps, eid=b.get("id"), name=b.get("name"))
    sel = _pick_default_cell(d)

    rank_tag = (f'<span class="tag blue">카테고리 {b["rank"]}위 / {m["category"]["brands"]}개</span>'
                if b.get("ranked") else f'<span class="tag coral">{"인덱스에 있지만 순위권 밖" if b.get("matched") else "인덱스 미등재"}</span>')
    delta = ""
    if b.get("ranked") and b.get("previous_rank") and b.get("rank"):
        if b["previous_rank"] > b["rank"]:
            delta = f'▲ {b["previous_rank"] - b["rank"]}'
        elif b["previous_rank"] < b["rank"]:
            delta = f'▼ {b["rank"] - b["previous_rank"]}'
        else:
            delta = "－"
    trend_html = ""
    pts = (g.get("trend") or {}).get("points") or []
    if pts:
        trend_html = (f'<div class="rh-meta" style="margin-top:6px"><span>최근 4주 순위 <b>'
                      + " → ".join(f'{esc(p["week_start"][5:])} {p["rank"]}위' for p in pts) + "</b></span></div>")

    blind_q_names = " · ".join(x["keyword"] for x in s.get("blind_questions", [])[:2]) + (" 외" if len(s.get("blind_questions", [])) > 2 else "")
    blind_s_names = " · ".join(f'{x["name"]} ({round(x["weight"] * 100)}%)' for x in s.get("blind_surfaces", [])) or "모든 엔진에서 언급"

    html_out = f"""
    <div class="rep-top">
      <nav class="crumb" aria-label="현재 위치"><a href="/">진단서 홈</a><span>/</span><a href="/c/{urllib.parse.quote(cat_key, safe='-')}">{esc(m["category"]["name_ko"])}</a><span>/</span><b>{esc(b["name"])}</b></nav>
      <div class="rep-actions"><span class="tag blue">데모 캐시 · 측정주 {esc(week["week_start"])}</span><button type="button" class="btn-ghost" id="btn-print">인쇄 · PDF 저장</button></div>
    </div>

    <header class="card report-head">
      <div class="rh-top">
        <div>
          <div class="rh-kicker">AI 사각지대 X-RAY 진단서</div>
          <h2>{esc(m["category"]["name_ko"])}<span class="sep">/</span>{esc(b["name"])}</h2>
          <div class="rh-meta">
            <span>측정주 <b>{esc(week["week_start"])}</b> (KST) · <a href="{att(cat_url)}" target="_blank" rel="noopener">GenRank.com 원본</a></span>
            <span>방법론 <b>v{esc(week["methodology_version"])}</b></span>
            <span>4주 창 <b>{esc(w4["from_week"])} ~ {esc(w4["to_week"])}</b></span>
            <span>비교 기준 <b>{esc(bench["name"] if bench else "-")}</b>{f" ({bench['rank']}위)" if bench else ""}</span>
          </div>
          {trend_html}
          <div class="rh-tags">
            {rank_tag}
            {f'<span class="tag {"teal" if delta.startswith("▲") else "gray"}">전주 {b["previous_rank"]}위 {delta}</span>' if delta else ""}
            <span class="tag gray">AI 엔진 {len(m["allocation"]["surfaces"])}개 · 활성 질문 {len(m["allocation"]["questions"])}개</span>
            {f'<span class="tag gray">4주 포함률 {pc(b["inclusion_rate_4w"])}</span>' if b.get("inclusion_rate_4w") is not None else ""}
          </div>
        </div>
        <div class="rh-links">
          <span class="rh-links-label">이 데이터가 나온 GenRank.com 페이지</span>
          <a class="gr-link" href="{att(cat_url)}" target="_blank" rel="noopener">스포츠 영양 보충제 지수 순위 ↗</a>
          {f'<a class="gr-link" href="{att(brand_eurl)}" target="_blank" rel="noopener">{esc(b["name"])} 페이지 ↗</a>' if brand_eurl else ""}
          {f'<a class="gr-link" href="{att(gr_e(bench["slug"]))}" target="_blank" rel="noopener">{esc(bench["name"])} (1위) 페이지 ↗</a>' if bench and bench.get("slug") else ""}
        </div>
      </div>
      <div class="ledger">
        <div class="ledger-score">
          <span class="ls-label">AI 가시성 점수</span>
          <div class="ls-num"><b>{float(s["visibility_score"]):.1f}</b><small>/100</small></div>
          <span class="ls-sub">엔진 가중 노출률 · 4주 · {s["cells_total"]}칸</span>
        </div>
        <dl class="ledger-facts">
          <div><dt>카테고리 순위</dt><dd><b>{f'{b["rank"]}위' if b.get("ranked") else "미등재"}</b><span>{f'/ {m["category"]["brands"]}개' if b.get("ranked") else ''}</span><small>{f'전주 {b["previous_rank"]}위' if b.get("ranked") and b.get("previous_rank") else ("4주 언급 0회" if not b.get("ranked") else "전주 비교 없음")}</small></dd></div>
          <div><dt>이름이 불린 칸</dt><dd><b>{s["presence_cells"]}</b><span>/ {s["cells_total"]}칸</span><small>{pc(s["presence_cells"] / s["cells_total"])} · 4주 언급 {s["mentions"]}회</small></dd></div>
          <div><dt>사각지대 질문</dt><dd><b>{s["blind_question_count"]}</b><span>/ {len(m["allocation"]["questions"])}개</span><small>{esc(blind_q_names) if blind_q_names else '모든 질문에서 불림'}</small></dd></div>
          <div><dt>한 번도 안 부르는 엔진</dt><dd><b>{s["blind_surface_count"]}</b><span>/ {len(m["allocation"]["surfaces"])}개</span><small>{esc(blind_s_names)}</small></dd></div>
        </dl>
      </div>
    </header>

    <div class="verdict">
      <span class="v-label">진단 한 줄</span>
      <p>{esc(s["verdict"])}</p>
    </div>

    <nav class="subnav" aria-label="진단서 목차">
      <a href="#sec-heatmap"><span class="n">01</span>사각지대 히트맵</a>
      <a href="#sec-sim"><span class="n">02</span>점령 시뮬레이터</a>
      <a href="#sec-gaps"><span class="n">03</span>갭 분석 — 질문·엔진·출처</a>
      <a href="#sec-actions"><span class="n">04</span>오늘의 처방</a>
      <a href="#sec-calendar"><span class="n">05</span>2주 캘린더</a>
      <a href="#sec-evidence"><span class="n">06</span>AI가 실제로 한 말</a>
      <a href="#methodology"><span class="n">07</span>방법론</a>
    </nav>

    <section class="sec" id="sec-heatmap">
      <div class="sec-head"><span class="sec-num">01</span><h3>사각지대 히트맵</h3>
        <p>행은 AI 엔진(가중치 순), 열은 실제 질문입니다. 칸의 숫자는 최근 4주 동안 그 엔진이 그 질문에서 <b>{esc(b["name"])}</b>을 부른 횟수 ÷ 측정 4회. 줄무늬 칸(0)이 사각지대입니다. 칸을 누르면 그 자리에서 AI가 실제로 누굴 골랐는지 보여줍니다. 질문 열 머리의 ‘GenRank’ 링크는 그 질문의 GenRank.com 원본 페이지입니다.</p>
      </div>
      <div class="card hm-card">
        <p class="hm-swipe">← 좌우로 넘겨 질문 6개 × 엔진 6개, 36칸을 모두 보세요 →</p>
        <div class="hm-scroll">{heatmap_table(d, maps)}</div>
        <div class="hm-legend">
          <span class="lg"><i class="l-blind"></i>사각지대 · 0회</span>
          <span class="lg"><i class="l-weak"></i>약함 · 1/4</span>
          <span class="lg"><i class="l-mid"></i>보통 · 2/4</span>
          <span class="lg"><i class="l-strong"></i>강함 · 3~4/4</span>
          <span class="lg">열 머리의 ‘관심’ = GenRank 질문 검색 관심도 점수</span>
          <span class="lg">측정: {esc(w4["from_week"])} ~ {esc(w4["to_week"])} (4주) · 원본: <a href="{att(cat_url)}" target="_blank" rel="noopener">GenRank.com {esc(m["category"]["name_ko"])}</a></span>
        </div>
      </div>
      <div class="card cell-detail" id="cell-detail">{cell_detail(d, maps, sel["q"], sel["m"]) if sel else ""}</div>
    </section>
    {sim_section(d)}

    <section class="sec" id="sec-gaps">
      <div class="sec-head"><span class="sec-num">03</span><h3>갭 분석 — 1위는 있는데 나는 없는 것</h3>
        <p>같은 카테고리 1위 <b>{esc(bench["name"] if bench else "-")}</b>와 비교해 질문·엔진·출처·키워드 중 어디가 비어 있는지 봅니다. 모든 숫자는 GenRank.com의 4주 셀과 최근 1주 인용 데이터 그대로입니다. 원본: <a href="{att(cat_url)}" target="_blank" rel="noopener">GenRank.com 카테고리 지수 ↗</a> · <a href="{att(gr_sources())}" target="_blank" rel="noopener">GenRank.com 출처 지수 ↗</a></p>
      </div>
      {_gap_variants(d)}
      <div class="gap-grid">
        {_g_question(d, maps, cat_key)}
        {_g_surface(d, maps)}
        {_g_sources(d)}
        {_g_domains(d)}
        {_g_keywords(d)}
        {_g_comentions(d, maps)}
      </div>
    </section>

    <section class="sec" id="sec-actions">
      <div class="sec-head"><span class="sec-num">04</span><h3>오늘 바로 고칠 것 — 체크리스트와 복붙 초안</h3>
        <p>사각지대를 겨냥한 실행 카드입니다. 각 카드의 <b>근거</b>는 위 데이터에서 나온 숫자이고, <b>복붙 초안</b>은 대괄호만 실제 제품 수치로 바꿔 바로 쓸 수 있게 만들었습니다. 완료 표시는 이 브라우저에 저장됩니다.</p>
      </div>
      <div class="act-top">
        <div class="act-progress"><div class="pbar"><i id="act-bar" style="width:0%"></i></div><span><b id="act-done">0</b> / {len(d["actions"])} 완료</span></div>
        <span class="tag gray">P1 지금 · P2 오늘 · P3 이번 주</span>
      </div>
      <div id="action-list">{"".join(action_card(a, i, maps) for i, a in enumerate(d["actions"]))}</div>
    </section>
    {calendar_section(d, cat_key, brand_slug, today)}

    <section class="sec" id="sec-evidence">
      <div class="sec-head"><span class="sec-num">06</span><h3>AI가 실제로 한 말</h3>
        <p>질문별로 6개 엔진이 최근 1주에 실제로 뱉은 답변의 앞부분과, 고른 브랜드·인용한 출처입니다(GenRank.com 측정·발췌). ‘사각지대’ 표시는 최근 4주 언급 0회. 고른 브랜드 이름은 GenRank.com 브랜드 페이지로 이어집니다.</p>
      </div>
      {"".join(question_detail(q, i, maps) for i, q in enumerate(d["question_details"]))}
    </section>"""
    return html_out


# ---------------------------------------------------------------- page shell

def page_shell(*, title: str, description: str, canonical_path: str, og_image: str, og_alt: str,
               body: str, jsonld: dict | None = None, embed: dict | None = None,
               active: str = "", extra_head: str = "") -> str:
    canonical = SITE + canonical_path
    og_abs = SITE + og_image
    ld = json.dumps(jsonld or {
        "@context": "https://schema.org", "@type": "WebApplication",
        "name": "AI 사각지대 X-Ray", "url": SITE, "applicationCategory": "BusinessApplication",
        "operatingSystem": "Web", "inLanguage": "ko",
        "description": description,
        "isBasedOn": "https://www.genrank.com/",
    }, ensure_ascii=False)
    embed_html = ""
    if embed is not None:
        embed_html = f'<script>window.__XRAY__ = {json.dumps(embed, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")};</script>'
    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(title)}</title>
  <meta name="description" content="{att(description)}">
  <meta name="robots" content="index, follow, max-image-preview:large">
  <link rel="canonical" href="{att(canonical)}">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="AI 사각지대 X-Ray">
  <meta property="og:locale" content="ko_KR">
  <meta property="og:title" content="{att(title)}">
  <meta property="og:description" content="{att(description)}">
  <meta property="og:url" content="{att(canonical)}">
  <meta property="og:image" content="{att(og_abs)}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="{att(og_alt)}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{att(title)}">
  <meta name="twitter:description" content="{att(description)}">
  <meta name="twitter:image" content="{att(og_abs)}">
  <meta name="twitter:image:alt" content="{att(og_alt)}">
  <link rel="icon" href="/public/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/public/styles.css">
  <script type="application/ld+json">{ld}</script>
  {extra_head}
</head>
<body>
{topbar(active)}
{body}
<footer class="site-foot">
  <span>AI 사각지대 X-Ray · GenRank 2027 공모전 개발 트랙 출품작 · <a href="{REPO}" target="_blank" rel="noopener">GitHub 소스</a></span>
  <span><b>출처: GenRank.com</b></span>
</footer>
<div class="loading" id="loading" hidden>
  <div class="load-card">
    <div class="spinner" aria-hidden="true"></div>
    <div><b id="load-title">진단하는 중…</b><span id="load-sub">GenRank 데이터를 읽고 있어요</span></div>
  </div>
</div>
<div class="toast" id="toast" role="status"></div>
{embed_html}
<script src="/public/app.js"></script>
</body>
</html>"""


def embed_payload(d: dict, query: dict, selected: dict | None, snap: dict) -> dict:
    """JS 상호작용용 최소 진단 데이터(히트맵·처방·요약) + GenRank 링크 표."""
    maps = build_entity_maps(snap)
    meta = {k: v for k, v in d["meta"].items() if k not in ("window_4w", "quota")}
    w4 = d["meta"].get("window_4w") or {}
    meta["window_4w"] = {k: w4.get(k) for k in ("from_week", "to_week")}
    slim = {"meta": meta, "summary": d["summary"], "heatmap": d["heatmap"], "actions": d["actions"]}
    e_links = {}
    for eid, e in maps["by_id"].items():
        if e.get("slug"):
            e_links[eid] = gr_e(e["slug"])
    e_name_links = {}
    for nm, e in maps["by_name"].items():
        if e.get("slug"):
            e_name_links[e["name"]] = gr_e(e["slug"])
    q_links = {q["slug"]: gr_q(q["slug"]) for q in d["heatmap"]["questions"]}
    return {
        "diagnosis": slim,
        "query": query,
        "selected": selected,
        "gr": {"cat": gr_cat(d["meta"]["category"]["key"]), "sources": gr_sources(), "q": q_links, "e": e_links, "eName": e_name_links},
    }


def _mini_heatmap(d: dict) -> str:
    hm = d["heatmap"]
    cmap = {(c["q"], c["m"]): c for c in hm["cells"]}
    out = ['<div class="mini-hm" role="img" aria-label="6개 AI 엔진 × 6개 질문 36칸 사각지대 히트맵 요약">']
    out.append('<div class="mh-row mh-head"><span class="mh-corner"></span>' + "".join(f'<span class="mh-q">{esc(q["keyword"][:8])}</span>' for q in hm["questions"]) + "</div>")
    for sf in hm["surfaces"]:
        cells = []
        for q in hm["questions"]:
            c = cmap.get((q["slug"], sf["model_id"])) or {"mentions": 0, "state": "blind"}
            cells.append(f'<span class="mc state-{c["state"]}">{c["mentions"]}</span>')
        out.append(f'<div class="mh-row"><span class="mh-s">{esc(sf["name"])} <small>{round(sf["weight"] * 100)}%</small></span>{"".join(cells)}</div>')
    out.append("</div>")
    return "".join(out)


def hero_proof(d: dict, cat_key: str, brand_slug: str) -> str:
    s, m, b = d["summary"], d["meta"], d["meta"]["brand"]
    hm = d["heatmap"]
    blind_s = s.get("blind_surfaces") or []
    top_blind = blind_s[0] if blind_s else None
    fact_rank = f'{b["rank"]}위 <small>/ {m["category"]["brands"]}개</small>' if b.get("ranked") else "미등재"
    fact_surf = (f'{top_blind["name"]} {top_blind.get("mentions", 0) if False else 0}/{s["trials_per_surface"]}회'
                 if top_blind else "모든 엔진에서 언급")
    fact_method = (f'{top_blind["name"]} {round(top_blind["weight"] * 100)}% 엔진 · 4주 {s["trials_per_surface"]}회 측정에 0회'
                   if top_blind else "6개 엔진 모두에서 이름이 불림")
    href = brand_href(cat_key, b["name"])
    return f"""<div class="hero-panel card proof" id="hero-proof">
      <div class="proof-kicker"><span class="live-dot"></span> 지금 이 화면의 실제 측정값 · 측정주 {esc(m["week"]["week_start"])} · 출처: GenRank.com</div>
      <div class="proof-brand"><span>{esc(m["category"]["name_ko"])}</span><i>/</i><b>{esc(b["name"])}</b></div>
      <div class="proof-main">
        <div class="proof-score">
          <span class="ps-label">AI 가시성 점수</span>
          <div class="ps-num"><b>{float(s["visibility_score"]):.1f}</b><small>/100</small></div>
          <span class="ps-sub">엔진 가중 노출률 · 4주 · {s["cells_total"]}칸</span>
        </div>
        <ul class="proof-facts">
          <li><b>{fact_rank}</b><span>카테고리 순위</span></li>
          <li><b>{s["presence_cells"]}/<small>{s["cells_total"]}칸</small></b><span>이름이 불린 칸 ({pc(s["presence_cells"] / s["cells_total"])})</span></li>
          <li><b>{fact_surf}</b><span>{esc(fact_method)}</span></li>
          <li><b>{s["blind_question_count"]}/<small>{len(m["allocation"]["questions"])}개</small></b><span>질문에서 이름이 빠짐</span></li>
        </ul>
      </div>
      {_mini_heatmap(d)}
      <p class="proof-verdict">{esc(s["verdict"])}</p>
      <a class="btn-primary proof-cta" href="{att(href)}">이 진단서 전체 보기 — 히트맵 · 갭 · 처방 {len(d["actions"])}장 <svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M4 10h11M11 5l5 5-5 5" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></a>
    </div>"""


def moments_block() -> str:
    return """<ul class="moments" aria-label="이 진단서를 여는 순간">
        <li><b>회의 전날 밤</b><span>대표·팀장이 ‘AI에 우리 브랜드 물어봤는데 경쟁사만 나온대요’라고 보냈을 때 — 근거 숫자와 반박·설명 자료를 3분 안에</span></li>
        <li><b>신제품 출시 D-14</b><span>상세페이지·블로그·쇼츠·쇼핑 상품명 중 어디를 먼저 손댈지 정할 때 — 빈 칸의 가중치 순서대로</span></li>
        <li><b>월요일 아침</b><span>주간 측정이 갱신되면 지난주에 고친 페이지가 AI 답변에 반영됐는지 같은 주소로 다시 확인</span></li>
      </ul>"""


# ---------------------------------------------------------------- page builders

def render_home(d: dict, snap: dict, demo: dict, week_status: dict | None = None, today: datetime | None = None) -> str:
    cat_key = demo["category_key"]
    brand_slug = slugify(d["meta"]["brand"]["name"])
    cat_name = d["meta"]["category"]["name_ko"]
    brand = d["meta"]["brand"]["name"]
    week = d["meta"]["week"]["week_start"]
    s = d["summary"]
    title = f"AI 사각지대 X-Ray — {cat_name} {brand}, AI 가시성 {float(s['visibility_score']):.1f}/100 · 순위 {d['meta']['brand'].get('rank','-')}위인데 36칸 중 {s['presence_cells']}칸만 불림"
    desc = (f"GenRank.com 데이터로 6개 AI 엔진 × 실제 질문 36칸에서 내 브랜드가 빠진 자리를 찾고, 1위와의 차이·오늘 고칠 처방·복붙 초안·2주 캘린더까지 만듭니다. "
            f"지금 화면: {cat_name} {brand} — AI 가시성 {float(s['visibility_score']):.1f}/100, {s['presence_cells']}/{s['cells_total']}칸, 사각지대 질문 {s['blind_question_count']}/{len(d['meta']['allocation']['questions'])}개 (측정주 {week}).")
    body = f"""<main class="page">
  <section class="hero" id="hero">
    <div class="hero-copy">
      <div class="eyebrow"><span class="dot"></span> GenRank.com API v2 · 한국어 인덱스 · 측정주 {esc(week)} · 방법론 v{esc(d["meta"]["week"]["methodology_version"])}</div>
      <h1>순위표엔 있어도,<br>AI 답변엔 없는 브랜드.</h1>
      <p class="lede">업종과 브랜드를 고르면 <b>6개 AI 엔진 × 실제 질문 36칸</b>에서 이름이 빠진 자리, 1위와의 차이, 내일 아침 바로 고칠 처방 7장과 <b>복붙 초안</b>을 GenRank.com 측정 데이터로 계산합니다.</p>
    </div>
    {hero_proof(d, cat_key, brand_slug)}
    {moments_block()}
    <div class="data-strip" id="data-strip">
      <span>측정주 <b>{esc(week)}</b></span>
      <span>방법론 <b>v{esc(d["meta"]["week"]["methodology_version"])}</b></span>
      <span><b>{esc(cat_name)}</b> 브랜드 {demo["brands"]}개</span>
      <span>활성 질문 <b>{demo["questions"]}</b>개</span>
      <span>AI 엔진 <b>{esc(" · ".join(f"{x['name']} {round(x['weight']*100)}%" for x in d["meta"]["allocation"]["surfaces"]))}</b></span>
      <span>출처: <b>GenRank.com</b></span>
    </div>
  </section>

  {diag_form(cat_name, brand, "데모 캐시: 스포츠 영양 보충제 1개 카테고리 · 실시간 모드에서 622개 전체 조회", "인덱스에 없는 브랜드도 진단됩니다 · 0회 언급 = 전부 사각지대").replace("{presets}", preset_chips(demo))}

  <section id="report" class="report" aria-live="polite">{report_html(d, snap, cat_key, brand_slug, today=today)}</section>
  {method_card(d, snap, week_status)}
</main>"""
    embed = embed_payload(d, {"mode": "demo", "category_key": cat_key, "brand": d["meta"]["brand"]["name"], "brand_id": d["meta"]["brand"].get("id")}, _pick_default_cell(d), snap)
    return page_shell(title=title, description=desc, canonical_path="/", og_image="/public/og/og-home.png",
                      og_alt=f"{cat_name} {brand} AI 가시성 {float(s['visibility_score']):.1f}/100", body=body, embed=embed, active="home")


def render_brand(d: dict, snap: dict, demo: dict, cat_key: str, brand_slug: str, week_status: dict | None = None, today: datetime | None = None) -> str:
    cat_name = d["meta"]["category"]["name_ko"]
    brand = d["meta"]["brand"]["name"]
    week = d["meta"]["week"]["week_start"]
    s = d["summary"]
    b = d["meta"]["brand"]
    maps = build_entity_maps(snap)
    e_url = entity_url(maps, eid=b.get("id"), name=b.get("name"))
    rank_txt = f"{b['rank']}위/{d['meta']['category']['brands']}개" if b.get("ranked") else ("순위권 밖" if b.get("matched") else "인덱스 미등재")
    title = f"{brand} AI 답변 사각지대 진단서 — {cat_name} {rank_txt} · AI 가시성 {float(s['visibility_score']):.1f}/100"
    desc = (f"{cat_name} {brand}가 6개 AI 엔진 × 실제 질문 36칸에서 어디서 빠졌는지, 1위와 뭐가 다른지, 오늘 고칠 처방과 복붙 초안. "
            f"AI 가시성 {float(s['visibility_score']):.1f}/100 · 이름이 불린 칸 {s['presence_cells']}/{s['cells_total']} · 사각지대 질문 {s['blind_question_count']}/6 · 측정주 {week} · 출처: GenRank.com")
    og = "og-brand-optimum.png" if b.get("rank") == 1 else ("og-brand-luden.png" if not b.get("matched") else "og-brand-binggrae.png")
    body = f"""<main class="page">
  <section class="hero-lite">
    <div>
      <div class="eyebrow"><span class="dot"></span> GenRank.com API v2 · 측정주 {esc(week)} · AI 답변 사각지대 진단서</div>
      <h1>{esc(brand)} — {esc(cat_name)}에서 AI 답변 노출 진단</h1>
      <p class="lede">이 주소는 <b>{esc(brand)}</b> 전용 진단서입니다. 6개 AI 엔진 × 실제 질문 {s['cells_total']}칸 히트맵, 1위와의 갭, 오늘 고칠 처방과 복붙 초안, 2주 실행 캘린더가 모두 첫 화면부터 들어 있습니다. {ext(e_url, "GenRank.com에서 이 브랜드 보기 ↗", "gr-link") if e_url else ""}</p>
      <div class="hero-chips">
        <a class="chip" href="/">전체 진단서 홈</a>
        <a class="chip" href="/c/{urllib.parse.quote(cat_key, safe='-')}">{esc(cat_name)} 카테고리 페이지</a>
        <a class="chip" href="{att(gr_cat(cat_key))}" target="_blank" rel="noopener">GenRank.com 원본 지수 ↗</a>
      </div>
    </div>
  </section>
  {diag_form(cat_name, brand, "데모 캐시: 스포츠 영양 보충제 1개 카테고리 · 실시간 모드에서 622개 전체 조회", "인덱스에 없는 브랜드도 진단됩니다 · 0회 언급 = 전부 사각지대").replace("{presets}", preset_chips(demo))}
  <section id="report" class="report" aria-live="polite">{report_html(d, snap, cat_key, brand_slug, today=today)}</section>
  {method_card(d, snap, week_status)}
</main>"""
    embed = embed_payload(d, {"mode": "demo", "category_key": cat_key, "brand": brand, "brand_id": b.get("id")}, _pick_default_cell(d), snap)
    return page_shell(title=title, description=desc, canonical_path=f"/b/{urllib.parse.quote(cat_key, safe='-')}/{urllib.parse.quote(brand_slug, safe='')}",
                      og_image=f"/public/og/{og}", og_alt=f"{brand} AI 가시성 {float(s['visibility_score']):.1f}/100", body=body, embed=embed, active="brand")


def render_category(snap: dict, demo: dict, d: dict, cat_key: str, today: datetime | None = None) -> str:
    cat = snap["category"]
    week = snap["week"]
    rows = snap["rankings"]["rows"]
    maps = build_entity_maps(snap)
    cat_url = gr_cat(cat_key)
    s = d["summary"]
    ranking_rows = []
    for r in rows[:15]:
        dl = ""
        if r.get("previous_rank"):
            if r["previous_rank"] > r["rank"]:
                dl = f'▲ {r["previous_rank"] - r["rank"]}'
            elif r["previous_rank"] < r["rank"]:
                dl = f'▼ {r["rank"] - r["previous_rank"]}'
            else:
                dl = "－"
        e_url = gr_e(r["slug"]) if r.get("slug") else None
        gl = (" " + ext(e_url, "GenRank ↗", "gr-mini")) if e_url else ""
        ranking_rows.append(
            f'<tr><td class="rk">{r["rank"]}</td>'
            f'<td class="nm"><a href="{att(brand_href(cat_key, r["name"]))}">{esc(r["name"])}</a>{gl}</td>'
            f'<td class="num">{r["score"]:.1f}</td><td class="dl">{dl}</td></tr>')
    q_rows = []
    for q in d["heatmap"]["questions"]:
        lead = q.get("leader") or {}
        lead_m = (" <small>" + str(lead.get("mentions")) + "회</small>") if lead.get("mentions") is not None else ""
        q_rows.append(
            f'<tr><td class="nm"><a href="/q/{urllib.parse.quote(q["slug"], safe="")}">{esc(q["keyword"])}</a> {ext(gr_q(q["slug"]), "GenRank ↗", "gr-mini")}'
            f'<small>“{esc(q["text"])}”</small></td>'
            f'<td class="num">{q.get("search_score") if q.get("search_score") is not None else "-"}</td>'
            f'<td class="lead">{esc(lead.get("name", "-"))}{lead_m}</td></tr>')
    presets = demo.get("presets") or []
    preset_links = "".join(f'<a class="chip" href="{att(brand_href(cat_key, p["brand_name"]))}"><span class="chip-k">{esc(p["label"])}</span></a>' for p in presets)
    title = f"{cat['name_ko']} GenRank 순위 {cat['brands']}개 브랜드 · AI가 부르는 브랜드와 빠진 브랜드 — AI 사각지대 X-Ray"
    desc = (f"GenRank.com {cat['name_ko']} 카테고리(브랜드 {cat['brands']}개, 질문 {cat['questions']}개, 측정주 {week['week_start']}) 1위 {rows[0]['name'] if rows else '-'}부터. "
            f"브랜드마다 6개 AI 엔진 × 질문 히트맵 진단서로 이어집니다. 브랜드별 AI 가시성 점수·사각지대 질문·처방 ({d['meta']['brand']['name']} 가시성 {float(s['visibility_score']):.1f}/100).")
    body = f"""<main class="page">
  <section class="hero-lite">
    <div>
      <nav class="crumb" aria-label="현재 위치"><a href="/">진단서 홈</a><span>/</span><b>{esc(cat["name_ko"])}</b></nav>
      <div class="eyebrow"><span class="dot"></span> GenRank.com 카테고리 지수 · 측정주 {esc(week["week_start"])} · 방법론 v{esc(week["methodology_version"])}</div>
      <h1>{esc(cat["name_ko"])} — GenRank 순위 {cat["brands"]}개 브랜드, AI 답변에선 누가 불리고 누가 빠지나</h1>
      <p class="lede">GenRank.com이 AI 6곳에 질문 {cat["questions"]}개를 묻고 답변에 나온 브랜드를 센 순위입니다. 원본: {ext(cat_url, "GenRank.com " + cat["name_ko"] + " 지수 ↗", "gr-link")}. 아래 브랜드 이름을 누르면 그 브랜드 전용 <b>AI 사각지대 진단서</b>(/b/…)가 열립니다.</p>
      <div class="cat-stats">
        <div><b>{cat["brands"]}</b><span>순위 브랜드</span></div>
        <div><b>{cat["questions"]}</b><span>활성 질문</span></div>
        <div><b>{esc(rows[0]["name"]) if rows else "-"}</b><span>1위 브랜드</span></div>
        <div><b>{esc(rows[0]["score"]) if rows else "-"}</b><span>1위 점수</span></div>
      </div>
    </div>
  </section>
  <section class="sec">
    <div class="sec-head"><span class="sec-num">01</span><h3>GenRank.com 순위 상위 15개 브랜드 — 누르면 진단서로</h3>
      <p>점수는 GenRank.com 카테고리 지수 원본 값(질문별 점수 합)입니다. ‘전주’는 직전 측정주 순위 대비. 원본: <a href="{att(cat_url)}" target="_blank" rel="noopener">GenRank.com {esc(cat["name_ko"])} 지수 ↗</a></p></div>
    <div class="card cat-card"><div class="cat-table-wrap"><table class="cat-table">
      <thead><tr><th>순위</th><th>브랜드</th><th class="num">GenRank 점수</th><th class="dl">전주</th></tr></thead>
      <tbody>{"".join(ranking_rows)}</tbody></table></div></div>
  </section>
  <section class="sec">
    <div class="sec-head"><span class="sec-num">02</span><h3>이 카테고리에 들어가는 질문 {cat["questions"]}개</h3>
      <p>각 질문 이름을 누르면 그 질문만 따로 보는 페이지(/q/…)로 갑니다. 질문 옆 ‘GenRank ↗’는 GenRank.com 원본 질문 페이지입니다.</p></div>
    <div class="card cat-card"><table class="cat-table q-table">
      <thead><tr><th>질문</th><th class="num">관심</th><th>4주 1위</th></tr></thead>
      <tbody>{"".join(q_rows)}</tbody></table></div>
  </section>
  <section class="sec">
    <div class="sec-head"><span class="sec-num">03</span><h3>이 카테고리에서 바로 열어 보는 진단서</h3>
      <p>같은 카테고리의 대표 브랜드 진단서입니다. 다른 브랜드는 위 검색창에서 이름을 넣으면 됩니다.</p></div>
    <div class="card cat-card"><div class="preset-chips">{preset_links}</div></div>
  </section>
  <section class="sec">
    <div class="sec-head"><span class="sec-num">04</span><h3>다른 카테고리도 진단</h3><p>GenRank 한국어 인덱스 622개 카테고리 중에서 고릅니다. 데모 캐시에 없는 카테고리는 ‘실시간 API’ 모드로 바로 조회합니다.</p></div>
    <div class="card cat-card"><p class="cd-empty">GenRank 한국어 인덱스 622개 카테고리 중 이 페이지는 저장된 데모 스냅샷이 있는 <b>{esc(cat["name_ko"])}</b>입니다. <a href="/">홈에서 다른 업종·브랜드 진단하기</a></p></div>
  </section>
</main>"""
    return page_shell(title=title, description=desc, canonical_path=f"/c/{cat_key}", og_image="/public/og/og-category.png",
                      og_alt=f"{cat['name_ko']} GenRank 순위 상위 브랜드", body=body, active="cat",
                      jsonld={"@context": "https://schema.org", "@type": "CollectionPage", "name": title, "description": desc, "url": f"{SITE}/c/{cat_key}"})


def render_question(snap: dict, qr: dict, demo: dict, slug: str, map_brands: list[dict], today: datetime | None = None) -> str:
    cat = snap["category"]
    week = snap["week"]
    qmeta = next((q for q in snap["questions"] if q["slug"] == slug), {})
    maps = build_entity_maps(snap)
    surf_by_id = {s["model_id"]: s for s in snap["surfaces"]}
    q_url = gr_q(slug)
    q_text = qr.get("text") or qmeta.get("text", "")
    search_score = qmeta.get("search_score")
    rows = []
    for resp in qr.get("responses", []):
        sf = surf_by_id.get(resp["model_id"], {"name": resp["model_id"], "weight": 0})
        ents = resp.get("entities") or []
        top = []
        for e in ents[:5]:
            eurl = gr_e(e["slug"]) if e.get("slug") else None
            nm = f'<a href="{att(eurl)}" target="_blank" rel="noopener">{esc(e["name"])}</a>' if eurl else esc(e["name"])
            top.append(f'<b>{e.get("rank") or "-"}. {nm}</b>')
        cites = []
        seen = set()
        for c in (resp.get("citations") or []):
            if c.get("domain") in seen:
                continue
            seen.add(c.get("domain"))
            cu = c.get("url")
            title = esc(c.get("title") or c.get("domain"))
            cites.append(f'<a class="cite-chip" href="{att(cu)}" target="_blank" rel="noopener" title="{att(c.get("title") or "")}">{esc(c.get("domain"))}</a>' if cu else f'<span class="cite-chip">{esc(c.get("domain"))}</span>')
        quote = f'<blockquote class="quote"><span class="qsrc">실제 답변 발췌 · {esc(sf["name"])} · {esc(qr.get("week_start") or week["week_start"])} 측정</span>{esc(analysis.clean_quote(resp.get("quote")))}</blockquote>' if resp.get("quote") else ""
        rows.append(f"""<div class="qm qpage">
          <div class="qm-head"><span class="qm-name">{esc(sf["name"])}</span><span class="qm-w">엔진 가중치 {round(sf.get("weight", 0) * 100)}%</span><span class="qm-m">고른 브랜드 {len(ents)}개</span></div>
          <div class="qm-top">{" · ".join(top) if top else "이 엔진은 이 질문에서 브랜드를 한 명도 부르지 않았습니다."}</div>
          <div class="qm-cites">{''.join(cites)}</div>
          {quote}
        </div>""")

    # 브랜드별 이 질문 칸(프리셋 3개) 표
    bhead = "".join(f'<th>{esc(s["name"])}</th>' for s in snap["surfaces"])
    brows = []
    for mb in map_brands:
        d = mb["diag"]
        qd = next((x for x in d["question_details"] if x["slug"] == slug), None)
        if not qd:
            continue
        cells = []
        for pm in qd["per_model"]:
            cells.append(f'<td class="c {"z" if pm["brand_mentions"] == 0 else "o"}">{pm["brand_mentions"]}<small>/{pm["trials"]}</small></td>')
        b = d["meta"]["brand"]
        brows.append(f'<tr><th class="bn"><a href="{att(brand_href(cat["key"], b["name"]))}">{esc(b["name"])}</a></th>{"".join(cells)}<td class="tot">{qd["brand_mentions"]}/{qd["trials"]}</td></tr>')

    title = f"“{q_text}” — AI 6곳이 고른 브랜드와 이 질문에서 빠진 브랜드 · AI 사각지대 X-Ray"
    desc = f"GenRank.com 질문 ‘{q_text}’(검색 관심도 {search_score if search_score is not None else '-'})에서 AI 6곳이 실제로 고른 브랜드·인용 출처·답변 발췌. 측정주 {week['week_start']} · 출처: GenRank.com"
    body = f"""<main class="page">
  <section class="hero-lite">
    <div>
      <nav class="crumb" aria-label="현재 위치"><a href="/">진단서 홈</a><span>/</span><a href="/c/{urllib.parse.quote(cat["key"], safe='-')}">{esc(cat["name_ko"])}</a><span>/</span><b>질문</b></nav>
      <div class="eyebrow"><span class="dot"></span> GenRank.com 질문 페이지 · 측정주 {esc(qr.get("week_start") or week["week_start"])} · 검색 관심도 {search_score if search_score is not None else "-"}</div>
      <h1>“{esc(q_text)}”</h1>
      <p class="lede">AI 6곳에 이 질문을 묻고 <b>답변에 나온 브랜드</b>를 셉니다. 아래에서 엔진별로 실제로 고른 브랜드·인용 출처·답변 발췌를 보고, 이 질문에서 어떤 브랜드가 빠졌는지 히트맵으로 확인하세요. 원본: {ext(q_url, "GenRank.com에서 이 질문 보기 ↗", "gr-link")} · {ext(gr_cat(cat["key"]), "카테고리 지수 ↗", "gr-link")}</p>
      <div class="hero-chips"><a class="chip" href="/c/{urllib.parse.quote(cat["key"], safe='-')}">{esc(cat["name_ko"])} 카테고리 페이지</a><a class="chip" href="/b/{urllib.parse.quote(cat["key"], safe='-')}/{urllib.parse.quote(slugify(demo["presets"][0]["brand_name"]), safe='')}">빙그레 더:단백 진단서</a></div>
    </div>
  </section>
  <section class="sec">
    <div class="sec-head"><span class="sec-num">01</span><h3>이 질문에서 AI 6곳이 실제로 고른 브랜드</h3>
      <p>최근 1주 GenRank.com 측정 응답의 발췌와 인용 출처입니다. 브랜드 이름은 GenRank.com 브랜드 페이지로, 출처 칩은 그 출처 URL로 갑니다.</p></div>
    {"".join(rows)}
  </section>
  <section class="sec">
    <div class="sec-head"><span class="sec-num">02</span><h3>이 질문 × AI 엔진 6칸 — 브랜드별 언급 (4주, 0/4~4/4)</h3>
      <p>행의 브랜드 이름을 누르면 전체 진단서로 갑니다. 0이 사각지대입니다. 측정: 4주 창 {esc(snap["matrix"]["window"]["from_week"])} ~ {esc(snap["matrix"]["window"]["to_week"])}.</p></div>
    <div class="card cat-card"><div class="cat-table-wrap"><table class="cat-table hm-mini-table">
      <thead><tr><th>브랜드</th>{bhead}<th>합계</th></tr></thead>
      <tbody>{"".join(brows)}</tbody></table></div></div>
  </section>
  <section class="sec">
    <div class="sec-head"><span class="sec-num">03</span><h3>같은 카테고리의 다른 질문</h3><p>질문마다 따로 열리는 페이지가 있습니다.</p></div>
    <div class="card cat-card"><div class="preset-chips">{"".join(f'<a class="chip" href="/q/{urllib.parse.quote(q["slug"], safe="")}">{esc(analysis_qkw(q["text"]))}</a>' for q in snap["questions"] if q.get("status") == "active")}</div></div>
  </section>
</main>"""
    return page_shell(title=title, description=desc, canonical_path=f"/q/{slug}", og_image="/public/og/og-question-sports-nutrition-brands.png",
                      og_alt=f"질문: {q_text}", body=body, active="q",
                      jsonld={"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q_text, "acceptedAnswer": {"@type": "Answer", "text": f"GenRank.com 측정주 {week['week_start']} 기준 AI 6곳의 답변·인용 출처·고른 브랜드."}}]})


def analysis_qkw(text: str) -> str:
    import analysis
    return analysis.question_keyword(text)


def render_fallback(*, cat_key: str, kind: str, slug: str = "", cat: dict | None = None) -> str:
    """데모 캐시에 없는 카테고리·질문용 안내 페이지(실시간 API로 진단 안내)."""
    name = (cat or {}).get("name_ko") or cat_key
    q_count = (cat or {}).get("questions", 0)
    b_count = (cat or {}).get("brands", 0)
    title = f"{name} — AI 사각지대 X-Ray (실시간 API 진단)"
    desc = f"{name} 카테고리(질문 {q_count}개 · 브랜드 {b_count}개)의 AI 답변 노출을 GenRank.com API v2 실시간 데이터로 진단합니다."
    body = f"""<main class="page">
  <section class="hero-lite">
    <div>
      <nav class="crumb" aria-label="현재 위치"><a href="/">진단서 홈</a><span>/</span><b>{esc(name)}</b></nav>
      <div class="eyebrow"><span class="dot"></span> GenRank.com API v2 · 실시간 진단</div>
      <h1>{esc(name)} — 이 카테고리는 실시간 API로 진단합니다</h1>
      <p class="lede">GenRank.com 한국어 인덱스의 <b>{esc(name)}</b> 카테고리(질문 {q_count}개 · 브랜드 {b_count}개)입니다. 이 카테고리는 저장된 데모 스냅샷에 없어서, 아래에서 브랜드를 넣고 진단하면 서버가 GenRank.com API v2에서 지금 데이터를 받아 같은 형식의 진단서를 만듭니다. 원본: {ext(gr_cat(cat_key), "GenRank.com " + name + " 지수 ↗", "gr-link")}</p>
      <div class="hero-chips"><a class="chip" href="/">데모 진단서(스포츠 영양 보충제) 보기</a><a class="chip" href="/c/{urllib.parse.quote(cat_key, safe='-')}">카테고리 페이지</a></div>
    </div>
  </section>
  {diag_form(name, slug.replace("-", " ") if slug else "", "실시간 API: GenRank 한국어 인덱스 622개 카테고리 · 진단 1회에 약 10~19건 사용 (분당 30건·하루 1,000건 한도)", "브랜드명으로 GenRank 인덱스를 검색해 자동 매칭합니다 · 없으면 미등재로 진단").replace("{presets}", "")}
  <section id="report" class="report" aria-live="polite"></section>
</main>"""
    return page_shell(title=title, description=desc, canonical_path=f"/c/{cat_key}", og_image="/public/og/og-home.png",
                      og_alt=f"{name} AI 사각지대 X-Ray", body=body)
