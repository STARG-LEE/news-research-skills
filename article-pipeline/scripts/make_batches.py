# -*- coding: utf-8 -*-
"""본문 jsonl → 분류용 배치 jsonl(150건/배치, 필드 url·press·title·prev=본문400자).
사용: python make_batches.py <bodies.jsonl> <out_dir> [batch_size]
출력 후 배치 파일 경로 목록(JSON)을 찍어줌 → 그대로 Workflow args 로 사용."""
import json, sys, os, glob

BODIES = sys.argv[1]
OUTDIR = sys.argv[2]
SIZE   = int(sys.argv[3]) if len(sys.argv) > 3 else 150

os.makedirs(OUTDIR, exist_ok=True)
recs = []
for line in open(BODIES, encoding="utf-8"):
    try: o = json.loads(line)
    except: continue
    recs.append({"url": o.get("url"), "press": o.get("press"),
                 "title": o.get("title", ""),
                 "prev": (o.get("body") or o.get("summary") or "")[:400]})

n = 0
for i in range(0, len(recs), SIZE):
    with open(os.path.join(OUTDIR, f"c_{i//SIZE:04d}.jsonl"), "w", encoding="utf-8") as f:
        for o in recs[i:i+SIZE]:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    n += 1
files = sorted(glob.glob(os.path.join(OUTDIR, "*.jsonl")))
print(f"{len(recs):,}건 → {n}개 배치 ({OUTDIR})", file=sys.stderr)
print(json.dumps([f.replace("\\", "/") for f in files], ensure_ascii=False))
