# -*- coding: utf-8 -*-
"""학생용 Colab 노트북 생성: 이슈분석_학생용.ipynb"""
import nbformat as nbf
nb = nbf.v4.new_notebook(); cells = []
md = lambda s: cells.append(nbf.v4.new_markdown_cell(s))
co = lambda s: cells.append(nbf.v4.new_code_cell(s))

md("""# 이슈 기사 밀어내기 분석 (학생용 · Google Colab)

PE/비PE 부정이슈 한 건을 **수집 → 본문추출 → 분류(gpt-4o-mini) → DB적재 → 임베딩 → 분석**까지 스텝별로 실행.
Claude Code 없이 Colab에서 함수 호출만 하면 됩니다.

### 먼저 할 일 — Colab Secrets(🔑, 왼쪽 열쇠 아이콘)에 등록 + *노트북 액세스* ON
| 키 | 설명 |
|---|---|
| `OPENAI_API_KEY` | 분류용 (platform.openai.com 에서 발급) |
| `DB_HOST` `DB_USER` `DB_PASSWORD` | 학교서버 MySQL (교수님께 받기) |
| `MID_HOST` `MID_USER` `MID_PASSWORD` | 미들턴(임베딩 서버) SSH (교수님께 받기) |

> 위에서부터 차례로 실행. 수집·추출은 오래 걸리니 **구글 드라이브에 저장**해 재접속 시 이어서 합니다.""")

co("""#@title 1) 설치 + 라이브러리 + 한글폰트 + 코드 받기
!git clone -q https://github.com/STARG-LEE/news-research-skills 2>/dev/null || (cd news-research-skills && git pull -q)
!pip -q install requests lxml pymysql paramiko openai statsmodels scipy
!apt-get -qq -y install fonts-nanum > /dev/null 2>&1
import matplotlib, matplotlib.pyplot as plt, matplotlib.font_manager as fm
fm.fontManager.addfont('/usr/share/fonts/truetype/nanum/NanumGothic.ttf')
plt.rcParams['font.family']='NanumGothic'; plt.rcParams['axes.unicode_minus']=False
import sys, os
sys.path.insert(0, 'news-research-skills/colab')
import event_pipeline as ep
import pandas as pd, numpy as np
# Colab Secrets -> 환경변수
try:
    from google.colab import userdata
    for k in ['OPENAI_API_KEY','DB_HOST','DB_USER','DB_PASSWORD','DB_PORT','DB_NAME','MID_HOST','MID_USER','MID_PASSWORD']:
        try:
            v=userdata.get(k)
            if v: os.environ[k]=v
        except Exception: pass
except Exception: pass
print('준비 완료')""")

co("""#@title 2) 구글 드라이브에 작업폴더 (수집물 영구저장 · 재접속 시 이어하기)
from google.colab import drive
drive.mount('/content/drive')
WORK='/content/drive/MyDrive/issue_analysis'
os.makedirs(WORK, exist_ok=True); os.chdir(WORK)
print('작업폴더:', os.getcwd())""")

md("""## Step 0 — 내 이슈 설정
아래 `EVENTS` 에서 **본인 이슈의 KEY**를 `PICK` 에 넣고, **기간(SD~ED)·사건시점(T0)** 을 교수님 안내에 맞게 수정하세요.
(카테고리는 사건 맥락에 맞게 미리 채워 뒀습니다. 비관련 3종은 공통.)""")

co('''#@title 3) 이슈 설정 (PICK 와 날짜만 수정)
NREL = ["비관련-1. 동종업계 타사", "비관련-2. 단순 비교/스침", "비관련-3. 광고성 홍보"]
EVENTS = {
 "오스템임플란트": dict(keyword="오스템임플란트", company="오스템임플란트",
   context="횡령 사건·MBK 공개매수·상장폐지", sd="2022-01-01", ed="2024-12-31", t0="2022-01-03",
   cats=["1. 횡령/사고","2. 공개매수/상폐","3. 실적/경영","4. 제품/임플란트","5. 해외사업","6. 주가/투자","7. 연구개발","8. 논란/리스크"]),
 "락앤락": dict(keyword="락앤락", company="락앤락",
   context="어피너티(PE) 매각·공개매수·상장폐지", sd="2023-01-01", ed="2025-06-30", t0="2023-12-01",
   cats=["1. 매각/지분","2. 실적/경영","3. 제품/브랜드","4. 공개매수/상폐","5. 해외사업","6. 주가/투자","7. ESG/사회공헌","8. 논란/리스크"]),
 "남양유업": dict(keyword="남양유업", company="남양유업",
   context="한앤코(PE) 경영권 인수·소송", sd="2021-01-01", ed="2024-12-31", t0="2021-05-27",
   cats=["1. 경영권/소송","2. 실적/경영","3. 제품/브랜드","4. 오너리스크","5. 대리점/갑질","6. 주가/투자","7. ESG/사회공헌","8. 논란/리스크"]),
 "티몬위메프": dict(keyword="티몬", company="티몬위메프",
   context="큐텐 자회사 정산지연 사태(비PE)", sd="2024-03-01", ed="2026-06-20", t0="2024-07-22",
   cats=["1. 정산/미정산","2. 회생/파산","3. 피해/소비자","4. 수사/재판","5. 매각/인수","6. 모회사(큐텐)","7. 고용/셀러","8. 논란/리스크"]),
 "해피머니": dict(keyword="해피머니", company="해피머니",
   context="상품권 환불대란(비PE)", sd="2024-03-01", ed="2026-06-20", t0="2024-07-23",
   cats=["1. 환불/피해","2. 수사/재판","3. 발행사/재무","4. 제휴/가맹","5. 소비자","6. 대책/제도","7. 유사사례","8. 논란/리스크"]),
 "머지포인트": dict(keyword="머지포인트", company="머지포인트",
   context="포인트 환불중단 사태(비PE)", sd="2021-01-01", ed="2023-12-31", t0="2021-08-11",
   cats=["1. 환불/피해","2. 수사/재판","3. 발행사/재무","4. 제휴/가맹","5. 소비자","6. 대책/제도","7. 유사사례","8. 논란/리스크"]),
}
PICK = "오스템임플란트"   #@param  ← 본인 이슈로 변경

E = EVENTS[PICK]
KW, COMPANY, CONTEXT, T0 = E["keyword"], E["company"], E["context"], E["t0"]
SD, ED = E["sd"], E["ed"]          # ← 필요하면 기간 수정
CATEGORIES = E["cats"] + NREL
print(f"이슈: {COMPANY} | 검색어 {KW} | {SD}~{ED} | t0={T0}")
print("카테고리:", CATEGORIES)''')

md("## Step 1 — 수집 (네이버 일별, 재실행 시 이어서)")
co("""ep.collect(KW, SD, ED)""")

md("## Step 2 — 본문·메타 추출 (신규만 이어서)")
co("""ep.extract_bodies(KW, workers=6)""")

md("## Step 3 — 분류 (gpt-4o-mini · 관련/무관 + 카테고리)")
co("""ep.classify(KW, COMPANY, CONTEXT, CATEGORIES)   # OPENAI_API_KEY 필요""")

md("## Step 4 — 학교서버 DB 적재 (articlepush.articles)")
co("""ep.load_to_db(KW, COMPANY)""")

md("## Step 5 — 임베딩 (bge-m3, 미들턴 서버) → DB")
co("""ep.embed_to_db(COMPANY)   # MID_HOST/MID_USER/MID_PASSWORD 필요""")

md("## Step 6 — 분석: ① 생산량(찍어내기)")
co("""df, V = ep.load_corpus(COMPANY)
press, rep = ep.production_volume(df, T0)
print('언론사 top10'); display(press.head(10))
print('개인 찍어내기 top10'); display(rep.head(10))
fig,(a1,a2)=plt.subplots(1,2,figsize=(13,5))
hi=press[press.기사수>=20].sort_values('기자당기사수',ascending=False).head(12)[::-1]
a1.barh(hi.언론사,hi.기자당기사수,color='#D85A30'); a1.set_title('기자당 기사수')
tr=rep.head(12)[::-1]; a2.barh([f'{r}·{p[:6]}' for p,r in zip(tr.언론사,tr.기자)],tr.기사수,color='#185FA5')
a2.set_title('개인 총 기사수'); plt.tight_layout(); plt.show()""")

md("## Step 6 — 분석: ② 동조화(코사인) + 사건 전/후")
co("""daily, res = ep.daily_sync(df, V, T0)
print(f"사건 전 {res['pre']} / 후 {res['post']} / Mann-Whitney p={res['p']:.2e}  ->  {res['verdict']}")
fig,ax=plt.subplots(figsize=(13,3.5)); ax.plot(daily.index,daily.mean_cos,lw=.6,color='#185FA5')
ax.axvline(pd.Timestamp(T0),color='#D81E26',ls='--'); ax.set_title('일별 평균 코사인유사도 (▲ t0)'); ax.set_ylim(0.4,1.0); plt.show()""")

md("## Step 6 — 분석: ③ 패널 단위근 (충격 끈끈함)")
co("""ur, panel = ep.panel_unit_root(df, V, T0)
print('패널 단위근:', ur)
print('=> 동조화 충격', ur['결론'], '| Fisher p=', ur['fisher_p'], '(p>0.05=비소멸=끈끈)')""")

md("""## 결과 해석 가이드
- **생산량**: 소수 기자가 하루 몇 건씩 쏟아내면 찍어내기. 기자당 기사수·하루최대를 보라.
- **동조화**: 사건 후 평균 코사인이 유의하게 오르면 동조화(복제)↑. 안 오르면 *밀어내기는 동조화가 아니라 물량*.
- **패널 단위근**: `비소멸(끈끈)`이면 충격이 안 풀림(ρ≈1) = 밀어내기 지지. `평균회귀`면 소멸.

> 참고(고려아연 사례): 동조화는 약했고(평균회귀), 진짜 밀어내기는 **물량**이었다. 본인 이슈와 비교해 보라.""")

nb["cells"] = cells
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3"}
nbf.write(nb, "이슈분석_학생용.ipynb")
print("생성:", "이슈분석_학생용.ipynb", f"({len(cells)} cells)")
