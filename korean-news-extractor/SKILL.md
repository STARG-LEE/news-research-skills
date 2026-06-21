---
name: korean-news-extractor
description: >-
  Extract structured data (title, published/modified datetime, press name,
  reporter, full article body, thumbnail, summary) from Korean news article
  URLs. Use this whenever you need to scrape, crawl, parse, or collect the
  contents of Korean news articles — a single link or a bulk list (CSV/JSONL) —
  whether they are Naver News links (n.news.naver.com) or direct 언론사 website
  links (조선·중앙·연합·전자신문·지역지·전문지 등). It prefers the Naver mirror when
  available and otherwise crawls the original outlet using a per-press selector
  registry plus a readability fallback that generalizes to the long tail of
  Korean news sites. Trigger for any request about getting 본문/제목/날짜/발행시각/기자
  out of Korean news URLs, building a Korean news corpus from a list of links,
  or turning collected news links into structured rows — even if the user does
  not say the word "skill".
---

# Korean News Extractor

Turn Korean news article URLs into clean structured records. Built from a survey
of ~45 Korean news domains; designed to generalize to the ~120+ domain long tail.

## When to use
- "이 기사 본문 가져와줘", "뉴스 링크에서 제목·날짜·기자 뽑아줘"
- A CSV/JSONL of news URLs that needs body + metadata filled in (corpus building)
- Mixed Naver-mirror and direct-press links

## What it extracts
`title, published_at, modified_at, press, reporter, body, summary, image,
url, naver_url, domain, source, body_method, chars, ok, error`

Datetimes are normalized to `YYYY-MM-DD HH:MM`. `ok` is true when a real body
(≥150 chars) was extracted.

## How to run
The engine is `scripts/extract.py` (needs `requests` + `lxml`).

Single article:
```bash
python scripts/extract.py "https://www.yna.co.kr/view/AKR..."
# press link + known Naver mirror (mirror is preferred automatically):
python scripts/extract.py "<press_url>" --naver "https://n.news.naver.com/mnews/article/..."
```

Batch (CSV must have a `url` column; `naver_url` is used first when present):
```bash
python scripts/extract.py --batch articles.csv --out bodies.jsonl --workers 5
```
Batch is resumable — re-running skips URLs already in the output JSONL. Body
fetches hit many different domains, so parallel workers are safe here (unlike
Naver *search* paging, which must stay sequential).

## Extraction strategy (why this order)
1. **Naver mirror first.** If an `n.news.naver.com` (or sports/entertain) link
   exists, use it — every outlet shares the same `#dic_area` body + standard
   metadata, so extraction is clean and uniform.
2. **Metadata via meta/JSON-LD.** Title (`og:title`/JSON-LD), published &
   modified time (`article:published_time`/JSON-LD `datePublished`), press
   (`og:site_name`), reporter (JSON-LD author / byline regex). These are
   near-universal across Korean outlets, so they work even when the body
   selector is unknown.
3. **Body, layered:** (a) per-domain override → (b) CMS-family selectors
   (`itemprop=articleBody`, `#article-view-content-div`/`.article-body`) →
   (c) readability (densest text block, link-heavy blocks rejected) →
   (d) JSON-LD `articleBody` → (e) Arc XP `Fusion.globalContent` embedded JSON
   (recovers JS-rendered sites like 조선) → (f) `og:description` summary. The
   readability + embedded-JSON layers let unknown/JS-rendered outlets still
   yield a body, so you rarely need a new per-domain rule.

## Extending it
Most new outlets work via the family/readability layers automatically. Add a
per-domain rule only when the body comes out wrong (junky or short):

- Open `scripts/extract.py`, edit the `DOMAIN_BODY` dict:
  ```python
  "example.co.kr": ['//*[@id="real_body_container"]'],   # XPath, tried longest-first
  "jsonly.com":    None,   # JS-rendered: no static body → relies on Naver mirror
  ```
- See `references/press_rules.md` for the surveyed structure of known domains
  and how to find a new outlet's selector.

## Self-extending: auto-learn new outlets
You don't have to hand-author a rule for every outlet. `scripts/discover.py`
analyzes outlets the extractor missed and learns their reporter/date location
automatically — it fetches sample articles, detects the field via meta tags,
JSON-LD, or a verified byline-element XPath, and writes `learned_rules.json`.
`extract.py` auto-loads that file on startup and merges it (built-in rules win),
so a learned outlet is applied on the next run with no code edit.

```bash
# after a batch run, learn every outlet whose reporter came up empty:
python scripts/discover.py --from-jsonl bodies_<keyword>.jsonl --min-count 1
# or one outlet by hand:
python scripts/discover.py example.co.kr "https://example.co.kr/article/123" "https://.../456"
python scripts/discover.py --show          # view learned rules
```

`scripts/backfill.py` fills whatever is still empty by re-fetching the **other
source** for that record: a row extracted from the Naver mirror is missing the
reporter? — it re-fetches the original press URL and applies that outlet's rule
(and vice-versa). Whatever remains genuinely absent (unbylined wire copy, login
-gated body, one-line stub) is written to `gaps_<keyword>.csv` with a reason, so
a human can review or hand-fill those few.

```bash
python scripts/backfill.py bodies_<keyword>.jsonl      # cross-fill, then list gaps
```

Full self-improving loop — each step is automatic, only the last `gaps_*.csv`
needs a human:
```
extract --batch → discover --from-jsonl → extract --batch → backfill
```
On 2024-09-13 (412 articles) this loop drove **reporter and date coverage to
100%** and **body to 99.5%**; the single leftover is a genuine one-sentence
breaking-news flash.

## Known limits & recovery tricks
- **JS-redirect shims** (e.g. thebell.co.kr `ArticleView.asp`) serve a tiny page
  that bounces to the real article via `location.href`. The extractor detects a
  small page with a `location.href`/`location.replace` target and follows it
  (preferring the non-mobile URL), so these are recovered automatically.
- **chosun.com / biz.chosun.com** embed the body as Arc XP `Fusion.globalContent`
  JSON — recovered automatically (`body_method: arc`).
- **hankyung.com** often returns HTTP 403 to bots — provide the Naver mirror.
- **Bylines beyond 기자**: 연구원·애널리스트·편집위원·전문위원·칼럼니스트 (analyst/
  columnist authors, e.g. 아이투자 "김명선 연구원") are captured too; team/AI
  authors (미디어팀·AI리포터) fall back to the article-author meta. Odd date
  formats like `24.09/13 15:37` (2-digit year) are normalized.
- **doc-mutation safety**: body cleaning runs on a `deepcopy`, so it never
  deletes the byline/reporter element before the reporter is read.
- Genuinely empty cases — one-line breaking-news flashes — return the short
  summary with `ok: false`. That is the only thing left unfilled.
