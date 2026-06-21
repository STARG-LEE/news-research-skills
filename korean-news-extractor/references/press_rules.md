# Korean news outlet structure reference

Surveyed from a real corpus (~45 most-common non-mirror domains). Use this when
the body for some outlet comes out wrong and you need to add a `DOMAIN_BODY` rule.

## Body-selector families (how the long tail clusters)

Most Korean outlets fall into a few CMS families, so a handful of selectors cover
the bulk:

| Family | Body selector | Who uses it |
|---|---|---|
| **articleView CMS** (뉴스ML / i-편한) | `#article-view-content-div` wrapped by `.article-body` | The long tail of 지역지·전문지: pinpointnews, ksilbo, choicenews, topstarnews, getnews, insightkorea, sporbiz, energydaily, enewstoday, todayenergy, enetnews, electimes, iusm, foodneconomy, fetv … (URL pattern `/news/articleView.html?idxno=`) |
| **itemprop standard** | `[itemprop="articleBody"]` | heraldcorp, asiatoday, etoday, betanews, ekn, joongang, sedaily, mk, fntimes, g-enews, wowtv |
| **Naver mirror** | `#dic_area` | any `n.news.naver.com` link |

These are handled by `FAMILY_BODY` in `extract.py` — no per-domain rule needed.

## Per-domain overrides (special cases in `DOMAIN_BODY`)

| Domain | Body selector | Note |
|---|---|---|
| ajunews.com | `.article_con` / `#articleBody` | |
| amenews.kr | `.basicView` | no published-time meta |
| donga.com | `.article_txt` / `.view_body` | |
| edaily.co.kr | `.news_body` | `#contents` is too greedy |
| news.kbs.co.kr | `#cont_newstext` | |
| news.mt.co.kr, moneys.mt.co.kr | `#textBody` | |
| news.tf.co.kr | `#readBody` | |
| newsis.com | `.viewer` / `.articleView` | |
| yna.co.kr | `.story-news` | |
| news.mtn.co.kr | `//article` | atomic-CSS; readability usually catches it |
| hankyung.com | `#articletxt` | often 403/JS → use Naver mirror |
| biz.chosun.com, chosun.com, it.chosun.com | `None` | Arc XP — body recovered from `Fusion.globalContent` JSON (`body_method: arc`) |
| thebell.co.kr | `None` | members-only body — not extractable |
| skyedaily.com | `#gisaview` / `.articletext2` | EUC-KR; **`m.skyedaily.com/news_view.html?ID=` is a JS shell → rewrite to `www.skyedaily.com/news/news_view.html?ID=` (see `_desktopize`)** |
| newstomato.com | `.rns_text` | readability grabs nav chrome otherwise |
| dnews.co.kr | `.view_contents` | 대한경제; readability grabbed menu (구독신청/기사제보) |
| kookje.co.kr | `.news_article` | 국제신문 newsbody.asp |
| weekly.donga.com, shindonga.donga.com | `.article_view` | |
| nongmin.com | `.news_txt` / `.news_content_box` | |
| ytn.co.kr | `#CmAdContent` / `.paragraph` | body mixed with player script; these isolate the article |
| news1.kr | **Next.js — `_news1_extract` adapter** | see "JS-rendered" section below |

## Universal metadata (works across almost all outlets)
- **Title**: `og:title` → `twitter:title` → JSON-LD `headline` → `<title>` (site suffix stripped)
- **Published**: `meta[property=article:published_time]` → JSON-LD `datePublished` → visible 입력/등록 date regex
- **Modified**: `meta[property=article:modified_time]` → JSON-LD `dateModified`
- **Press**: `og:site_name` → JSON-LD `publisher.name` → domain
- **Reporter**: JSON-LD `author.name` → `XXX 기자` byline regex
- **Image/Summary**: `og:image` / `og:description`

Coverage in the survey: `article:published_time` ~85%, `og:title` ~93%,
JSON-LD ~73%. That is why metadata is reliable even when the body selector is not.

## Reporter & published-date field map (per outlet)

Where the **reporter (기자)** and **published time** live, verified per outlet.
Implemented in `DOMAIN_REPORTER` / `DOMAIN_DATE` in `extract.py`. Date is
`meta article:published_time` unless noted.

| Outlet | reporter location | date note |
|---|---|---|
| hankyung.com | JSON-LD `author.name` (no 기자 suffix; co-authors comma-joined) | JSON-LD; `/article/` is Cloudflare-blocked → use Naver mirror or `/amp/{id}` |
| magazine.hankyung.com | `div.writer-info span.name` | meta |
| sedaily.com | `div.byline p.writer` (one `<p>` per reporter) | meta |
| biz.chosun.com / chosun.com | JSON-LD `author.name` (Arc XP, body+byline JS-rendered) | meta `article:published_time` is **UTC `…Z`** → +9h to KST |
| yna.co.kr | meta `author` (name only) | meta |
| edaily.co.kr | `p.reporter_name` | meta |
| mk.co.kr | `.editor_name` (h4) | meta |
| news.mt.co.kr / moneys.mt.co.kr | meta `author` | meta |
| biz.sbs.co.kr | JSON-LD `author.name` | JSON-LD |
| news.einfomax.co.kr | meta `og:article:author` | meta |
| view.asiae.co.kr | meta `article:author` (name only) | meta |
| news1.kr | **`_news1_extract` adapter** — `articleView.author` / `reporter_box` | `published_time` (ISO) from `__NEXT_DATA__`, not page |
| newstomato.com | `b.hc_name` (name only, no 기자 suffix) | meta |
| news.heraldcorp.com | meta `author` (name only) | meta |
| bloter.net | `article.writer strong.name` | meta |
| businesspost.co.kr | `div.author_info span[1]` | meta |
| news.tf.co.kr | `li.editor` | meta |
| news.dealsitetv.com | `.nis-reporter-name` | meta |
| topdaily.kr | `span.byline-top` | `span.published_at` (no meta) |
| asiatime.co.kr | `#writeName` | `입력 YYYY-MM-DD HH:MM` regex (no meta) |
| newsis.com | `[지역=뉴시스] 이름 기자` regex in body | JSON-LD |
| fnnews.com | `.article-view__reporter` | meta |
| dailian.co.kr | `p.reporter` (incl. email → stripped) | meta |
| pinpointnews.co.kr | `strong.name` | meta |
| itooza.com | byline `.writer` → "김명선 **연구원**" (analyst byline) | `24.09/13 15:37` 2-digit-year regex |
| thebell.co.kr | front page after JS-redirect → `윤준영 기자` | visible 입력 date |

Outlets not listed fall through to the generic chain: meta `author` → JSON-LD
`author.name` → byline regex over the body head/tail (`(서울=연합뉴스) 홍길동 기자`,
`홍길동 기자 email`). To add an outlet, drop a `("xpath"|"meta"|"jsonld"|"regex", rule)`
entry into `DOMAIN_REPORTER`.

## JS-rendered sites & the "false-success" trap

A body that is ≥60 chars is **not** proof of success. When the article is
JS-rendered, the static HTML has no body, and the readability layer silently
falls back to whatever static text is densest — usually **nav/menu chrome**
(`로그인 회원가입 구독신청 회사소개 …`) or the **footer** (`대표이사 … 무단 전재 및 재배포 금지`).
These pass the length check but are garbage for downstream embedding. Audit for
them by counting menu/footer tokens in `body[:250]` (≥3 menu tokens ⇒ junk).

Recovery, in order of preference:
1. **Embedded JSON** — many "SPA" sites still ship the article in a script blob.
   - **Next.js `__NEXT_DATA__`**: `news1.kr` → `props.pageProps.articleView`
     (`contentArrange` block list = body, `published_time`, `author`/`reporter_box`).
     Handled by `_news1_extract`; add a sibling adapter for other Next.js outlets.
   - **Arc XP `Fusion.globalContent`**: chosun family (`body_method: arc`).
2. **Mobile→desktop URL rewrite** — a mobile host may be a pure JS shell while the
   desktop path is static. `m.skyedaily.com/news_view.html?ID=` (shell) →
   `www.skyedaily.com/news/news_view.html?ID=` (static). See `_desktopize`.
3. **Naver mirror** — if `naver_url` exists, `#dic_area` is always clean. Mirror
   fetch can still fail/redirect for some outlets (mk, kbs), so it is a fallback,
   not a guarantee.
4. If none apply, the body is genuinely unrecoverable statically — leave it
   (don't impute). Known residual JS/blocked: `news.kbs.co.kr`, `hankyung.com`,
   `mk.co.kr`, `ekn.kr` (~0.1% of a 고려아연 corpus).

**Date widgets** — sites with a live "이 시간 주요기사 / Update : <today>" widget
(`paxetv.com`, `skyedaily.com`) leak today's date into the date-fallback. The
fallback skips any date-text containing `update|업데이트|수정|최종`; prefer a real
`입력 YYYY-MM-DD HH:MM` regex (`DOMAIN_DATE`) over the widget.

## Residual-recovery round (verified per-domain on a 70k corpus)

A 30-domain audit of the last ~1,500 residual failures found most were recoverable;
the rules below are now in `extract.py`. Equally important — what is *genuinely*
unrecoverable (don't keep retrying these):

**Recovered (rules added):**
- **news1.kr photos** (`/photos/view/`): no `articleView` in `__NEXT_DATA__`; the
  caption body + reporter live only on the **Naver mirror** (`#dic_area`) — re-fetch
  mirror-first. The `_news1_extract` adapter covers `/articles/` & section paths only.
- **news.kbs.co.kr**: static page is menu-chrome and the mirror carries only a
  1-sentence anchor lead (~59 chars). Full body is in the internal API
  `GET /api/getNewsInfo?newsCode={ncd}` → `data.originNewsContents` (HTML),
  `data.reporters[0].name`, `data.serviceTime`. Implemented as `_kbs_extract`.
  Video-only items have empty `originNewsContents` → genuinely body-less.
- **vop.co.kr**: legacy TLS — default urllib3 v2 fails the handshake. Mounted
  `_LegacyTLSAdapter` (OP_LEGACY_SERVER_CONNECT + SECLEVEL=1) + `session.verify=False`.
  Once it connects it's standard JSON-LD/meta. (verify=False also fixes bad-cert
  servers like andongmbc.co.kr.)
- **web.ubc.co.kr** (WordPress): reporter from `entry-content` byline regex (WP
  `author` is always `admin`); date from `//time[contains(@class,"entry-date")]/@datetime`.
- **baduk.hangame.com**: reporter in `//dd[@class="writer"]` → `작성자:이름`.
- Body selectors added: dnews `.view_contents`, kookje `.news_article`,
  weekly/shindonga.donga `.article_view`, nongmin `.news_txt`, ytn `#CmAdContent`,
  newstomato `.rns_text`, mk `[itemprop=articleBody]`, andongmbc `#news_doc`,
  tjb `.news-txt`.
- Reporter rules added: paxetv/kwangju/stoo/beyondpost (body byline regex),
  itooza `.bd-small.writer`, tjb `취재기자`, andongmbc/view.asiae (header byline),
  radio.ytn (og:desc `진행:`), mk/joongang (JSON-LD). Mirror-having outlets
  (yonhapnewstv, hani, mbn) now also read `span.byline_s` in `parse_naver`.
- Dates added: paxetv `(승인|입력) YYYY.MM.DD`, kwangju `.read_time`, web.ubc/tjb
  `time/@datetime`, andongmbc header date.

**Genuinely unrecoverable (verified, leave empty — do not impute):**
- **Flash bulletins** ([속보]/[1보]/공시): yna, moneys, news.mt(n) — the headline *is*
  the news; body is a CG card or a one-line photo caption. Mirror is identical.
- **Byline-less broadcast transcripts**: mbnmoney, mbn.mk — no author in meta,
  JSON-LD, `__NEXT_DATA__`, body, or mirror.
- **Dead URLs**: smarttoday migrated to Next.js `/ko-kr/articles/{id}` and old
  `idxno` 404s — the article no longer exists on the web.
- **Bot-walled**: yeongnam.com returns a 64-byte stub to non-browser clients.

## Two general bugs found during recovery (fixed)
- **`JUNK_RE` prefix over-match**: `ad` matched the *prefix* of legit wrapper
  classes (`adopseo`, `address`) and deleted whole article bodies. Fixed with a
  trailing `(?![A-Za-z])` word-boundary on the bare tokens.
- **Chrome bodies counted as success**: a ≥150-char menu/footer body passed the
  `ok` gate and blocked the mirror fallback. `extract_article` now treats a
  junk body (`_is_junk_body`, ≥3 menu tokens) as *not ok* so it falls through to
  the next candidate. When detecting footer-junk, match only the registration
  masthead (`사업자등록번호`/`고충처리인`/…), **not** `무단전재`/`재배포` — those are the
  normal copyright tail of short legit articles and over-matching deletes them.

## Finding a selector for a brand-new outlet
1. Fetch the article HTML and look for the element holding the most paragraph
   text (the readability layer usually finds it automatically).
2. If readability grabs junk (related-news lists, comments), find the tightest
   `id`/`class` wrapping just the article text and add it to `DOMAIN_BODY` as an
   XPath. Multiple selectors are allowed; the longest-matching node wins.
3. If the static HTML has no body at all, the site is JS-rendered — set the value
   to `None` and rely on the Naver mirror.
