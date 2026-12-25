# AI 사각지대 X-Ray — GenRank 2027 공모전 개발 트랙 (v2)

> "순위표엔 있어도, AI 답변엔 없는 브랜드."
> 업종·브랜드를 넣으면 **6개 AI 엔진 × 실제 질문 36칸 히트맵**에서 이름이 빠진 자리, 1위와의 차이,
> **오늘 바로 고칠 처방 7장과 복붙 초안**, **점령 시뮬레이터**, **2주 실행 캘린더(.ics)**까지 만드는 진단서 웹앱.

- 라이브: **https://genrank-ai-xray.vercel.app**
- 소스: https://github.com/khcho0402-sys/genrank-ai-xray
- 데이터: **GenRank.com API v2** (한국어 인덱스, 측정주 2026-12-20, 방법론 v7.2)
- 출처 표기: **출처: GenRank.com** (약관 §3 준수 — 화면·진단서마다 표기, 가공 진단임을 명시)
- 구현: Python 3.12 + Flask(서버 렌더링 HTML + API 프록시) · 프런트는 빌드 없는 vanilla JS/CSS · 외부 LLM 미사용(결정론적 규칙 엔진)

---

## 요약 — 심사 기준 한 장

- **첫 화면(above the fold)에 진단 수치**: 홈 첫 HTML에 `AI 가시성 8.0/100 · 4위/324개 · 6/36칸 · GPT-6 Luna 0/24회 · 사각지대 질문 4/6` + 36칸 미니 히트맵 + 진단 한 줄이 서버 렌더링(SSR)으로 들어 있다(`render.py: hero_proof`, `report_html`). JS 없이 첫 HTML만으로 보인다.
- **주소**: `/` · `/b/<카테고리>/<브랜드>`(진단서, 예: `/b/products-health-sports-nutrition/빙그레-더단백-드링크`) · `/c/<카테고리>` · `/q/<질문>` · `/sitemap.xml`(39 URL) · `/robots.txt` · `/api/plan/<카테고리>/<브랜드>.ics` · `/api/diagnose`. 페이지마다 `<title>`·`meta description`·`canonical`·`og:image`(1200×630, `public/og/*.png`)·`twitter:card`·JSON-LD를 따로 단다(`render.py: page_shell`).
- **GenRank.com 원본 링크**: 히트맵 질문 열 → `/ko-kr/q/<질문>`, 칸 상세의 고른 브랜드 → `/ko-kr/e/<브랜드>`, 질문 커버리지·키워드·함께 불린 브랜드, 실제 답변 발췌의 브랜드 이름, 카테고리 지수 → `/ko-kr/c/<카테고리>`, 인용 출처 → `/ko-kr/sources`, 방법론 → `/methodology`. 홈 기준 431개(`render.py: gr_cat/gr_q/gr_e/ext`).
- **쓴 GenRank.com API v2 경로**: `GET /categories?language=ko` · `GET /categories/{key}` · `GET /categories/{key}/rankings` · `GET /categories/{key}/matrix` · `GET /categories/{key}/questions` · `GET /questions/results?slugs=…` · `GET /categories/{key}/citations` · `GET /categories/{key}/graph` · `GET /entities/search` · `GET /entities/{id}/overview` · `GET /models` · `GET /runs` (구현: `live_genrank.py: build_live_snapshot`, `tools/weekly_refresh.py`).
- **주간 자동 갱신**: `.github/workflows/weekly-refresh.yml`(매주 월요일 06:00 KST = 일요일 21:00 UTC) → `tools/weekly_refresh.py`가 `api_get('/runs', {'weeks': '2'})`로 최신 완료 측정주를 확인 → 저장된 `week_start`보다 새로우면 `live_genrank.build_live_snapshot()`으로 카테고리 스냅샷을 다시 받아 `data/demo/snapshot_….json`·`data/demo/snapshots_index.json`·`data/weekly/status.json`을 커밋 → Vercel 재배포로 화면 숫자·측정주가 바뀐다.
- **오류·빈 결과·느린 응답 처리**: 프론트 `SLOW_RESPONSE`(45초 `AbortController` 타임아웃 → “응답이 45초를 넘어 요청을 끊었어요” + 다시 시도 버튼) · `EMPTY_RESULT`(측정 0건 → 히트맵 대신 안내) · 서버 `DEMO_SNAPSHOT_MISSING`(→ 실시간 전환 버튼) · `LIVE_KEY_MISSING` · `RATE_LIMITED`/`QUOTA_EXCEEDED`(Retry-After) · `NO_ACTIVE_QUESTIONS` · `UPSTREAM_TIMEOUT`(40초) · `UPSTREAM_UNREACHABLE` (`public/app.js: doDiagnose/renderError`, `live_genrank.py: api_get`).
- **화면 스크린샷(실제 앱)**: `docs/screenshots/desktop-01-home-hero.png` … `desktop-10-question.png`(1440×950), `mobile-01-home-hero.png` … `mobile-05-calendar.png`(390×844).

---

## v2 업그레이드 — 무엇이 달라졌나

| 바뀐 것 | 내용 | 어디서 보나 |
|---|---|---|
| **첫 화면에 진단 수치** | 서버 렌더링(SSR)으로 첫 HTML(above the fold)에 `AI 가시성 8.0/100`, `4위 / 324개`, `6/36칸`, `GPT-6 Luna 0/24회`, `사각지대 질문 4/6`을 그대로 담았다. 히어로 오른쪽 ‘실측 증거 카드’에 36칸 미니 히트맵과 진단 한 줄까지 들어 있다. JS 없이도 보인다. | `/` 첫 화면 |
| **데이터 옆 GenRank.com 원본 링크** | 페이지마다 400개 이상. 카테고리 지수(`/ko-kr/c/…`), 브랜드(`/ko-kr/e/…`), 질문(`/ko-kr/q/…`), 출처 지수(`/ko-kr/sources`), 방법론. 히트맵 질문 열 머리·칸 상세의 고른 브랜드·갭 분석의 1위 브랜드·질문·키워드·함께 불린 브랜드·실제 답변의 브랜드 이름마다 링크가 붙는다. | 진단서 전체, `/c/…`, `/q/…` |
| **브랜드별·카테고리별·질문별 주소** | `/b/<카테고리>/<브랜드>`(진단서 전체), `/c/<카테고리>`(순위 15·질문 6·브랜드 진단서 목록), `/q/<질문>`(엔진별 답변·인용·브랜드별 6칸 언급표). 페이지마다 제목·meta description·canonical·og:image가 따로 붙고 `sitemap.xml`에 올라간다. 같은 카테고리에서 브랜드만 바꾸면 정식 슬러그 주소로 301 된다. | `/b/…`, `/c/…`, `/q/…`, `/sitemap.xml` |
| **공유 이미지(og:image)** | 1200×630 PNG 6종(`public/og/`): 홈, 브랜드 3종(빙그레·옵티멈·루덴), 카테고리, 질문. 실제 수치와 36칸 미니 히트맵을 그림으로 담았다. `og:image`·`og:image:width/height/alt`·`twitter:card=summary_large_image`·`twitter:image`·JSON-LD. | HTML `<head>`, `/public/og/og-home.png` |
| **흔한 문구 제거** | ‘한눈에’ 삭제(화면·처방 초안 문구 포함), ‘AI 기반·인사이트·스마트한’ 같은 빈말 없음. 대신 구체 문장: “회의 전날 밤 대표가 ‘AI에 우리 브랜드 물어봤는데 경쟁사만 나온대요’라고 보냈을 때”, “신제품 출시 D-14에 어디를 먼저 손댈지”, “월요일 아침 새 측정주에 지난주 수정이 반영됐는지”. | 히어로 ‘여는 순간’ |
| **쓰는 사람·여는 순간·재방문** | ‘여는 순간’ 3개를 첫 화면에 명시. **매주 월요일 06:00(KST) 자동 갱신**(GitHub Actions)으로 같은 주소의 숫자가 바뀌고, ‘2주 실행 캘린더’·완료 체크(localStorage)·진단서 고유 주소로 다시 찾아온다. | 첫 화면, 방법론 04 |
| **디자인·만듦새** | 5개 숫자 카드 격자 → **잉크색 원장(ledger) 밴드**(큰 점수 1개 + 규칙선으로 나눈 4개 사실). 색 띠 두른 카드 제거(진단 한 줄은 신문 인용문 스타일, 답변 발췌는 테두리 상자). 신호색은 코랄·틸 남색·종이톤만 사용(보라·파랑 그라데이션, 이모지, 유리 상자 없음). 모바일 390px 전용 스크린샷 `docs/screenshots/mobile-*.png`. | `docs/screenshots/` |
| **점령 시뮬레이터** (새 기능) | 히트맵에서 빈 칸을 누르고 **‘점령 대상에 넣기’**하면, 그 칸을 4주 4회 모두 우리 브랜드로 채운다고 가정했을 때 AI 가시성이 얼마로 오르는지 합산. `Σ(언급×가중치)/Σ(측정×가중치)×100`에서 칸 하나 1회=엔진 가중치만큼(GPT-6 Luna +1.04점). | 진단서 02 |
| **2주 실행 캘린더(.ics)** (새 기능) | 처방 7장을 P1→P2→P3 우선순위대로 오늘부터 날짜에 배치(`05 2주 캘린더`)하고 `/api/plan/<카테고리>/<브랜드>.ics`로 캘린더 앱에 내보낸다. 실행 카드 설명·진단서 URL이 일정에 들어간다. | 진단서 05, `.ics` |
| **같은 숫자 한 곳** | 모든 화면이 같은 스냅샷·같은 계산(`analysis.diagnose`)을 쓴다. SSR HTML·`/api/diagnose`·`.ics`·og:image가 같은 결과다. | `render.py`, `analysis.py` |
| **오류·빈 결과 처리** | 데모 캐시에 없는 카테고리 → 실시간 전환 안내, 키 없음(`LIVE_KEY_MISSING`)·한도(`RATE_LIMITED`/`QUOTA_EXCEEDED` + Retry-After)·빈 질문(`NO_ACTIVE_QUESTIONS`)·업스트림 오류를 화면에 각각 다른 문구로 안내. 없는 `/q/…`는 404 안내 페이지. | `/api/diagnose`, 오류 패널 |
| **매주 자동 갱신** | `.github/workflows/weekly-refresh.yml` + `tools/weekly_refresh.py` — 매주 월요일 06:00 KST에 `/runs`로 새 측정주를 확인하고, 새 주가 있으면 카테고리 스냅샷을 다시 받아 `data/demo/`에 커밋한다. 결과는 `data/weekly/status.json`, 화면 ‘마지막 자동 확인’에 표시. | `.github/workflows/`, `data/weekly/status.json` |

---

## 1. 페이지와 주소

| 주소 | 내용 | 첫 HTML에 들어 있는 것 |
|---|---|---|
| `/` | 홈. 히어로(여는 순간 + 실측 증거 카드), 진단 폼, **빙그레 더:단백 전체 진단서**, 방법론 | 히어로 수치·36칸 미니 히트맵·전체 진단서(원장·히트맵·칸 상세·갭 6종·처방 7장·캘린더·답변 발췌) |
| `/b/products-health-sports-nutrition/<브랜드-슬러그>` | 브랜드 전용 진단서. 예: `빙그레-더단백-드링크`, `옵티멈-뉴트리션`, `루덴-프로틴`(인덱스 미등재), 순위 30개 브랜드 전부. 별칭으로 들어오면 정식 슬러그로 301 | 진단서 전체 |
| `/c/products-health-sports-nutrition` | 카테고리 페이지: GenRank 순위 상위 15개(브랜드 진단서 링크), 질문 6개(질문 페이지 링크), 대표 브랜드 진단서 | 순위표·질문표 |
| `/q/<질문-슬러그>` | 질문 페이지: 엔진별 실제 답변 발췌·고른 브랜드·인용 출처, 브랜드별 6칸 언급표 | 답변 6개·언급표 |
| `/api/plan/<카테고리>/<브랜드>.ics` | 2주 실행 캘린더(RFC 5545, 하루 종일 일정 7개) | — |
| `/sitemap.xml` · `/robots.txt` | 홈·카테고리·브랜드·질문 38개 URL, 색인 허용 | — |
| `/public/og/*.png` | 1200×630 공유 이미지 | — |
| `/api/diagnose` (POST) | 데모/실시간 진단 JSON. 실시간은 서버가 GenRank API v2 호출 | — |
| `/api/bootstrap` · `/api/brands` · `/api/health` · `/api/weekly` | 폼 자동완성·브랜드 목록·상태·주간 갱신 상태 | — |

그 밖의 622개 카테고리 주소(`/c/<아무 카테고리>`)는 실시간 진단 안내 페이지가 열린다(데모 스냅샷은 스포츠 영양 보충제 1개).

**SSR + 하이드레이션.** `render.py`가 서버에서 HTML을 다 만들고, `public/app.js`는 그 위에 상호작용만 얹는다: 칸 클릭 → 상세 패널 갱신, 점령 시뮬레이터, 복사 버튼, 완료 체크(localStorage), 인쇄, 데모 폼 제출 → `/b/…` 이동, 실시간 API 모드 → `/api/diagnose` 후 클라이언트 렌더.

---

## 2. 실행

```bash
cd work/genrank_xray
GENRANK_API_KEY=grk_... python3 server.py --port 8787     # 키는 선택(데모만 쓸 땐 없어도 됨)
# → http://127.0.0.1:8787
```

- 키는 **서버 환경변수에서만** 읽는다 (`live_genrank.api_key()`). `public/`·저장소·화면 어디에도 키가 없다.
- 키가 없으면 ‘실시간 API’ 탭이 비활성되고 ‘데모 데이터’로만 동작한다.
- 의존성: `flask` · `gunicorn` (`requirements.txt`).
- 테스트·스크린샷: `python3 tools/shoot_v2.py` (데모, GenRank API 호출 0건) · `python3 tools/shoot_v2.py --live` (실시간 1회 추가).
- 공유 이미지 재생성: `python3 tools/make_og.py` (Pillow, `public/og/`).
- 주간 갱신 수동 실행: `GENRANK_API_KEY=... python3 tools/weekly_refresh.py`.

### Vercel (라이브)
`main` 푸시 시 GitHub 연동으로 자동 재배포된다. `vercel.json`에 `maxDuration` 60초와 `includeFiles: public/**`(함수 번들에 정적 파일 포함). 환경변수 `GENRANK_API_KEY`는 Vercel Secret.

### 주간 자동 갱신 (GitHub Actions)
- 워크플로: `.github/workflows/weekly-refresh.yml` — `cron: "0 21 * * 0"`(일요일 21:00 UTC = **월요일 06:00 KST**) + 수동 실행(`workflow_dispatch`).
- 저장소 Secrets에 `GENRANK_API_KEY`를 넣어 두면 `tools/weekly_refresh.py`가 `/runs`로 최신 측정주를 확인하고(1건) 새 주가 있으면 스냅샷을 다시 받아(약 16건) `data/demo/`·`data/weekly/status.json`을 커밋한다. 커밋 → Vercel 재배포 → 화면 숫자·측정주 갱신.
- 이미 최신이면 API를 더 쓰지 않고 상태 파일만 갱신한다. (2026-12-26 00:16 KST 로컬 확인: `/runs` 1건, 최신 2026-12-20 = 스냅샷과 동일 → 추가 호출 0.)

### Render (대안)
`render.yaml`(Blueprint) · `Procfile` · `requirements.txt`로 무료 플랜에 그대로 올라간다. 환경변수 `GENRANK_API_KEY`(sync: false).

---

## 3. 폴더 구조

```
work/genrank_xray/
├── server.py                # Flask: SSR 라우트(/ · /b · /c · /q) + /api/* + sitemap·robots·.ics
├── render.py                # 서버 렌더링 HTML(원장·히트맵·갭·처방·시뮬레이터·캘린더·페이지 셸·head 메타)
├── analysis.py              # 진단 엔진: 스냅샷 → 점수·히트맵·갭·처방(결정론적)
├── live_genrank.py          # GenRank API v2 실시간 호출 → 스냅샷 (서버 전용 키)
├── snapshot_builder.py      # API 원본 → 스냅샷 스키마 (DEMO·LIVE 공용)
├── public/
│   ├── app.js               # 하이드레이션: 칸 클릭·점령 시뮬레이터·복사·체크·실시간 진단
│   ├── styles.css           # 진단서 톤(종이·잉크·코랄·틸) + 반응형(390px 검증)
│   ├── index.html           # (폴백) 데모 스냅샷이 없을 때만 쓰는 정적 페이지
│   ├── favicon.svg · fonts/ # Pretendard(woff2)
│   └── og/                  # 1200×630 공유 이미지 6종
├── data/
│   ├── raw/                 # 2026-12-25 수집한 API 원본 12개(+_manifest.jsonl 한도 기록)
│   ├── demo/                # categories_index.json(622개) · 스냅샷 · snapshots_index.json
│   └── weekly/status.json   # 주간 자동 갱신 상태(마지막 확인·반영 측정주)
├── docs/screenshots/        # 데스크톱 10장 · 모바일 5장 (실제 앱 화면)
├── .github/workflows/weekly-refresh.yml
├── tools/
│   ├── shoot_v2.py          # Playwright 스크린샷 + 스모크 16개 검사
│   ├── make_og.py           # og:image 1200×630 생성
│   ├── weekly_refresh.py    # 주간 자동 갱신
│   ├── fetch_genrank.py     # API 호출+캐시 헬퍼
│   ├── build_demo.py        # raw → demo 스냅샷
│   └── smoke_extra.py · shoot.py   # (v1) 이전 스모크·스크린샷
├── video_script_v1.md · docs_api_v2.md · requirements.txt · vercel.json · render.yaml · Procfile
└── README.md
```

---

## 4. 화면 구성 (진단서)

| 섹션 | 내용 |
|---|---|
| 히어로(홈) | 좌: 한 줄 정의 + ‘여는 순간’ 3개. 우: **실측 증거 카드**(AI 가시성 8.0/100 · 4위/324개 · 6/36칸 · GPT-6 Luna 0/24회 · 4/6개 질문 사각지대 · 6×6 미니 히트맵 · 진단 한 줄) |
| 진단서 헤더 + 원장 | 카테고리/브랜드 · 측정주 · 방법론 · 4주 창 · 비교 기준 · 4주 순위 추이 · 태그 · **GenRank.com 원본 페이지 링크 상자** · 잉크색 원장(점수 1개 + 사실 4개) |
| 진단 한 줄 | 규칙 기반 문장(순위·칸 비중·집중도·최대 가중 엔진 0회 여부) |
| 01 사각지대 히트맵 | 행=엔진(가중치 순, 1위 브랜드·가중치 막대), 열=활성 질문(검색 관심도 + 질문 진단 페이지 + GenRank 질문 링크). 칸=4주 언급/측정 4회, 0=줄무늬. 칸 클릭 → 고른 브랜드(GenRank 링크)·인용 출처·실제 답변 발췌·‘점령 대상에 넣기’ |
| 02 점령 시뮬레이터 | 빈 칸을 골라 4/4로 채우면 오르는 AI 가시성 합산(지금 → 점령 후 · +Δ점 · 선택 칩) |
| 03 갭 분석 | 제품명 분산 · 질문 커버리지 · 엔진 커버리지 · 출처 유형 · 도메인 갭(1위만 가진 출처 / 내가 가진 출처) · 키워드 갭 · 함께 불리는 경쟁사 — 각각 GenRank 링크 |
| 04 오늘의 처방 | 실행 카드 P1~P3 7장: 근거 수치·실제 답변 발췌·실행 순서·복붙 초안·복사·완료 체크(localStorage) |
| 05 2주 실행 캘린더 | 처방 7장을 오늘부터 날짜로 배치 + `.ics` 내려받기 |
| 06 AI가 실제로 한 말 | 질문별 6개 엔진의 최근 1주 답변 발췌·고른 브랜드(GenRank 링크)·인용 도메인 |
| 07 방법론 | 데이터·점수식·해석·주간 자동 갱신·원본 링크·출처 고지 |

스크린샷: `docs/screenshots/desktop-01-home-hero.png` … `desktop-10-question.png`, `mobile-01-home-hero.png` … `mobile-05-calendar.png` (1440×950 / 390×844, 실제 앱).

---

## 5. GenRank API 사용 (2026-12-25 수집 · 2026-12-26 주간 확인 1건)

- 모든 라우트 GET · `Authorization: Bearer <key>` · `language=ko` · CORS 없음 → **서버에서만 호출**.
- 한도(개발 트랙 키): 분당 30 · 하루 1,000 · 월 10,000. 일요일은 하루 100. 응답 헤더 `X-RateLimit-*`·`X-Quota-*`.
- 응답 필드 중 쓴 것: `categories`(622개·리더 3) · `categories/{key}/rankings`(rank·score·previous_rank) · `matrix`(엔진×엔티티 4주 mentions/trials) · `questions`(검색 관심도) · `questions/results`(엔진별 답변 발췌·엔티티·인용) · `citations`(유형 9종·도메인·대표 URL) · `graph`(동시 언급) · `entities/{id}/overview` · `models` · `runs`.
- 실시간 진단 1회: 약 10 + N건(활성 질문 수, 보통 16~18건). 서버 10분 메모리 캐시.
- 2026-12-26 00:16 KST `tools/weekly_refresh.py` 확인: `/runs` 1건 사용, 최신 측정주 2026-12-20 = 스냅샷 동일 → 스냅샷 재수집 없음.

---

## 6. 진단 로직 (analysis.py)

- **엔티티 매칭**: 이름·별칭 정규화 매칭 → 순위권 여부. 매칭 없음 → “인덱스 미등재”(36칸 전부 사각지대).
- **AI 가시성 점수(0~100)** = Σ(언급 × 엔진 가중치) / Σ(측정 × 엔진 가중치) × 100 (36칸, 분모 24.0).
- **히트맵 상태**: 0=사각지대 / <0.25 약함 / <0.5 보통 / ≥0.5 강함.
- **진단 한 줄**: 순위·칸 비중·집중도·최대 가중 엔진 0회 여부 합성.
- **점령 시뮬레이터**: 칸 (q,m)을 4/4로 채울 때 Δ = (4 − 언급) × 가중치(m) / 24.0 × 100.
- **갭**: 질문·엔진·출처 유형·도메인(1위만 가진 출처 / 내 출처)·키워드·동시 언급·제품명 분산(참고 합산, 공식 순위 아님 명시).
- **처방 생성(결정론적)**: ① 안 부르는 최대 가중 엔진 → 제품 페이지 ‘사실 블록’+FAQ ② 사각지대 질문 상위 2개 → 네이버 블로그 비교글 ③ 네이버 AI 탭 → 쇼핑 상품명·속성 ④ 유튜브 쇼츠 15초 대본 ⑤ 커뮤니티 답변 ⑥ 디렉토리 등재 점검. 초안 수치는 대괄호 placeholder.
- **캘린더**: P1 → 오늘·+1일, P2 → +2~4일, P3 → +5~9일.

---

## 7. 보안·라이선스

- API 키: 서버 환경변수만. `/api/*` 응답·HTML·JS·스냅샷 어디에도 키 없음(커밋 전 `grk_`·`Bearer `·`GENRANK_API_KEY=` 패턴 스캔 0건).
- 실시간 모드도 클라이언트가 아니라 서버가 GenRank를 호출. 데모 모드는 외부 호출 0회.
- 출처/라이선스: 화면 곳곳 `출처: GenRank.com`, 방법론에 약관 §3·“가공한 진단이며 공식 입장·보증 아님” 명시. 원본 수치(순위·점수·언급 수)는 변형하지 않음. 파생 값(가시성 점수, 제품명 분산 합산, 시뮬레이터)은 파생임을 라벨링.
- 오류 처리: `DEMO_SNAPSHOT_MISSING`(→ 실시간 전환 버튼), `LIVE_KEY_MISSING`, `RATE_LIMITED`/`QUOTA_EXCEEDED`(Retry-After 안내), `NO_ACTIVE_QUESTIONS`, `UPSTREAM_*`.

---

## 8. 검증 (2026-12-26)

`python3 tools/shoot_v2.py` — Playwright(Chromium) 16개 검사 **전부 PASS**, 콘솔·페이지 에러 0:
히어로 수치 2건 · 칸 클릭 상세 갱신 · 시뮬레이터 버튼·점수 변화·선택 칩 · 완료 체크 진행·새로고침 유지 · 캘린더 7행 · GenRank 외부 링크 100+ · ‘한눈에’ 0 · 폼 제출 → `/b/…` 이동 · 브랜드 페이지 제목 · 카테고리 → 브랜드 링크 10+ · 질문 페이지 발췌 4+ · 모바일 가로 넘침 없음.

그 밖에 확인한 것:
- `/api/health` · `/sitemap.xml` · `/robots.txt` · `/api/plan/…ics`(VEVENT 7개, CRLF, 줄 접기 ≤75바이트) · `public/og/*.png` 6종 200 · 별칭 슬러그 301 · 없는 `/q/…` 404 안내 · 없는 카테고리 실시간 안내 페이지.
- og:image 6종 육안 확인(`read_file`), 데스크톱·모바일 스크린샷 15장 육안 확인.
- 실시간 API 1회(라이브 배포 후): 헬스장 × 스포애니 → 1위/272 · 41.6/100 · 26/48칸, 호출 16건.

---

## 9. 출처
- GenRank.com API v2 문서: https://www.genrank.com/api/v2/docs.md (사본 `docs_api_v2.md`, 2.13.1)
- 데이터: GenRank.com 한국어 인덱스, 측정주 2026-12-20 (2026-12-19 UTC 실행 완료, 2,938/2,938 질문)
- 출처 표기: **출처: GenRank.com**
