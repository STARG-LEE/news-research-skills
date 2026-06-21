# news-research-skills

한국 뉴스 기반 연구를 위한 [Claude Code](https://claude.com/claude-code) 스킬 모음집.
각 스킬은 하위 폴더에 들어 있고, `~/.claude/skills/` 아래로 복사하면 바로 사용된다.

## Skills

### [`korean-news-extractor`](korean-news-extractor/)
한국 뉴스 기사 URL → 구조화 레코드(제목·발행/수정시각·언론사·기자·본문·요약·이미지).
네이버 미러(`n.news.naver.com`) 우선, 없으면 언론사 원문을 per-press 셀렉터 레지스트리 +
readability 폴백으로 크롤링. 단건/대량(CSV·JSONL) 모두 지원. 본문/기자/발행일 99%+.
- 실행: `python korean-news-extractor/scripts/extract.py --batch <urls.csv> --out <bodies.jsonl> --workers 6`
- 의존성: `requests`, `lxml`

### [`article-pipeline`](article-pipeline/)
회사(이벤트)별 **수집 → 본문추출 → 분류 → DB적재** 전체 파이프라인.
PE/비PE 부정이슈 "기사 밀어내기" 연구용. 본문추출은 `korean-news-extractor` 에 위임.
- Naver 일별 수집 → 본문추출 → 150건/배치 분류(멀티에이전트 Workflow, enum 라벨 강제,
  rate-limit 회피용 6개씩 throttle) → MySQL `articlepush.articles` 멱등 적재(`company` 컬럼).
- 의존성: `requests`, `lxml`, `pymysql`

## 설치
```bash
git clone https://github.com/STARG-LEE/news-research-skills.git
cp -r news-research-skills/korean-news-extractor ~/.claude/skills/
cp -r news-research-skills/article-pipeline      ~/.claude/skills/
```

## DB 접속 (article-pipeline)
비밀은 **코드/문서에 하드코딩하지 않는다.** 환경변수로만 주입:
```bash
export DB_HOST=...    # MySQL 호스트
export DB_PORT=3306
export DB_USER=...
export DB_PASS=...
export DB_NAME=articlepush
```
`.env.example` 참고. 스키마는 `article-pipeline/references/db_schema.md`.

## [`colab/`](colab/) — 학생용 Colab 파이프라인 (Claude Code 불필요)
이슈(회사) 한 건을 **수집 → 본문추출 → 분류(gpt-4o-mini) → DB적재 → 임베딩(bge-m3) → 분석**까지
Colab에서 함수 호출만으로 실행. PE/비PE 부정이슈 "기사 밀어내기" 연구 실습용.
- `이슈분석_학생용.ipynb` — 스텝별 노트북 (Colab 업로드 후 Run all). 8개 이슈 설정 내장.
- `event_pipeline.py` — 파이프라인 함수 모듈 (collect/extract/classify/load/embed/analyze).
- 비밀은 **Colab Secrets**로: `OPENAI_API_KEY`, `DB_HOST`/`DB_USER`/`DB_PASSWORD`, `MID_HOST`/`MID_USER`/`MID_PASSWORD`.
- 분석: 생산량(찍어내기)·일별 동조화(코사인)·패널 단위근(충격 끈끈함).

## License
MIT
