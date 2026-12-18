import { z } from 'zod'

const motionEvidence = z.object({
  motion: z.object({
    videos: z.number(), analyzed: z.number(), unknown: z.number(), windowSec: z.number(),
    usedTelemetry: z.literal(false),
  }),
  resultCount: z.number(),
  results: z.array(z.object({
    matchRef: z.string().regex(/^mr_[0-9a-f]{32}$/), title: z.string(), startSec: z.number(), endSec: z.number(),
  })).optional(),
})

const evidence = z.object({
  combined: z.object({
    scene: z.string(), condition: z.string(), scanned: z.number(), candidates: z.number(),
    detail: z.object({ scanned: z.number(), cutoff: z.number(), retained: z.number() }).nullish(),
    linked: z.number(), cutoff: z.number(), explanation: z.string(),
  }),
})

export function CombinedEvidence({ output }: { output: unknown }) {
  if (z.object({ highlights: z.literal(true) }).safeParse(output).success) {
    return (
      <section className="combined-evidence" aria-label="드문 장면 검색 근거">
        <strong>SentrySearch Highlights · 전체 영상에서 드문 장면</strong>
        <p>비슷한 구간 최대 10개와 비교해 차이가 큰 순서예요. 촬영 장소나 자막 때문에 선택될 수도 있어요. 사고나 영상 오류가 확인된 것은 아니에요.</p>
      </section>
    )
  }
  const estimate = motionEvidence.safeParse(output)
  if (estimate.success) {
    const first = estimate.data.results?.[0]
    const { videos, analyzed, unknown, windowSec } = estimate.data.motion
    return (
      <section className="combined-evidence" aria-label="영상 추정 근거">
        <strong>영상 움직임으로 추정 · 비행 기록 미사용</strong>
        <p>영상 {videos}편 · {windowSec}초 구간 {analyzed}개 중 판단 보류 {unknown}개 · 표시 {estimate.data.resultCount}개</p>
        <p>지상이 작아지면 상승, 커지면 하강 후보로 봅니다. 줌이나 카메라 각도 변화도 비슷하게 보일 수 있어요.</p>
        <small>화면 축척 변화가 큰 순서입니다. 특히 화면 확대는 실제로 하강하지 않아도 자주 나타납니다.</small>
        {first && <div className="motion-strip">
          <b>첫 번째 후보 · {first.title} · {first.startSec}~{first.endSec}초</b>
          {(['start', 'middle', 'end'] as const).map((frame, i) => {
            const caption = ['시작', '중간', '종료 직전'][i]
            return <figure key={frame}>
              <img alt={first.title + ' ' + caption} src={'/api/media/' + first.matchRef + '/thumbnail?frame=' + frame} />
              <figcaption>{caption}</figcaption>
            </figure>
          })}
        </div>}
      </section>
    )
  }
  const parsed = evidence.safeParse(output)
  if (!parsed.success) return null
  const { scene, condition, scanned, candidates, linked, cutoff, detail, explanation } = parsed.data.combined
  return (
    <section className="combined-evidence" aria-label="복합 검색 근거">
      <strong>영상 + 비행 기록　{scene} · {condition}</strong>
      <p>전체 {scanned}구간 → 장면 후보 {candidates}개 → 비행 기록 연결 {linked}개
        {detail && <> → 세부 검색 통과 {detail.retained}개</>}
      </p>
      <p>{explanation}</p>
      {detail && detail.retained > 0 && (
        <p>표시 순위는 두 검색에서 모두 선택된 시간대 기준입니다. 실제 장면도 선별 과정에서 빠질 수 있습니다.</p>
      )}
      <small>1차 유사도 {cutoff.toFixed(4)} 이상
        {detail && <> · 세부 유사도 {detail.cutoff.toFixed(4)} 이상 (최대 12초씩 {detail.scanned}구간)</>}
        {' · 각 인덱스의 평균 + 표준편차 기준'}</small>
    </section>
  )
}
