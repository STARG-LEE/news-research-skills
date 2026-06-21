# -*- coding: utf-8 -*-
"""
네이버 뉴스 '일별 수집기'  (1단계: 헤드라인+URL 목록 / 본문은 2단계 별도)
─────────────────────────────────────────────────────────────
하루씩 검색 → 그 날 기사들의 (제목·매체·원문URL·네이버URL)을 모아 저장.
개수는 그 목록의 부산물로 자동 집계됨.

· 정렬은 sort=1(최신순) 필수 — 관련도순은 유사기사를 묶어 빼서 과소집계.
· URL 중복 제거(같은 기사가 페이지마다 겹쳐 나옴).
· 페이지네이션은 순차(referer 체인)로만 동작 → 절대 병렬 금지.
· 체크포인트 2개:
    daily_counts_<KW>.csv  (date,count)             ← 재개 기준 + 진행률
    articles_<KW>.csv      (date,press,title,url,naver_url) ← 본문수집용 인벤토리
  중간에 끊겨도 다시 실행하면 이미 끝난 날은 건너뛰고 이어서 셈.

실행:  python naver_daily_count.py
다음:  python fetch_bodies.py   (2단계, 위 articles CSV를 읽어 본문 수집)
"""
import os, re, csv, time, random, requests
from datetime import datetime, timedelta
from lxml import html as LH

# ═══════════════ 설정 (환경변수로 override 가능) ═══════════════
import os as _os
SEARCH_KEYWORD = _os.environ.get("KW", "고려아연")
START_DATE     = _os.environ.get("SD", "2023-01-01")
END_DATE       = _os.environ.get("ED", "2025-12-31")
PHOTO_TYPE     = 0
COUNT_CSV      = f"daily_counts_{SEARCH_KEYWORD}.csv"
ART_CSV        = f"articles_{SEARCH_KEYWORD}.csv"
# ════════════════════════════════════

UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36 Edg/121.0.0.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101 Firefox/124.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_3) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
]
BLOCK_PATTERNS = ["비정상적인 접근", "잠시 후 다시", "캡차", "captcha", "unusual traffic", "are you a robot"]
TIT_XPATH   = '//a[@nocr="1" and @data-heatmap-target=".tit"]'
NAV_XPATH   = '//a[@data-heatmap-target=".nav"]'
PRESS_XPATH = '//*[contains(@class,"sds-comps-profile-info-title-text")]'


def safe_csv_write(path, row, mode="a", retries=15):
    """OneDrive/백신이 파일을 잠깐 잠가도 죽지 않게 재시도하며 한 줄 기록."""
    for i in range(retries):
        try:
            with open(path, mode, newline="", encoding="utf-8-sig") as f:
                csv.writer(f).writerow(row)
            return
        except PermissionError:
            time.sleep(min(0.5 + i * 0.7, 8))
    with open(path, mode, newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerow(row)


def make_session():
    s = requests.Session()
    s.headers.update({
        "User-Agent": random.choice(UA_POOL),
        "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Sec-Ch-Ua": '"Chromium";v="122", "Google Chrome";v="122", "Not(A:Brand";v="24"',
        "Sec-Ch-Ua-Mobile": "?0", "Sec-Ch-Ua-Platform": '"Windows"',
        "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "same-origin",
        "Upgrade-Insecure-Requests": "1", "Connection": "keep-alive",
    })
    return s


def warmup(s):
    try:
        s.get("https://www.naver.com/", timeout=10); time.sleep(random.uniform(1.5, 3))
        s.get("https://search.naver.com/", timeout=10, headers={"Referer": "https://www.naver.com/"})
        time.sleep(random.uniform(1.5, 3))
    except Exception as e:
        print("  [warmup 실패]", e)


def build_url(day, start):
    q   = requests.utils.quote(SEARCH_KEYWORD)
    nso = requests.utils.quote(f"so:r,p:from{day}to{day}")
    dot = f"{day[:4]}.{day[4:6]}.{day[6:]}"
    # sort=1(최신순) 필수 (관련도순은 과소집계: 9/13 353 vs 410)
    return ("https://search.naver.com/search.naver?where=news"
            f"&query={q}&sm=tab_opt&sort=1&photo={PHOTO_TYPE}&field=0&pd=3"
            f"&ds={dot}&de={dot}&start={start}"
            f"&mynews=0&office_type=0&office_section_code=0&office_category=0"
            f"&service_area=0&nso={nso}")


def fetch(session, url, referer, max_retries=5):
    for attempt in range(max_retries):
        try:
            r = session.get(url, headers={"Referer": referer}, timeout=30)
            if r.status_code in (429, 403, 503, 502):
                wait = min(60 * (2 ** attempt) + random.uniform(0, 30), 600)
                print(f"      [차단 HTTP {r.status_code}] {round(wait)}s"); time.sleep(wait); continue
            if any(p in r.text[:8000] for p in BLOCK_PATTERNS) or \
               any(p in r.text[:8000].lower() for p in BLOCK_PATTERNS):
                wait = min(60 * (2 ** attempt) + random.uniform(0, 30), 600)
                print(f"      [차단 안내문] {round(wait)}s"); time.sleep(wait); continue
            doc = LH.fromstring(r.content)
            if not doc.xpath('//*[@id="main_pack"]') and not doc.xpath('//*[contains(@class,"api_subject_bx")]'):
                wait = 30 + random.uniform(0, 15)
                print(f"      [컨테이너 없음] {round(wait)}s"); time.sleep(wait); continue
            return doc, "ok"
        except requests.exceptions.RequestException as e:
            wait = 10 + random.uniform(0, 10)
            print(f"      [네트워크 {e}] {round(wait)}s"); time.sleep(wait)
    return None, "blocked"


def collect_one_day(session, day, prev_url):
    """하루치 기사 목록 수집. 반환: (rows, blocked, prev_url, session).
    rows = [{date,url,naver,press,title}, ...] (URL 중복 제거됨)."""
    seen = set(); rows = []; start = 1; empty = 0; stuck = 0; blocked_pages = 0
    while True:
        url = build_url(day, start)
        doc, status = fetch(session, url, prev_url)
        if status == "blocked":
            blocked_pages += 1
            if blocked_pages >= 2:
                print("      [차단확정] 5분 휴식 + 새 세션")
                time.sleep(300); session = make_session(); warmup(session)
                return rows, True, prev_url, session
            time.sleep(120 + random.uniform(0, 60)); continue
        prev_url = url
        tit = doc.xpath(TIT_XPATH)
        new = 0
        for t in tit:
            h = t.get("href")
            if not h or h in seen:
                continue
            seen.add(h); new += 1
            # 카드 단위 정렬: 제목링크에서 위로 올라가 '제목이 정확히 1개'인
            # 카드 컨테이너를 찾고, 그 안에서 언론사·네이버링크를 함께 뽑는다.
            # (평행 리스트 인덱싱은 요소 개수가 달라 라벨이 밀리는 버그가 있었음)
            press, nav = "", ""
            card = t
            for _ in range(6):
                card = card.getparent()
                if card is None:
                    break
                if len(card.xpath('.//a[@data-heatmap-target=".tit"]')) == 1:
                    prn = card.xpath('.//*[contains(@class,"sds-comps-profile-info-title-text")]')
                    nvn = card.xpath('.//a[@data-heatmap-target=".nav"]/@href')
                    if prn or nvn:
                        press = prn[0].text_content().strip() if prn else ""
                        nav = nvn[0] if nvn else ""
                        break
            rows.append({"date": day, "url": h, "naver": nav, "press": press,
                         "title": t.text_content().strip()})
        if len(tit) == 0:                       # 진짜 빈 페이지 2연속 → 종료
            empty += 1
            if empty >= 2:
                break
        else:
            empty = 0
            stuck = stuck + 1 if new == 0 else 0   # 겹침만 5연속이면 안전 종료
            if stuck >= 5:
                break
        start += 10
        if start > 2000:
            print("      [페이지 상한 도달]")
            break
        time.sleep(random.uniform(1.5, 3.0))
    return rows, False, prev_url, session


def main():
    d0 = datetime.strptime(START_DATE, "%Y-%m-%d")
    d1 = datetime.strptime(END_DATE, "%Y-%m-%d")
    all_days, d = [], d0
    while d <= d1:
        all_days.append(d.strftime("%Y%m%d")); d += timedelta(days=1)

    done = {}
    if os.path.exists(COUNT_CSV):
        with open(COUNT_CSV, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                done[row["date"]] = int(row["count"])
    else:
        safe_csv_write(COUNT_CSV, ["date", "count"], mode="w")
    if not os.path.exists(ART_CSV):
        safe_csv_write(ART_CSV, ["date", "press", "title", "url", "naver_url"], mode="w")

    todo = [x for x in all_days if x not in done]
    print(f"검색어 {SEARCH_KEYWORD} | {START_DATE}~{END_DATE} | sort=최신순")
    print(f"전체 {len(all_days)}일 / 완료 {len(done)}일 / 남은 {len(todo)}일\n")

    session = make_session(); warmup(session)
    prev = "https://search.naver.com/"
    for i, day in enumerate(todo, 1):
        rows, blocked, prev, session = collect_one_day(session, day, prev)
        for r in rows:
            safe_csv_write(ART_CSV, [r["date"], r["press"], r["title"], r["url"], r["naver"]])
        done[day] = len(rows)
        safe_csv_write(COUNT_CSV, [day, len(rows)])
        run = sum(done.values())
        print(f"[{i}/{len(todo)}] {day}: {len(rows):>4}건   누적 {run:,}" + ("  ⚠차단" if blocked else ""))
        time.sleep(random.uniform(2, 4))

    total = sum(done.values())
    print("\n" + "=" * 50)
    print(f"  총 {total:,}건  ({len(done)}일)")
    monthly = {}
    for dt, n in done.items():
        monthly[dt[:6]] = monthly.get(dt[:6], 0) + n
    print("  월별:")
    for ym in sorted(monthly):
        print(f"    {ym}: {monthly[ym]:,}")
    print("=" * 50)
    print(f"  목록 저장: {ART_CSV}  →  다음: python fetch_bodies.py")


if __name__ == "__main__":
    main()
