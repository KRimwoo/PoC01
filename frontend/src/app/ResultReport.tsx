import { useEffect, useState, useMemo } from 'react'
import { z } from 'zod'
import { getMediaSources, thumbnailUrl, type MediaSources } from '../api/harnessClient'
import { SegmentPlayer } from '../a2ui/video/SegmentPlayer'
import { formatSeconds } from '../a2ui/video/format'
import type { StepOutputs } from './useSearchSession'

const row = z.object({
  matchRef: z.string(), title: z.string(), rank: z.number(), startSec: z.number(), endSec: z.number(),
  score: z.number().optional(), evidence: z.string().optional(),
  peakAltitudeM: z.number().optional(), deltaAltitudeM: z.number().optional(),
  rotationDps: z.number().optional(), jitterDps: z.number().optional(),
})
const result = z.object({ results: z.array(row).min(1), videoCount: z.number(), model: z.string() })
type Row = z.infer<typeof row>
type Frame = NonNullable<MediaSources['visualEvidence']>
type Recordings = Record<string, Frame | null | 'error'>

function revealPlayer(node: HTMLDivElement | null) {
  node?.scrollIntoView?.({ block: 'nearest' })
}

function range(item: Row) {
  return formatSeconds(item.startSec) + '–' + formatSeconds(item.endSec)
}

function basis(item: Row, frame: Recordings[string] | undefined) {
  return [
    item.evidence ?? (item.score !== undefined ? '검색 유사도 ' + item.score.toFixed(3) : ''),
    item.peakAltitudeM !== undefined && '최고 고도 ' + item.peakAltitudeM + ' m',
    item.deltaAltitudeM !== undefined && '고도 변화 ' + item.deltaAltitudeM + ' m',
    item.rotationDps !== undefined && '기체 회전 ' + item.rotationDps + '°/s',
    item.jitterDps !== undefined && '자이로 변동 ' + item.jitterDps + '°/s RMS',
    frame === 'error' ? '비교 자료 조회 실패' : frame && (frame.cells.length
      ? frame.referenceTitle + ' 대비 최대 차이 ' + (frame.peakFrame / frame.fps).toFixed(2) + '초 · 격자 ' + (frame.cells.length * 100 / 1520).toFixed(1) + '%'
      : '밝기 차이 기준을 넘은 격자 없음'),
  ].filter(Boolean).join(' · ')
}

function createMediaLoader() {
    const media = new Map<string, Promise<MediaSources>>()
    return (ref: string) => {
      const request = media.get(ref) ?? getMediaSources(ref)
      media.set(ref, request)
      return request
    }
}

export function ResultReport({ outputs, matchRef }: { outputs: StepOutputs; matchRef?: string }) {
  const data = result.safeParse(outputs.searching)
  const plan = z.object({ query: z.string(), selectedVideoCount: z.number().nullish() }).safeParse(outputs.planning)
  const loadMedia = useMemo(() => createMediaLoader(), [])
  const [frames, setFrames] = useState<Recordings>({})
  const [selected, select] = useState<Row>()
  useEffect(() => {
    const parsed = result.safeParse(outputs.searching)
    if (!parsed.success) return
    let active = true
    const queue = parsed.data.results.filter(r => !matchRef || r.matchRef === matchRef)
    async function load() {
      while (active && queue.length) {
        const next = queue.shift()
        if (!next) return
        const info = await loadMedia(next.matchRef).then(m => m.visualEvidence ?? null, () => 'error' as const)
        if (active) setFrames(prev => ({ ...prev, [next.matchRef]: info }))
      }
    }
    void load()
    void load()
    return () => { active = false }
  }, [outputs.searching, matchRef, loadMedia])
  if (!data.success || !plan.success) return <p role="alert">보고서에 필요한 검색 기록이 없습니다.</p>
  const { videoCount, model } = data.data
  const results = data.data.results.filter(r => !matchRef || r.matchRef === matchRef)
  if (!results.length) return <p role="alert">해당 구간을 찾지 못했습니다.</p>
  const { query, selectedVideoCount } = plan.data
  const pending = results.some(r => !(r.matchRef in frames))
  const paired = results.flatMap(item => {
    const frame = frames[item.matchRef]
    return frame && frame !== 'error' ? [{ item, frame }] : []
  })
  const peak = paired.sort((a,b) => b.frame.cells.length - a.frame.cells.length)[0]
  const highest = results.filter(r => r.peakAltitudeM !== undefined).sort((a,b) => Number(b.peakAltitudeM) - Number(a.peakAltitudeM))[0]
  const top = results[0]!
  const heading = matchRef ? '구간 검토 보고서' : '영상 검색 검토 보고서'
  const notes = matchRef ? basis(top, frames[top.matchRef]) : [
    '첫 번째 후보는 ' + top.title + '의 ' + range(top) + ' 구간입니다.',
    highest && '고도 기록이 있는 후보 중 최고 고도는 ' + highest.rank + '위 구간의 ' + highest.peakAltitudeM + ' m입니다.',
    !pending && peak && peak.frame.cells.length > 0 &&
      '기준 영상과 대조한 ' + paired.length + '개 구간 중 밝기 차이가 기준을 넘은 격자가 가장 많은 시점은 ' +
      peak.item.rank + '위 구간의 ' + (peak.frame.peakFrame / peak.frame.fps).toFixed(2) + '초입니다. 전체 격자의 ' +
      (peak.frame.cells.length * 100 / 1520).toFixed(1) + '%가 기준을 넘었습니다.',
    !pending && Object.values(frames).includes('error') && '일부 구간의 비교 자료를 불러오지 못했습니다.',
  ].filter(Boolean).join(' ')
  const caution = paired.length
    ? '동일 시각의 기준 영상과 비교한 밝기 차이입니다. 통신 손실률이나 고장 확률이 아닙니다. 전후 장면과 같은 시각의 전송·디코더 기록을 확인하세요.'
    : results.some(r => r.jitterDps !== undefined)
      ? '기체 센서의 변동과 실제 화면 흔들림은 다를 수 있습니다. 전후 영상과 짐벌 기록을 함께 확인하세요.'
      : '표시된 후보에 한정한 요약입니다. 사건 수나 전체 영상의 발생 빈도를 뜻하지 않습니다.'
  const scope = matchRef ? top.rank + '위 · ' + range(top) + ' · 검색어 ‘' + query + '’' : (selectedVideoCount ? '선택 영상 ' + selectedVideoCount + '편' : '전체 영상 대상') +
    ' · 결과 영상 ' + videoCount + '편 · 후보 ' + results.length + '구간'
  function download() {
    const lines = [heading, matchRef ? top.title : query, scope, model, '', matchRef ? '' : notes, '',
      ...results.map(r => r.rank + '위  ' + r.title + '  ' + range(r) + '\n' + basis(r, frames[r.matchRef]) + '\n'), caution]
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob(['\uFEFF', lines.join('\n')], { type: 'text/plain;charset=utf-8' }))
    link.download = matchRef ? top.title + '-' + top.startSec + '초-보고서.txt' : '영상-검색-검토-보고서.txt'
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 1000)
  }
  return <article className="result-report" aria-label={heading}>
    <header><strong>{heading}</strong><button className="button" type="button" disabled={pending} onClick={download}>텍스트 저장</button></header>
    <h2>{matchRef ? top.title : query}</h2><small>{scope} · {model}</small>
    <p>{notes}</p>
    {pending && <small role="status">구간별 비교 자료 확인 중…</small>}
    {matchRef ? <SegmentPlayer value={top} loadMedia={loadMedia} /> : <>
    {selected && <div className="report-player" key={selected.matchRef} ref={revealPlayer}>
      <header><strong>{selected.title} · {range(selected)}</strong><button className="button" type="button" onClick={() => select(undefined)}>재생 닫기</button></header>
      <SegmentPlayer key={selected.matchRef} value={selected} loadMedia={loadMedia} />
    </div>}
    <h3>구간별 근거</h3>
    {results.map(item => <button key={item.matchRef} className="report-row" type="button"
      aria-pressed={selected?.matchRef === item.matchRef} onClick={() => select(item)}>
      <img src={thumbnailUrl(item.matchRef)} alt="" loading="lazy" />
      <span><strong>{item.rank}위 · {item.title}</strong><small>{basis(item, frames[item.matchRef])}</small></span>
      <b>▶ {range(item)}</b>
    </button>)}
    </>}
    <h3>검토 시 유의사항</h3><p>{caution}</p>
  </article>
}
