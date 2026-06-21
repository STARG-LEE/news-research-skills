---
name: article-pipeline
description: >-
  End-to-end pipeline for the "기사 밀어내기"(article-flooding) research: for a given
  company/event, collect Naver news daily, extract article bodies, classify each
  article (관련/무관 + category) with a multi-agent Workflow, and load the result
  into the school-server MySQL database `articlepush` (one table, a `company`
  column). Use whenever building or extending the per-company news corpus + DB for
  this study (고려아연, 홈플러스, 오스템·락앤락·남양유업·큐텐티메프·해피머니·머지포인트·위메프·티몬 등
  PE/비PE 부정이슈 사건), or when the user says "이 회사도 수집해서 DB에 적재", "같은 프로세스로",
  "articlepush". For body extraction it delegates to the korean-news-extractor skill.
---

# Article Pipeline

회사(이벤트)별로 **수집 → 본문추출 → 분류 → DB적재**를 동일 프로세스로 반복하는 파이프라인.
기사밀어내기(PE/비PE 부정이슈 단위근) 연구용. 모든 스크립트는 데이터 작업폴더에서 실행.

## When to use
- "○○ 회사도 24년 3월~26년 6월로 수집해서 DB에 적재해줘"
- 기존 회사 수집기간 확장(예: 고려아연 ~2026-01-23)
- "지금과 똑같은 프로세스로", "articlepush DB"

## 5 steps

### 1. 수집 (Naver 일별, sort=1 최신순)
```bash
KW=홈플러스 SD=2024-03-04 ED=2026-06-20 python scripts/collect.py
```
일별 체크포인트 `daily_counts_<KW>.csv` / `articles_<KW>.csv`(date,press,title,url,naver_url). 재실행 시
미수집 날짜만 이어감. **반드시 sort=1**(관련도순은 꼬리 클러스터 과소집계). Naver 차단 방지 위해
**여러 회사 동시 수집 금지**(순차). 일평균 예: 고려아연~65, 홈플러스~94. 회생/분쟁 급증기 주의.

### 2. 본문추출 (korean-news-extractor 스킬)
```bash
python <korean-news-extractor>/scripts/extract.py --batch articles_<KW>.csv --out bodies_<KW>.jsonl --workers 6
```
본문/기자/발행일 99%+. 신규 URL만 이어서 추출. (커버리지·복구 규칙은 그 스킬 참조.)

### 3. 분류 배치 생성 → Workflow
```bash
python scripts/make_batches.py bodies_<KW>.jsonl batches_<KW>   # 150건/배치, 파일목록(JSON) 출력
```
`scripts/classify_workflow.js` 의 **COMPANY/CONTEXT/CATS** 를 이벤트에 맞게 수정 후, Workflow 툴을
`args=[배치파일목록]`, `script=<classify_workflow.js 내용>` 으로 호출. 각 에이전트=배치 1개(~150건),
**enum 스키마 강제**로 라벨 드리프트 0. ⚠️ **rate-limit**: 16-way 동시는 "Server temporarily limiting"
터짐 → 스크립트가 **6개씩 순차 웨이브**로 throttle(이미 반영). 실패 배치는 재호출하면 됨(멱등).

### 4. 집계 (분류결과 → 맵 + 최종 CSV)
```bash
KW=홈플러스 BODIES=bodies_홈플러스.jsonl python scripts/aggregate.py <wf_result1.json> [wf_result2.json ...]
```
워크플로우 결과(또는 `{"batches":[...]}` 부분저장본) 병합 → `classified_map_<KW>.json` + `bodies_<KW>_classified.csv`.
enum 라벨이라 정규화 불필요(HTML 엔티티만 해제). 미분류 잔건은 제목 보고 맵에 수동 패치 후 재실행.

### 5. DB 적재 (멱등, 회사별)
```bash
DB_HOST=… DB_USER=… DB_PASS=… PYTHONIOENCODING=utf-8 \
  python scripts/db_load.py bodies_<KW>_classified.csv 홈플러스
```
`articlepush.articles` 에 `company=<회사>` 로 적재(기존 같은 회사 행 DELETE 후 재적재 = 멱등).
`published_dt` 자동 파싱(시계열용). cp949 콘솔이 em-dash 못 쓰니 `PYTHONIOENCODING=utf-8` 권장.

## DB
MySQL DB **`articlepush`**, 테이블 **`articles`**. 접속은 **환경변수**(`DB_HOST`/`DB_PORT`/`DB_USER`/`DB_PASS`/`DB_NAME`)
로만 — 코드/문서에 비밀 하드코딩 금지. 스키마·카테고리 체계는 `references/db_schema.md`, `references/categories.md` 참조.

## 워크플로우 결과 파싱 팁
Workflow 출력 파일은 `{"result":{"batches":[...]}}`. 잘리면(>truncation) 알림이 아니라 **출력 파일**을
읽어 파싱. 성공 배치만 추려 `{"batches":[...]}` 로 저장해두면 부분 진행분이 안 날아감.
