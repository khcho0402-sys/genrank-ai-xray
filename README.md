# AI 사각지대 X-Ray — GenRank 2027 공모전 개발 트랙 MVP

> "순위표엔 있어도, AI 답변엔 없는 브랜드."
> 업종·브랜드를 넣으면 **AI 엔진 × 실제 질문 히트맵**으로 어디서 이름이 빠지는지 보여주고, **갭 분석**과 **오늘 바로 고칠 체크리스트·복붙 초안**까지 만들어 주는 진단서 웹앱.

- 데이터: **GenRank.com API v2** (한국어 인덱스, 측정주 2026-12-20, 방법론 v7.2)
- 출처 표기: **Source: GenRank.com** (약관 §3 준수 — 화면 하단·진단서마다 표기, 진단은 가공임을 명시)
- 구현: Python 3.12 + Flask(정적 UI + API 프록시) · 프런트는 빌드 없는 vanilla JS/CSS · 외부 LLM 미사용(결정론적 규칙 엔진)

---

## 1. 실행

```bash
cd work/genrank_xray
GENRANK_API_KEY=grk_... python3 server.py --port 8787     # 키는 선택(데모만 쓸 땐 없어도 됨)
# → http://127.0.0.1:8787
```

- 키는 **서버 환경변수에서만** 읽는다 (`live_genrank.api_key()`). `public/` 어디에도 키가 없다.
- 키가 없으면 UI의 ‘실시간 API’ 탭이 비활성되고, ‘데모 데이터’로만 동작한다.
- 의존성: `flask` · `gunicorn`. `requirements.txt` 참고.

### 무료 호스팅 배포 (Render)
저장소에 `render.yaml`(Blueprint) · `Procfile` · `requirements.txt`(gunicorn 포함)가 있어 Render 무료 플랜에 그대로 올라간다.

1. https://dashboard.render.com → **New → Blueprint** → 저장소 `khcho0402-sys/genrank-ai-xray` 선택
2. `GENRANK_API_KEY` 입력 칸에 GenRank API 키를 넣는다 (`sync: false` — 저장소에 키 값은 없다)
3. **Apply** → 빌드 `pip install -r requirements.txt` · 실행 `gunicorn server:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120` · 헬스체크 `/api/health`

- 무료 플랜은 15분 이상 요청이 없으면 잠들고, 다음 첫 요청 때 깨어나는 데 30~60초 걸린다.
- 키 없이 배포해도 데모 데이터는 그대로 동작한다 (`/api/health`의 `live_key_configured: false`).

### 무료 호스팅 배포 (Vercel · 현재 라이브)
**라이브: https://genrank-ai-xray.vercel.app** (Vercel Hobby · `main` 푸시 시 자동 재배포)

Vercel은 `requirements.txt`의 `flask`와 루트의 `server.py`(`app`)를 Flask 프레임워크 프리셋으로 자동 인식해 모든 경로를 하나의 Python 함수로 서빙한다. `vercel.json`에 `maxDuration` 60초(실시간 진단 1회가 GenRank API를 10~19번 호출)와 `includeFiles: public/**`를 둔다 — `public/`은 Vercel이 정적 폴더로 따로 빼서 함수 번들에서는 빠지므로 함수에 포함시켜야 `send_from_directory`가 500 없이 동작한다.

1. https://vercel.com/new → `khcho0402-sys/genrank-ai-xray` 저장소 Import (Framework Preset: Flask, Root Directory: `./`)
2. Settings → Environment Variables 에 `GENRANK_API_KEY` 추가 (값은 저장소에 없다 · Secret 타입)
3. Deploy → `/api/health` 에서 `live_key_configured: true` 확인

### 데모로 바로 보기
랜딩의 프리셋 3개:
1. **빙그레 더:단백 (4위 · 갭 진단 예시)** ← 영상·심사 시연용 메인
2. **옵티멈 뉴트리션 (1위 · 벤치마크)**
3. **내 브랜드 예시: 루덴 프로틴 (인덱스 미등재)** ← 0회 언급 = 36칸 전부 사각지대 케이스

딥링크: `http://127.0.0.1:8787/#cat=products-health-sports-nutrition&brand=빙그레%20더단백` (실시간은 `&mode=live`)

---

## 2. 화면 구성 (진단서)

| 섹션 | 내용 |
|---|---|
| 헤더+KPI | 카테고리/브랜드 · 측정주 · 방법론 · 4주 순위 추이 · **AI 가시성 점수(0~100)** · 순위 · 이름 불린 칸 · 사각지대 질문 · 안 부르는 엔진 · **진단 한 줄** |
| 01 사각지대 히트맵 | 행=AI 엔진(가중치 순), 열=활성 질문. 칸 = 4주 언급 횟수/측정 4회. 0=줄무늬(사각지대), 약함/보통/강함 3단계. **칸 클릭 → 그 엔진이 그 질문에서 고른 브랜드 · 인용 출처 · 실제 답변 발췌** |
| 02 갭 분석 | ① **제품명 분산**(같은 브랜드·제품명이 GenRank 인덱스에서 몇 개 엔티티로 쪼개져 있는지) ② 질문 커버리지 ③ 엔진 커버리지(엔진별 주 인용 출처 유형) ④ 출처 유형 비중 ⑤ 도메인 갭(1위만 가진 출처 / 내가 가진 출처) ⑥ 키워드 갭 ⑦ 함께 불리는 경쟁사 |
| 03 오늘의 처방 | 사각지대를 겨냥한 **실행 카드 P1~P3** (7개). 카드마다 근거 수치·실제 답변 발췌·실행 순서·**복붙 초안**(제목/목차/FAQ/상품명/쇼츠 대본/커뮤니티 답변) + 복사 버튼 + 완료 체크(localStorage) |
| 04 AI가 실제로 한 말 | 질문별 6개 엔진의 최근 1주 답변 발췌(260자)·고른 브랜드·인용 도메인 |
| 05 방법론 | 점수식·데이터·해석의 한계·출처 고지 |

프리뷰 스크린샷 (1440px/390px, 실제 앱 화면): `downloads/genrank_xray_preview_1_landing.png` … `_6_mobile_report.png`

---

## 3. 폴더 구조

```
work/genrank_xray/
├── server.py                # Flask: 정적 UI + /api/bootstrap · /api/brands · /api/diagnose(DEMO|LIVE)
├── analysis.py              # 진단 엔진: 스냅샷 → 점수·히트맵·갭·처방(결정론적)
├── live_genrank.py          # GenRank API v2 실시간 호출 → 스냅샷 (서버 전용 키)
├── snapshot_builder.py      # API 원본 → 스냅샷 스키마 (DEMO·LIVE 공용)
├── public/                  # index.html · styles.css · app.js · favicon.svg · fonts/(Pretendard)
├── data/
│   ├── raw/                 # 2026-12-25 수집한 API 원본 12개(+_manifest.jsonl 한도 기록)
│   └── demo/                # categories_index.json(622개) · snapshot_products-health-sports-nutrition.json · snapshots_index.json
├── tools/
│   ├── fetch_genrank.py     # API 호출+캐시 헬퍼 (한도 헤더 기록)
│   ├── build_demo.py        # raw → demo 스냅샷
│   ├── shoot.py             # Playwright 스크린샷·스모크(데모 / --live)
│   └── smoke_extra.py       # 미등재·1위·체크 저장·복사·캐시없음 카테고리 스모크
├── video_script_v1.md       # 영상 트랙 42초 숏폼 대본(컷 시트·캡션·표기)
├── docs_api_v2.md           # GenRank API v2 문서 사본(2026-12-25)
├── requirements.txt
└── README.md
```

---

## 4. GenRank API 사용 결과 (2026-12-25, KST)

### 엔드포인트 확인 사항
- 모든 라우트 GET · `Authorization: Bearer <key>` · **`language=ko` 필수** · CORS 헤더 없음 → **반드시 서버에서 호출**.
- 한도(개발 트랙 키): **분당 30 · 하루 1,000 · 월 10,000**. 일요일(12/27·1/3·1/10)은 하루 100건으로 축소. 응답 헤더 `X-RateLimit-*`, `X-Quota-*`로 남은 양 확인 가능.
- `/questions/results?slugs=…`는 **질문 수만큼 일일 한도를 소모**(6질문=6건).
- 한국어 인덱스 패널(엔진 6개, 가중치): GPT-6 Luna 25% · Naver AI Briefing 23% · Claude Haiku 5.5 19% · Gemini 3.5 Flash-Lite 16% · Google AI Overviews 9% · Naver AI Tab 8%. (Google AI Mode·Copilot 등은 2026-12-05부로 retired)
- 카테고리 트리: 622개. 활성 질문·브랜드 수·리더 3개를 `/categories?language=ko` 한 번으로 전부 확보(358KB).
- 응답 필드 중 X-Ray에 쓴 것: `categories/{key}/rankings`(rank, score, previous_rank) · `matrix`(엔진×엔티티 4주 mentions/trials, `pin=`으로 임의 엔티티 행 고정) · `questions`(검색 관심도 score, intent, topic) · `citations`(유형 9종·도메인·대표 URL) · `graph`(동시 언급) · `questions/results`(엔진별 응답 발췌·엔티티·인용·`cells_4w`) · `entities/{id}/overview`(사이트·co-mentions·sources·trend) · `models` · `runs`.

### 오늘 사용한 호출 (누적 37건 / 남은 하루 963건 · 월 9,963건)
| 용도 | 호출 |
|---|---|
| 데모 데이터 (12요청, 18한도) | runs, models, categories(q=보충제 / 전체), rankings(30), matrix(15), questions(50), citations(20×3url), graph(20/10), questions/results(6질문), entities/{빙그레·옵티멈}/overview — 원본은 `data/raw/` |
| 스모크: 실시간 1회 (16건) | 카테고리 ‘헬스장’ × 브랜드 ‘스포애니’ → 1위/272 · 가시성 41.6/100 · 26/48칸 (정상 렌더 확인) |
| 헤더 확인 (1건) | /runs |

### 실시간 모드 비용 (진단 1회)
카테고리 1 + rankings 1 + questions 1 + matrix 1 + **questions/results N(활성 질문, 최대 8)** + citations 1 + graph 1 + models(1시간 캐시) + entities/search 1 + overview 2 = **약 10 + N건 (보통 16~18건)**.
→ 하루 1,000건 한도로 약 55~60회 진단 가능. 서버에 카테고리·브랜드 조합별 10분 메모리 캐시.

---

## 5. 진단 로직 (analysis.py)

- **엔티티 매칭**: `/entities/search`(실시간) 또는 스냅샷 디렉터리에서 이름·별칭 정규화 매칭 → 순위권 여부, `빙그레`처럼 부분 입력도 최상위 순위 엔티티로 매칭. 매칭 없음 → "인덱스 미등재"(전부 사각지대) 진단.
- **AI 가시성 점수(0~100)** = Σ(언급 × 엔진 가중치) / Σ(측정 × 엔진 가중치) × 100 (질문×엔진 4주 셀, 36칸).
- **히트맵 상태**: 0=사각지대 / <0.25 약함 / <0.5 보통 / ≥0.5 강함. 질문별 1위 브랜드는 엔진 가중 합산.
- **진단 한 줄**: 순위·칸 비중·집중도(한 질문 쏠림 %)·최대 가중 엔진의 0회 여부를 문장으로 합성.
- **갭**:
  - 질문: 질문별 내 언급 vs 1위 언급·검색 관심도
  - 엔진: 엔진별 언급/측정, 엔진 1위(매트릭스), 그 엔진이 주로 인용하는 출처 유형·도메인
  - 출처: 카테고리 인용 유형 9종 비중, 상위 도메인 표(1위 인용 여부/내 인용 여부), **1위만 가진 출처**, 내가 가진 출처
  - 키워드: 질문 문장에서 규칙 기반으로 뽑은 키워드(covered/blind)
  - 동시 언급: 내 co-mentions vs 1위 co-mentions (겹침 표시)
  - **제품명 분산**: 브랜드명 토큰(불용어 제외)을 공유하는 다른 엔티티를 찾아 합산(참고치, 공식 순위 아님 명시)
- **처방 생성(결정론적)**: ① 안 부르는 최대 가중 엔진 → 제품 페이지 ‘사실 블록’(실제 인용 도메인·답변 발췌 근거) ② 사각지대 질문 상위 2개(관심도 순) → 네이버 블로그 비교글 초안(실제 인용된 글 제목 예시 포함) ③ 네이버 AI 탭(쇼핑 인용 6/6) → 상품명·속성·리뷰 요청 문구 ④ 유튜브 쇼츠 15초 대본 ⑤ 커뮤니티 답변(실제 인용된 질문 URL) ⑥ 디렉토리(pillyze) 등재 점검. 초안의 수치는 과장·날조하지 않도록 **대괄호 placeholder**.

---

## 6. 보안·라이선스 설계

- API 키: 서버 환경변수만. `/api/*` 응답·HTML·JS·스냅샷 파일 어디에도 키 없음. `public/`에 키를 넣지 않음.
- 실시간 모드도 클라이언트가 아니라 **서버가** GenRank를 호출(문서: "Call the API from a server … no CORS").
- 데모 모드: 외부 호출 0회 — 캐시 스냅샷만 사용.
- 출처/라이선스: 화면 곳곳 `Source: GenRank.com`, 방법론 섹션에 약관 §3·"가공한 진단이며 공식 입장·보증 아님" 명시. 원본 수치(순위·점수·언급 수)는 변형하지 않음. 합산·파생 값(가시성 점수, 제품명 분산 합산)은 파생임을 라벨링.
- 오류 처리: `DEMO_SNAPSHOT_MISSING`(→ 실시간 전환 버튼), `LIVE_KEY_MISSING`, `RATE_LIMITED`/`QUOTA_EXCEEDED`(Retry-After 안내), `NO_ACTIVE_QUESTIONS`.

---

## 7. 검증한 것 / 아직 안 한 것

**검증 완료 (2026-12-25)**
- 데모 3케이스 렌더: 빙그레 더:단백(4위·가시성 8.0·6/36칸·사각지대 질문 4/6·안 부르는 엔진 1/6=GPT-6 Luna 25%) / 옵티멈 뉴트리션(1위·17.3점·9/36칸) / 루덴 프로틴(미등재·0/36칸)
- 실시간 1회: 헬스장 × 스포애니 → 1위/272 · 41.6/100 · 26/48칸 (호출 16건) — 콘솔 에러 없음
- 히트맵 칸 클릭 → 상세 패널, 질문 열 클릭, 아코디언, 체크박스 localStorage 유지, 복사 버튼(클립보드 실제 값 확인), 인쇄 버튼, 데모 없는 카테고리 → 실시간 전환 안내
- Playwright 스크린샷: 데스크톱(1440×950)·모바일(390×844) — `tools/shoot.py`, `tools/smoke_extra.py` 오류 0
- GitHub 공개 저장소: https://github.com/khcho0402-sys/genrank-ai-xray (`main`, 시크릿 스캔 0건)
- Vercel 라이브(https://genrank-ai-xray.vercel.app): 정적 파일 200 · `/api/health` `live_key_configured: true` · 데모 진단 8.0/100·6/36칸 렌더 · 실시간 1회(헬스장 × 스포애니) 41.6/100·26/48칸 · 호출 16건, 약 6초

**아직 안 함 (규희님 확인 전 금지)**
1. GenRank 최종 제출 (참가번호 0706 · 배포 주소·GitHub 커밋 주소·공개 영상 주소·작품 설명 4항목)
2. 영상 렌더링·업로드 (대본만 작성, 크레딧 소모 없음)

---

## 8. 출처
- GenRank.com API v2 문서: https://www.genrank.com/api/v2/docs.md (사본 `docs_api_v2.md`, 2.13.1)
- 데이터: GenRank.com 한국어 인덱스, 측정주 2026-12-20 (2026-12-19 UTC 실행 완료, 2,938/2,938 질문)
- 출처 표기: **Source: GenRank.com**
