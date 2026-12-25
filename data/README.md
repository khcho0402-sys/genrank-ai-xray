# data/

- `raw/` — 2026-12-25 (KST)에 `tools/fetch_genrank.py`로 받은 GenRank.com API v2 원본 응답 12개.
  `_manifest.jsonl`에 요청별 경로·상태·남은 한도(`X-Quota-*`) 기록. API 키는 저장하지 않음.
- `demo/` — `tools/build_demo.py`가 `raw/`에서 만든 데모 캐시.
  - `categories_index.json` : 한국어 인덱스 카테고리 622개(자동완성용)
  - `snapshots_index.json` : 데모로 바로 진단 가능한 스냅샷 목록 + 프리셋
  - `snapshot_products-health-sports-nutrition.json` : 스포츠 영양 보충제 스냅샷(485KB)

데이터 라이선스: GenRank.com 약관 §3 (출처 표기: Source: GenRank.com, 변형·재배포 금지 준수).
