# -*- coding: utf-8 -*-
"""분류 워크플로우 결과 → classified_map_<KW>.json + 최종 CSV(본문 jsonl 기반) 생성.

사용:
  KW=홈플러스 python aggregate.py <result1.json> [result2.json ...]
환경변수:
  KW     회사/키워드 (기본 고려아연)
  BODIES 본문 jsonl 경로 (기본 bodies_<KW>.jsonl)

분류는 Workflow 의 enum 스키마로 이미 정규 라벨이라 별도 정규화 불필요(HTML 엔티티만 해제).
워크플로우 출력 JSON 은 {"result":{"batches":[{batch,results:[{url,related,category}]}]}} 또는
부분저장본 {"batches":[...]} 형태 둘 다 허용.
"""
import json, sys, csv, collections, html, os

KW     = os.environ.get("KW", "고려아연")
BODIES = os.environ.get("BODIES", f"bodies_{KW}.jsonl")
MAP    = f"classified_map_{KW}.json"
CSV_OUT = f"bodies_{KW}_classified.csv"

def clean(s):
    return html.unescape((s or "").strip())

# 1) 기존 맵 로드(있으면 누적)
cm = {}
if os.path.exists(MAP):
    cm = json.load(open(MAP, encoding="utf-8"))

# 2) 신규 결과 병합
added = 0
for wf in sys.argv[1:]:
    data = json.load(open(wf, encoding="utf-8"))
    res = data.get("result", data)
    for b in res.get("batches", []):
        for r in b.get("results", []):
            u = r.get("url")
            if not u:
                continue
            cat = clean(r.get("category"))
            rel = bool(r.get("related"))
            if cat.startswith("비관련"): rel = False
            elif cat[:1].isdigit():       rel = True
            cm[u] = {"related": rel, "category": cat}
            added += 1

json.dump(cm, open(MAP, "w", encoding="utf-8"), ensure_ascii=False)
relc = collections.Counter(v["related"] for v in cm.values())
catc = collections.Counter(v["category"] for v in cm.values())
print(f"[{KW}] classified_map: {len(cm):,}건 (신규 {added:,}) | 관련 {relc.get(True,0):,} / 무관 {relc.get(False,0):,}")
for c, n in catc.most_common():
    print(f"    {c}: {n:,}")

# 3) 최종 CSV (본문 + 분류)
cols = ["no","관련여부","category","published_at","press","reporter","title","body","chars","url","naver_url","image","summary"]
n = miss = 0
with open(CSV_OUT, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
    for line in open(BODIES, encoding="utf-8"):
        try: o = json.loads(line)
        except: continue
        c = cm.get(o.get("url") or "")
        if not c: miss += 1
        n += 1
        w.writerow({
            "no": n,
            "관련여부": ("관련" if c and c["related"] else ("무관" if c else "")),
            "category": c["category"] if c else "",
            "published_at": o.get("published_at",""), "press": o.get("press",""),
            "reporter": o.get("reporter",""), "title": o.get("title",""),
            "body": (o.get("body") or "").replace("\r"," ").replace("\n"," "),
            "chars": len(o.get("body") or ""), "url": o.get("url",""),
            "naver_url": o.get("naver_url",""), "image": o.get("image",""),
            "summary": (o.get("summary") or "").replace("\n"," "),
        })
print(f"\n{CSV_OUT}: {n:,}행 (미분류 {miss:,})")
