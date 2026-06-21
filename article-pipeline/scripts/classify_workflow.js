// 분류 워크플로우 템플릿 — 이벤트(회사)별로 COMPANY/CONTEXT/CATS 만 바꿔서 사용.
// Workflow 툴에 args=[배치파일경로...], script=이 파일 내용(또는 scriptPath) 으로 호출.
// ⚠️ 동시성 폭주 시 "Server temporarily limiting requests" rate-limit 발생 →
//    CHUNK 6 으로 순차 웨이브 처리(피크 동시성 6)로 회피. 47배치 ≈ 17분.
export const meta = {
  name: 'classify-article-push',
  description: 'Classify a company news corpus (related? + category) with enforced labels, throttled',
  phases: [{ title: 'Classify', detail: 'one agent per ~150-article batch, waves of 6' }],
}

// ── 이벤트별 설정 (여기만 수정) ───────────────────────────────
const COMPANY = '홈플러스'
const CONTEXT = 'the 홈플러스 사태 (MBK-owned, entered 기업회생절차/court receivership in March 2025)'
const CATS = [
  '1. 회생/매각', '2. 점포/영업', '3. 실적/경영', '4. 노동/고용',
  '5. 금융/신용', '6. 소비자/상품', '7. 논란/리스크', '8. ESG/사회공헌',
  '비관련-1. 동종업계 타사', '비관련-2. 단순 비교/스침', '비관련-3. 광고성 홍보',
]
// 배치 파일 경로 접두. args 에 절대경로를 넘기면 '' 로 두면 됨;
// 작업폴더 기준 상대경로를 쓰려면 그 작업폴더 절대경로로 설정.
const BASE = ''
// ──────────────────────────────────────────────────────────

const batches = typeof args === 'string' ? JSON.parse(args) : args
const SCHEMA = {
  type: 'object', required: ['results'],
  properties: { results: { type: 'array', items: {
    type: 'object', required: ['url', 'related', 'category'],
    properties: { url: { type: 'string' }, related: { type: 'boolean' },
      category: { type: 'string', enum: CATS } },
  } } },
}
const RELATED = CATS.filter(c => !c.startsWith('비관련')).map(c => `"${c}"`).join(', ')
const NOTREL  = CATS.filter(c => c.startsWith('비관련')).map(c => `"${c}"`).join(', ')

function classify(rel) {
  return agent(
`You classify Korean news articles by whether they are substantively about ${COMPANY} — for research on ${CONTEXT} and the company.

Read this JSONL file with the Read tool: ${BASE + rel}
Each line = one article: url, press, title, prev (~400-char body preview).

For EACH article decide:
1. related (boolean): true if substantively ABOUT ${COMPANY}. false if ${COMPANY} is only a passing mention/comparison, the article is mainly about a DIFFERENT company, or it is advertorial.
2. category — EXACTLY ONE canonical label:
   RELATED: ${RELATED}
   NOT RELATED: ${NOTREL}

related=true ⇒ a numbered category; related=false ⇒ a 비관련-* category. Classify EVERY article (do not skip/truncate). Preserve each url EXACTLY. Return the "results" array.`,
    { label: `cls:${rel.split('/').pop()}`, phase: 'Classify', schema: SCHEMA }
  ).then(r => ({ batch: rel, results: (r && r.results) || [] }))
   .catch(() => ({ batch: rel, results: [], failed: true }))
}

phase('Classify')
const CHUNK = 6
const all = []
for (let i = 0; i < batches.length; i += CHUNK) {
  const r = await parallel(batches.slice(i, i + CHUNK).map(rel => () => classify(rel)))
  all.push(...r.filter(Boolean))
  log(`${all.length}/${batches.length} 배치 (${all.reduce((s,b)=>s+b.results.length,0)}건, 실패 ${all.filter(b=>!b.results.length).length})`)
}
return { batches: all, totalClassified: all.reduce((s,b)=>s+b.results.length,0),
         failed: all.filter(b=>!b.results.length).map(b=>b.batch) }
