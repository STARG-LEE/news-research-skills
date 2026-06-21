# -*- coding: utf-8 -*-
"""분류 CSV → MySQL articlepush.articles 적재 (회사별).
사용: DB_HOST=... DB_USER=... DB_PASS=... python db_load.py <csv_path> <company>
  예: python db_load.py bodies_고려아연_classified.csv 고려아연
DB 접속은 환경변수로(코드에 비밀 하드코딩 X): DB_HOST/DB_PORT/DB_USER/DB_PASS/DB_NAME."""
import csv, sys, re, os
from datetime import datetime
import pymysql

CSV_IN  = sys.argv[1] if len(sys.argv) > 1 else "articles_classified.csv"
COMPANY = sys.argv[2] if len(sys.argv) > 2 else "고려아연"
HOST = os.environ.get("DB_HOST", "localhost")
PORT = int(os.environ.get("DB_PORT", "3306"))
USER = os.environ.get("DB_USER", "root")
PW   = os.environ.get("DB_PASS", "")
DB   = os.environ.get("DB_NAME", "articlepush")

def parse_dt(s):
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try: return datetime.strptime(s, fmt)
        except ValueError: continue
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try: return datetime(int(m[1]), int(m[2]), int(m[3]))
        except ValueError: return None
    return None

def cut(v, n): return (v or "")[:n]

csv.field_size_limit(10**8)
conn = pymysql.connect(host=HOST, port=PORT, user=USER, password=PW,
                       database=DB, charset="utf8mb4",
                       connect_timeout=20, max_allowed_packet=128*1024*1024)
cur = conn.cursor()
# 멱등성: 같은 회사 기존 행 삭제 후 재적재
cur.execute("DELETE FROM articles WHERE company=%s", (COMPANY,)); conn.commit()
print(f"[{COMPANY}] 기존 행 삭제, 적재 시작: {CSV_IN}")

SQL = ("INSERT INTO articles "
       "(company,seq,related,category,published_at,published_dt,press,reporter,title,body,chars,url,naver_url,image,summary) "
       "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)")

rows = []; total = 0
with open(CSV_IN, encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        pa = (r.get("published_at") or "").strip()
        rows.append((
            COMPANY, int(r.get("no") or 0),
            cut(r.get("관련여부"), 8), cut(r.get("category"), 48),
            cut(pa, 20), parse_dt(pa),
            cut(r.get("press"), 120), cut(r.get("reporter"), 200),
            cut(r.get("title"), 600), r.get("body") or "",
            int(r.get("chars") or 0), cut(r.get("url"), 768),
            cut(r.get("naver_url"), 768), cut(r.get("image"), 1000),
            r.get("summary") or "",
        ))
        if len(rows) >= 1000:
            cur.executemany(SQL, rows); conn.commit(); total += len(rows); rows = []
            print(f"  적재 {total:,}건...")
if rows:
    cur.executemany(SQL, rows); conn.commit(); total += len(rows)

cur.execute("SELECT COUNT(*), SUM(related='관련'), SUM(related='무관') FROM articles WHERE company=%s", (COMPANY,))
c = cur.fetchone()
print(f"\n[{COMPANY}] 적재 완료: {total:,}행 (DB확인 {c[0]:,} / 관련 {c[1]} / 무관 {c[2]})")
cur.execute("SELECT MIN(published_dt), MAX(published_dt) FROM articles WHERE company=%s AND published_dt IS NOT NULL", (COMPANY,))
print("  기간:", cur.fetchone())
cur.execute("SELECT COUNT(*) FROM articles"); print("  전체 테이블 행수:", cur.fetchone()[0])
conn.close()
