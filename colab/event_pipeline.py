# -*- coding: utf-8 -*-
"""이슈(회사)별 기사 밀어내기 분석 파이프라인 — Google Colab용.

학생 사용 흐름(스텝):
  1. collect()         네이버 일별 수집      → articles_<KW>.csv
  2. extract_bodies()  본문·메타 추출        → bodies_<KW>.jsonl
  3. classify()        gpt-4o-mini 관련/카테고리 분류 → bodies_<KW>_classified.csv
  4. load_to_db()      MySQL articlepush.articles 적재
  5. embed_to_db()     bge-m3 임베딩(미들턴 터널) → article_embeddings 적재
  6. analyze_*()       생산량·동조화·패널 단위근

비밀(키/비번)은 코드에 두지 말고 Colab Secrets/환경변수로: OPENAI_API_KEY,
DB_HOST/DB_USER/DB_PASSWORD(/DB_PORT/DB_NAME), MID_HOST/MID_USER/MID_PASSWORD.
저장은 Google Drive 폴더(작업폴더)에서 실행하면 재접속해도 이어서 됨(체크포인트).
"""
import os, sys, json, time, csv, re, threading, select, socketserver
import numpy as np, pandas as pd

REPO = os.environ.get("REPO_DIR", "news-research-skills")
MID_REMOTE = ("127.0.0.1", 11436)   # 미들턴 ollama


# ───────────────────────── 1. 수집 ─────────────────────────
def collect(keyword, start, end):
    """네이버 뉴스 일별 수집. 재실행 시 미수집일만 이어감."""
    os.environ.update(KW=keyword, SD=start, ED=end)
    sys.path.insert(0, os.path.join(REPO, "article-pipeline", "scripts"))
    import importlib, collect as _c; importlib.reload(_c)
    _c.main()
    return f"articles_{keyword}.csv"


# ──────────────────────── 2. 본문추출 ───────────────────────
def extract_bodies(keyword, workers=6):
    """korean-news-extractor 로 본문/기자/날짜 추출. 신규 URL만 이어감."""
    sys.path.insert(0, os.path.join(REPO, "korean-news-extractor", "scripts"))
    import extract
    in_csv, out = f"articles_{keyword}.csv", f"bodies_{keyword}.jsonl"
    extract.run_batch(in_csv, out, workers=workers)
    return out


# ──────────────────── 3. 분류 (gpt-4o-mini) ─────────────────
def classify(keyword, company, context, categories, batch=20, model="gpt-4o-mini",
             openai_key=None):
    """gpt-4o-mini 로 관련/무관 + 카테고리 분류. url→{related,category} 맵 체크포인트."""
    from openai import OpenAI
    client = OpenAI(api_key=openai_key or os.environ.get("OPENAI_API_KEY"))
    rel = [c for c in categories if not c.startswith("비관련")]
    nrel = [c for c in categories if c.startswith("비관련")]
    sys_p = (f"너는 한국 뉴스 분류기다. 회사 '{company}' ({context}) 관련 연구용.\n"
             "각 기사(번호·제목·본문미리보기)에 대해 다음을 정해 JSON 배열로만 출력:\n"
             '{"i":번호,"related":true/false,"category":"<라벨>"}\n'
             "related=true = 기사가 그 회사를 실질적으로 다룸. "
             "false = 스침/비교 언급, 다른 회사가 주제, 광고성.\n"
             f"related=true면 카테고리: {' / '.join(rel)}\n"
             f"related=false면: {' / '.join(nrel)}\n"
             "라벨은 위 문자열을 정확히 그대로(번호 포함). 모든 기사를 빠짐없이 분류.")

    recs = [json.loads(l) for l in open(f"bodies_{keyword}.jsonl", encoding="utf-8") if l.strip()]
    mapf = f"classmap_{keyword}.json"
    cmap = json.load(open(mapf, encoding="utf-8")) if os.path.exists(mapf) else {}
    todo = [r for r in recs if (r.get("url") or "") not in cmap]
    print(f"분류 대상 {len(todo):,} / 전체 {len(recs):,} (완료 {len(cmap):,})")
    canon = {c.split(".")[0].strip(): c for c in categories}  # 번호→정규라벨

    for s in range(0, len(todo), batch):
        chunk = todo[s:s + batch]
        lines = []
        for i, r in enumerate(chunk):
            prev = (r.get("body") or r.get("summary") or "")[:400]
            lines.append(f"[{i}] 제목: {r.get('title','')}\n본문: {prev}")
        for attempt in range(4):
            try:
                resp = client.chat.completions.create(
                    model=model, temperature=0,
                    response_format={"type": "json_object"},
                    messages=[{"role": "system", "content": sys_p},
                              {"role": "user", "content":
                               "다음 기사들을 분류해 {\"results\":[...]} 로 출력:\n\n" + "\n\n".join(lines)}])
                data = json.loads(resp.choices[0].message.content)
                arr = data.get("results", data if isinstance(data, list) else [])
                for o in arr:
                    i = int(o.get("i", -1))
                    if 0 <= i < len(chunk):
                        cat = str(o.get("category", "")).strip()
                        cat = canon.get(cat.split(".")[0].strip(), cat)
                        relb = bool(o.get("related"))
                        if cat.startswith("비관련"): relb = False
                        elif cat[:1].isdigit(): relb = True
                        cmap[chunk[i]["url"]] = {"related": relb, "category": cat}
                break
            except Exception as e:
                time.sleep(2 * (attempt + 1))
        if (s // batch) % 20 == 0:
            json.dump(cmap, open(mapf, "w", encoding="utf-8"), ensure_ascii=False)
            print(f"  {min(s+batch,len(todo)):,}/{len(todo):,} 분류...")
    json.dump(cmap, open(mapf, "w", encoding="utf-8"), ensure_ascii=False)

    # 최종 CSV
    cols = ["no", "관련여부", "category", "published_at", "press", "reporter",
            "title", "body", "chars", "url", "naver_url", "image", "summary"]
    n = 0
    with open(f"bodies_{keyword}_classified.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for o in recs:
            c = cmap.get(o.get("url") or "")
            n += 1
            w.writerow({"no": n, "관련여부": ("관련" if c and c["related"] else ("무관" if c else "")),
                        "category": c["category"] if c else "", "published_at": o.get("published_at", ""),
                        "press": o.get("press", ""), "reporter": o.get("reporter", ""), "title": o.get("title", ""),
                        "body": (o.get("body") or "").replace("\r", " ").replace("\n", " "),
                        "chars": len(o.get("body") or ""), "url": o.get("url", ""),
                        "naver_url": o.get("naver_url", ""), "image": o.get("image", ""),
                        "summary": (o.get("summary") or "").replace("\n", " ")})
    print(f"분류 완료 → bodies_{keyword}_classified.csv ({n:,}행)")
    return f"bodies_{keyword}_classified.csv"


# ───────────────────── 공통: DB / 터널 ──────────────────────
def _db(db=None):
    import pymysql
    db = db or dict(host=os.environ["DB_HOST"], port=int(os.environ.get("DB_PORT", "3306")),
                    user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
                    database=os.environ.get("DB_NAME", "articlepush"))
    return pymysql.connect(charset="utf8mb4", connect_timeout=20,
                           max_allowed_packet=128 * 1024 * 1024, **db)


def _ensure_tables(conn):
    cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS articles(
      id INT AUTO_INCREMENT PRIMARY KEY, company VARCHAR(40) NOT NULL, seq INT,
      related VARCHAR(8), category VARCHAR(48), published_at VARCHAR(20), published_dt DATETIME NULL,
      press VARCHAR(120), reporter VARCHAR(200), title VARCHAR(600), body LONGTEXT, chars INT,
      url VARCHAR(768), naver_url VARCHAR(768), image VARCHAR(1000), summary TEXT,
      KEY ic(company), KEY ir(related), KEY icat(category), KEY ip(published_dt))
      ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    cur.execute("""CREATE TABLE IF NOT EXISTS article_embeddings(
      article_id INT PRIMARY KEY, company VARCHAR(40), model VARCHAR(40), dim INT, vec BLOB,
      KEY ic(company)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    conn.commit()


def _open_tunnel(host, user, pw, port=7822):
    import paramiko
    ssh = paramiko.SSHClient(); ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(host, port=port, username=user, password=pw, timeout=30)
    tr = ssh.get_transport(); tr.set_keepalive(30)

    class H(socketserver.BaseRequestHandler):
        def handle(self):
            try: ch = tr.open_channel("direct-tcpip", MID_REMOTE, self.request.getpeername())
            except Exception: return
            try:
                while True:
                    r, _, _ = select.select([self.request, ch], [], [], 60)
                    if self.request in r:
                        d = self.request.recv(32768)
                        if not d: break
                        ch.sendall(d)
                    if ch in r:
                        d = ch.recv(32768)
                        if not d: break
                        self.request.sendall(d)
            finally:
                ch.close(); self.request.close()

    class S(socketserver.ThreadingTCPServer): daemon_threads = True; allow_reuse_address = True
    srv = S(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return ssh, srv, srv.server_address[1]


# ──────────────────────── 4. DB 적재 ────────────────────────
def load_to_db(keyword, company, db=None):
    from datetime import datetime
    def pdt(s):
        s = (s or "").strip()
        for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try: return datetime.strptime(s, f)
            except ValueError: pass
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
        return datetime(int(m[1]), int(m[2]), int(m[3])) if m else None
    conn = _db(db); _ensure_tables(conn); cur = conn.cursor()
    cur.execute("DELETE FROM articles WHERE company=%s", (company,)); conn.commit()
    SQL = ("INSERT INTO articles(company,seq,related,category,published_at,published_dt,press,"
           "reporter,title,body,chars,url,naver_url,image,summary) VALUES " + "(" + ",".join(["%s"] * 15) + ")")
    csv.field_size_limit(10**8); rows = []; tot = 0
    for r in csv.DictReader(open(f"bodies_{keyword}_classified.csv", encoding="utf-8-sig")):
        pa = (r.get("published_at") or "").strip()
        rows.append((company, int(r.get("no") or 0), (r.get("관련여부") or "")[:8], (r.get("category") or "")[:48],
                     pa[:20], pdt(pa), (r.get("press") or "")[:120], (r.get("reporter") or "")[:200],
                     (r.get("title") or "")[:600], r.get("body") or "", int(r.get("chars") or 0),
                     (r.get("url") or "")[:768], (r.get("naver_url") or "")[:768],
                     (r.get("image") or "")[:1000], r.get("summary") or ""))
        if len(rows) >= 1000:
            cur.executemany(SQL, rows); conn.commit(); tot += len(rows); rows = []
    if rows: cur.executemany(SQL, rows); conn.commit(); tot += len(rows)
    print(f"[{company}] articles 적재 {tot:,}행"); conn.close()


# ─────────────────────── 5. 임베딩 ──────────────────────────
def embed_to_db(company, db=None, model="bge-m3", maxchars=3500, batch=48):
    import requests
    conn = _db(db); _ensure_tables(conn); cur = conn.cursor()
    cur.execute("SELECT id,title,body,summary FROM articles WHERE company=%s AND related='관련' "
                "AND published_dt IS NOT NULL", (company,))
    rows = cur.fetchall()
    ids, texts = [], []
    for aid, title, body, summ in rows:
        body = (body or "").strip()
        t = (title or "").strip()
        text = (t + "\n" + (body if len(body) >= 60 else (summ or ""))).strip()[:maxchars]
        if text: ids.append(aid); texts.append(text)
    print(f"[{company}] 임베딩 대상 {len(ids):,}건")
    ssh, srv, lp = _open_tunnel(os.environ["MID_HOST"], os.environ["MID_USER"], os.environ["MID_PASSWORD"])
    URL = f"http://127.0.0.1:{lp}/api/embed"
    cur.execute("DELETE FROM article_embeddings WHERE company=%s", (company,)); conn.commit()
    SQL = "INSERT INTO article_embeddings(article_id,company,model,dim,vec) VALUES(%s,%s,%s,%s,%s)"
    done = 0
    for s in range(0, len(ids), batch):
        bt = texts[s:s + batch]
        for attempt in range(4):
            try:
                e = requests.post(URL, json={"model": model, "input": bt}, timeout=180).json()["embeddings"]
                break
            except Exception:
                time.sleep(2 * (attempt + 1))
        V = np.array(e, dtype=np.float16)
        cur.executemany(SQL, [(int(ids[s + k]), company, model, V.shape[1], V[k].tobytes())
                              for k in range(len(bt))]); conn.commit()
        done += len(bt)
        if (s // batch) % 20 == 0: print(f"  {done:,}/{len(ids):,} 임베딩...")
    srv.shutdown(); ssh.close()
    print(f"[{company}] article_embeddings {done:,}행"); conn.close()


# ─────────────────────── 6. 분석 ────────────────────────────
def load_corpus(company, db=None):
    """관련 기사 + 임베딩 로드 → (df, V정규화)."""
    conn = _db(db)
    df = pd.read_sql(f"SELECT a.id,a.published_dt,a.press,a.reporter,a.title,e.vec "
                     f"FROM articles a JOIN article_embeddings e ON a.id=e.article_id "
                     f"WHERE a.company='{company}' AND a.related='관련' AND a.published_dt IS NOT NULL", conn)
    conn.close()
    df["date"] = pd.to_datetime(df["published_dt"]).dt.normalize()
    V = np.stack([np.frombuffer(b, np.float16).astype(np.float32) for b in df["vec"]])
    V /= (np.linalg.norm(V, axis=1, keepdims=True) + 1e-9)
    return df.drop(columns=["vec"]).reset_index(drop=True), V


def _names(s):
    return [re.sub(r"\s*(기자|특파원|연구원|논설위원|편집위원|전문위원|에디터|칼럼니스트)\s*$", "", x).strip()
            for x in str(s or "").split(",") if x.strip()]


def production_volume(df, t0):
    """언론사별 / 언론-기자별 생산량(이슈 후)."""
    t0 = pd.Timestamp(t0); post = df[df.date >= t0].copy()
    days = max((df.date.max() - t0).days + 1, 1)
    rows = []
    for p, g in post.groupby("press"):
        reps = set()
        for r in g.reporter: reps.update(_names(r))
        reps.discard("")
        d = g.groupby("date").size()
        rows.append(dict(언론사=p, 기사수=len(g), 기자수=len(reps),
                         기자당기사수=round(len(g) / len(reps), 1) if reps else None,
                         일평균=round(len(g) / days, 2), 하루최대=int(d.max())))
    press = pd.DataFrame(rows).sort_values("기사수", ascending=False).reset_index(drop=True)
    ex = post.assign(name=post.reporter.map(_names)).explode("name")
    ex = ex[ex.name.astype(bool)]
    rk = [dict(언론사=p, 기자=nm, 기사수=len(g), 하루최대=int(g.groupby("date").size().max()))
          for (p, nm), g in ex.groupby(["press", "name"])]
    rep = pd.DataFrame(rk).sort_values("기사수", ascending=False).reset_index(drop=True)
    return press, rep


def daily_sync(df, V, t0):
    """일별 평균 코사인유사도 + 사건 전/후 검정."""
    from scipy import stats
    t0 = pd.Timestamp(t0); gi = {d: g.values for d, g in df.groupby("date").groups.items()}
    rows = []
    for d in sorted(gi):
        ii = np.array(gi[d]); n = len(ii)
        if n < 5: continue
        S = V[ii].sum(0); rows.append((pd.Timestamp(d), n, float((S @ S - n) / (n * (n - 1)))))
    daily = pd.DataFrame(rows, columns=["date", "n", "mean_cos"]).set_index("date").sort_index()
    pre, po = daily[daily.index < t0], daily[daily.index >= t0]
    _, p = stats.mannwhitneyu(po.mean_cos, pre.mean_cos, alternative="greater")
    wm = lambda x: float(np.average(x.mean_cos, weights=x.n))
    return daily, dict(pre=round(wm(pre), 3), post=round(wm(po), 3), p=p,
                       verdict="동조화 있다(유의)" if p < 0.05 else "동조화 없다/불명확")


def panel_unit_root(df, V, t0, topk=20):
    """언론기관별 일별 동조화 패널 → Fisher/IPS 단위근(충격 끈끈함)."""
    from scipy import stats
    from statsmodels.tsa.stattools import adfuller
    t0 = pd.Timestamp(t0); gi = {d: g.values for d, g in df.groupby("date").groups.items()}
    cent = {d: (lambda c: c / (np.linalg.norm(c) + 1e-9))(V[np.array(gi[d])].mean(0)) for d in gi}
    df = df.copy(); df["sync"] = [float(V[i] @ cent[df.date.iloc[i]]) for i in range(len(df))]
    pm = df[df.date >= t0]
    top = pm.groupby("press").date.nunique().sort_values(ascending=False).head(topk).index
    panel = pm[pm.press.isin(top)].groupby(["date", "press"]).sync.mean().unstack("press")
    panel = panel.reindex(pd.date_range(t0, panel.index.max(), freq="D")).interpolate(limit=7)
    panel = panel.dropna(axis=1, thresh=int(len(panel) * 0.6))
    ps = [max(adfuller(panel[c].dropna().values, autolag="AIC")[1], 1e-6)
          for c in panel.columns if panel[c].dropna().size >= 30]
    N = len(ps); fisher = -2 * np.sum(np.log(ps)); fp = stats.chi2.sf(fisher, 2 * N)
    nonstat = sum(p > 0.05 for p in ps)
    return dict(매체수=N, 비정상=nonstat, fisher_p=round(float(fp), 4),
                결론="비소멸(끈끈)" if (fp > 0.05 or nonstat > N / 2) else "평균회귀(소멸)"), panel
