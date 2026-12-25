#!/usr/bin/env python3
"""1200×630 공유 이미지(og:image) 생성 — public/og/*.png

Pretendard OTF(없으면 Noto Sans CJK)로 실제 진단 수치를 담은 카드를 그린다.
실행: python3 tools/make_og.py
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import analysis  # noqa: E402

OUT = os.path.join(ROOT, "public", "og")
W, H = 1200, 630
PAPER = (243, 240, 233)
INK = (18, 26, 33)
INK2 = (59, 71, 83)
MUTED = (108, 121, 135)
LINE = (223, 216, 204)
NAVY = (11, 61, 116)
TEAL = (14, 110, 96)
CORAL = (173, 55, 31)
CORAL_SOFT = (251, 234, 228)
CORAL_LINE = (240, 198, 184)
AMBER = (140, 78, 12)
AMBER_SOFT = (252, 238, 214)
MID = (246, 201, 131)
WHITE = (255, 255, 255)

HOME_CANDIDATES = [os.path.expanduser("~/.fonts"), "/usr/share/fonts/pickle-hwp"]


def font(weight: str, size: int):
    names = {
        "black": ["Pretendard-Black.otf", "Pretendard-ExtraBold.otf", "NotoSansCJKkr-Regular.otf"],
        "xbold": ["Pretendard-ExtraBold.otf", "Pretendard-Bold.otf", "NotoSansCJKkr-Regular.otf"],
        "bold": ["Pretendard-Bold.otf", "NotoSansCJKkr-Regular.otf"],
        "semi": ["Pretendard-SemiBold.otf", "Pretendard-Bold.otf", "NotoSansCJKkr-Regular.otf"],
        "regular": ["Pretendard-Regular.otf", "NotoSansCJKkr-Regular.otf"],
    }[weight]
    for d in HOME_CANDIDATES:
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def wrap(draw, text, fnt, max_w):
    words = text.split(" ")
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if draw.textlength(cand, font=fnt) <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            if draw.textlength(w, font=fnt) > max_w:
                part = ""
                for ch in w:
                    if draw.textlength(part + ch, font=fnt) > max_w:
                        lines.append(part)
                        part = ch
                    else:
                        part += ch
                cur = part
            else:
                cur = w
    if cur:
        lines.append(cur)
    return lines


def rrect(d, box, r, fill=None, outline=None, width=1):
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def pill(d, x, y, text, fnt, fg, bg, pad_x=14, pad_y=7, outline=None):
    tw = d.textlength(text, font=fnt)
    h = fnt.size + pad_y * 2
    rrect(d, (x, y, x + tw + pad_x * 2, y + h), h // 2, fill=bg, outline=outline, width=1)
    d.text((x + pad_x, y + pad_y - 2), text, font=fnt, fill=fg)
    return x + tw + pad_x * 2


def draw_heatmap(img, d, cells, x0, y0, cell=42, gap=6, surface_w=150):
    """cells: 6x6 [[state, mentions]] rows=surface, cols=question"""
    surf_names = cells["surfaces"]
    qkws = cells["questions"]
    grid = cells["grid"]
    f_small = font("semi", 11)
    f_tiny = font("semi", 10)
    f_num = font("xbold", 15)
    # column heads (짧은 라벨 — 42px 칸 안에 들어가게)
    for j, kw in enumerate(qkws):
        t = kw[:4]
        d.text((x0 + surface_w + j * (cell + gap) + 1, y0), t, font=f_tiny, fill=MUTED)
    y = y0 + 22
    for i, sn in enumerate(surf_names):
        d.text((x0, y + 12), sn, font=f_small, fill=INK2)
        for j in range(6):
            st, n = grid[i][j]
            cx = x0 + surface_w + j * (cell + gap)
            if st == "blind":
                rrect(d, (cx, y, cx + cell, y + cell), 7, fill=(246, 218, 208), outline=CORAL_LINE)
                for k in range(-cell, cell, 6):
                    d.line((cx + max(0, k), y + max(0, -k), cx + min(cell, cell + k), y + min(cell, cell - k)), fill=(240, 198, 184), width=2)
            elif st == "weak":
                rrect(d, (cx, y, cx + cell, y + cell), 7, fill=AMBER_SOFT)
            elif st == "mid":
                rrect(d, (cx, y, cx + cell, y + cell), 7, fill=MID)
            else:
                rrect(d, (cx, y, cx + cell, y + cell), 7, fill=TEAL)
            col = CORAL if st == "blind" else (AMBER if st == "weak" else ((90, 49, 6) if st == "mid" else WHITE))
            t = str(n)
            tw = d.textlength(t, font=f_num)
            d.text((cx + (cell - tw) / 2, y + (cell - 16) / 2), t, font=f_num, fill=col)
        y += cell + gap


def base(kicker_right: str):
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    # 옅은 격자 점선 느낌의 상단 띠
    d.rectangle((0, 0, W, 8), fill=INK)
    # 로고 마크
    rrect(d, (48, 44, 92, 88), 12, fill=NAVY)
    d.line((61, 57, 79, 77), fill=WHITE, width=4)
    d.line((79, 57, 61, 77), fill=WHITE, width=4)
    d.ellipse((62, 62, 78, 78), fill=NAVY, outline=PAPER, width=3)
    d.text((106, 46), "AI 사각지대 X-Ray", font=font("xbold", 30), fill=INK)
    d.text((106, 84), "by 루덴 · GenRank.com API v2", font=font("regular", 19), fill=MUTED)
    # 상단 우측 배지
    f_b = font("bold", 19)
    tw = d.textlength(kicker_right, font=f_b)
    pill(d, W - 48 - tw - 28, 50, kicker_right, f_b, CORAL, CORAL_SOFT, outline=CORAL_LINE)
    return img, d


def footer(d, text_left="출처: GenRank.com · 측정주 2026-12-20 · GenRank.com 데이터를 가공한 진단입니다"):
    d.line((48, H - 72, W - 48, H - 72), fill=LINE, width=2)
    d.text((48, H - 56), text_left, font=font("semi", 19), fill=MUTED)
    url = "genrank-ai-xray.vercel.app"
    f = font("xbold", 20)
    tw = d.textlength(url, font=f)
    d.text((W - 48 - tw, H - 57), url, font=f, fill=NAVY)


def og_brand(path, cat_name, brand_name, score, lines, cells=None):
    img, d = base("측정주 2026-12-20 · 출처: GenRank.com")
    # 브랜드 라인
    d.text((48, 128), f"{cat_name}  /  {brand_name}", font=font("bold", 28), fill=INK2)
    # 큰 점수
    s = f"{score:.1f}"
    f_big = font("black", 168)
    d.text((44, 168), s, font=f_big, fill=CORAL if score < 12 else TEAL)
    sw = d.textlength(s, font=f_big)
    d.text((48 + sw + 10, 286), "/100", font=font("bold", 46), fill=MUTED)
    d.text((48 + sw + 14, 340), "AI 가시성 점수 (엔진 가중 노출률 · 4주)", font=font("semi", 22), fill=MUTED)
    # 문장
    y = 392
    f_l = font("bold", 30)
    for ln in lines:
        for wl in wrap(d, ln, f_l, 700):
            d.text((48, y), wl, font=f_l, fill=INK)
            y += 41
    if cells:
        draw_heatmap(img, d, cells, 760, 190)
        d.text((760, 160), "6개 AI 엔진 × 6개 질문 · 4주 언급 (0=사각지대)", font=font("semi", 16), fill=MUTED)
    footer(d)
    img.save(path, "PNG", optimize=True)
    print("saved", path, round(os.path.getsize(path) / 1024, 1), "KB")


def og_simple(path, big, tag, lines, cells=None):
    img, d = base("측정주 2026-12-20 · 출처: GenRank.com")
    d.text((48, 128), tag, font=font("bold", 28), fill=INK2)
    y = 176
    f_big = font("black", 86)
    for wl in wrap(d, big, f_big, 690):
        d.text((48, y), wl, font=f_big, fill=INK)
        y += 98
    y += 8
    f_l = font("bold", 30)
    for ln in lines:
        for wl in wrap(d, ln, f_l, 690):
            d.text((48, y), wl, font=f_l, fill=INK2)
            y += 40
    if cells:
        draw_heatmap(img, d, cells, 760, 200)
        d.text((760, 170), "6개 AI 엔진 × 6개 질문 · 4주 언급 (0=사각지대)", font=font("semi", 16), fill=MUTED)
    footer(d)
    img.save(path, "PNG", optimize=True)
    print("saved", path, round(os.path.getsize(path) / 1024, 1), "KB")


SHORT_Q = {
    "스포츠 영양 보충제 브랜드": "브랜드",
    "가성비 스포츠 보충제": "가성비",
    "헬스 크레아틴": "크레아틴",
    "맛있는 단백질 음료": "단백질음료",
    "유당불내증 단백질 보충제": "유당",
    "헬스 프로틴 브랜드": "프로틴",
}


def cells_for(d):
    hm = d["heatmap"]
    cmap = {(c["q"], c["m"]): c for c in hm["cells"]}
    grid = []
    for sf in hm["surfaces"]:
        row = []
        for q in hm["questions"]:
            c = cmap.get((q["slug"], sf["model_id"])) or {"state": "blind", "mentions": 0}
            row.append((c["state"], c["mentions"]))
        grid.append(row)
    return {
        "surfaces": [s["name"].replace(" Briefing", " Brief.").replace(" Overviews", " Ovw.") for s in hm["surfaces"]],
        "questions": [SHORT_Q.get(q["keyword"], q["keyword"][:3]) for q in hm["questions"]],
        "grid": grid,
    }


def main():
    os.makedirs(OUT, exist_ok=True)
    snap = json.load(open(os.path.join(ROOT, "data", "demo", "snapshot_products-health-sports-nutrition.json"), encoding="utf-8"))
    cat_name = snap["category"]["name_ko"]

    def diag(name, bid=None):
        return analysis.diagnose(snap, name, bid, mode="demo")

    bing = diag("빙그레 - 더단백 (드링크)", "6bdffd2a-9fb9-4249-94bc-56f2e4624ab6")
    opt = diag("옵티멈 뉴트리션", "250e728c-0a3a-4202-8bb8-060920a004a9")
    lud = diag("루덴 프로틴", None)

    sb = bing["summary"]
    so = opt["summary"]
    sl = lud["summary"]
    bing_lines = [
        f"{snap['rankings']['total']}개 중 {bing['meta']['brand']['rank']}위인데, 36칸 중 {sb['presence_cells']}칸만 불림",
        f"GPT-6 Luna 24번 측정에 0번 · 사각지대 질문 {sb['blind_question_count']}/6개",
    ]
    og_brand(os.path.join(OUT, "og-home.png"), cat_name, "빙그레 - 더단백 (드링크)", sb["visibility_score"], bing_lines, cells_for(bing))
    og_brand(os.path.join(OUT, "og-brand-binggrae.png"), cat_name, "빙그레 더:단백", sb["visibility_score"], bing_lines, cells_for(bing))
    og_brand(os.path.join(OUT, "og-brand-optimum.png"), cat_name, "옵티멈 뉴트리션", so["visibility_score"],
             [f"{snap['rankings']['total']}개 중 1위 — 그런데 36칸 중 {so['presence_cells']}칸만 불림",
              f"사각지대 질문 {so['blind_question_count']}/6개 · 4주 언급 {so['mentions']}회"], cells_for(opt))
    og_brand(os.path.join(OUT, "og-brand-luden.png"), cat_name, "루덴 프로틴", sl["visibility_score"],
             ["GenRank 인덱스 미등재 — 36칸 전부 사각지대",
              "0회 언급이면 모든 질문에서 AI가 이름을 부르지 않는다"], cells_for(lud))

    top = snap["rankings"]["rows"][0]
    og_simple(os.path.join(OUT, "og-category.png"), cat_name, f"GenRank.com 카테고리 지수 · 브랜드 {snap['rankings']['total']}개 · 질문 {len([q for q in snap['questions'] if q['status']=='active'])}개",
              [f"1위 {top['name']} {top['score']:.1f} · AI 6곳에 매주 같은 질문을 묻고 답변에 나온 브랜드를 센다",
               "브랜드마다 36칸 히트맵 진단서가 따로 열린다"], cells_for(opt))

    q = next(x for x in snap["question_results"] if x["slug"] == "sports-nutrition-brands")
    ents = q["responses"][0]["entities"][:3]
    og_simple(os.path.join(OUT, "og-question-sports-nutrition-brands.png"), f"“{q['text']}”",
              "GenRank.com 질문 · 검색 관심도 90 · AI 6곳",
              ["AI 6곳이 이 질문에서 고른 브랜드와 인용 출처, 답변 발췌",
               f"1위 {ents[0]['name']} · 고른 브랜드 {len(q['responses'][0]['entities'])}+개"], cells_for(bing))


if __name__ == "__main__":
    main()
