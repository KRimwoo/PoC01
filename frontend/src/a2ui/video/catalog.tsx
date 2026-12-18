import { ReportButton } from './ReportButton'
import { SegmentPlayer } from './SegmentPlayer'
import { SelectionSchema, type VideoCatalogOptions } from './selection'
import { thumbnailUrl } from '../../api/harnessClient'
// 영상 검색 catalog (catalogs/video/v1/catalog.json 과 일치해야 한다: tests/architecture/catalogConsistency.test.ts).
import { createComponentImplementation, type ReactCatalogComponent } from '@a2ui/react'
import { Catalog, DynamicValueSchema } from '@a2ui/web_core/v1_0'
import { useRef, useState } from 'react'
import { z } from 'zod'
import { formatSeconds } from './format'

export const VIDEO_CATALOG_ID = 'https://catalogs.sentrysearchpoc.invalid/video/v1/catalog.json'

const ResultItemSchema = z.object({
  matchRef: z.string(),
  title: z.string(),
  startSec: z.number().nonnegative(),
  endSec: z.number().nonnegative(),
  score: z.number().optional(),
  evidence: z.string().optional(),
  rank: z.number().int().positive(),
  peakAltitudeM: z.number().optional(),
  deltaAltitudeM: z.number().optional(),
  rotationDps: z.number().nonnegative().optional(),
  jitterDps: z.number().nonnegative().optional(),
})
const ResultItemsSchema = z.array(ResultItemSchema.refine(item => (item.score === undefined) !== (item.evidence === undefined)))
export type VideoSelection = z.infer<typeof SelectionSchema>

export type { VideoCatalogOptions, MediaSourceList } from './selection'

export function createVideoCatalog({ loadMedia }: VideoCatalogOptions): Catalog<ReactCatalogComponent> {
  const VideoResultList = createComponentImplementation(
    { name: 'VideoResultList', schema: z.object({ items: DynamicValueSchema, selection: DynamicValueSchema }) },
    ({ props }) => {
      const items = ResultItemsSchema.safeParse(props.items)
      const selection = SelectionSchema.safeParse(props.selection)
      if (!items.success) {
        return <p role="alert">결과 목록 형식이 올바르지 않습니다.</p>
      }
      return (
        <ol className="video-result-list" aria-label="검색 결과 목록">
          {items.data.map((item) => {
            const selected = selection.success && selection.data.matchRef === item.matchRef && selection.data.startSec === item.startSec
            const scorePercent = Math.round(Math.min(Math.max(item.score ?? 0, 0), 1) * 100)
            return (
              <li key={`${item.matchRef}`}>
                <button
                  type="button"
                  className="video-result"
                  aria-pressed={selected}
                  data-testid="video-result"
                  data-rank={item.rank}
                  onClick={() => props.setSelection({ matchRef: item.matchRef, startSec: item.startSec, endSec: item.endSec })}
                >
                  <span className="match-frame">
                    <img src={thumbnailUrl(item.matchRef)} alt="검색 구간 중간 장면" loading="lazy"
                      onError={(e) => { e.currentTarget.hidden = true }} />
                    <span className="video-result__rank" data-field="rank">{item.rank}위</span>
                  </span>
                  <span className="video-result__body">
                    <span className="video-result__title">{item.title}</span>
                    <span className="video-result__range" data-field="range">
                      {formatSeconds(item.startSec)}–{formatSeconds(item.endSec)}
                    </span>
                  </span>
                  {item.score === undefined ? <span className="flight-tag">{item.evidence}</span> : <span className="video-result__score" data-field="score">
                    점수 {item.score.toFixed(2)}
                    <span className="score-bar" aria-hidden="true">
                      <span style={{ width: `${scorePercent}%` }} />
                    </span>
                  </span>}
                </button>
                <ReportButton item={item} />
              </li>
            )
          })}
        </ol>
      )
    },
  )

  const VideoPlayer = createComponentImplementation(
    { name: 'VideoPlayer', schema: z.object({ source: DynamicValueSchema }) },
    ({ props }) => <SegmentPlayer loadMedia={loadMedia} value={props.source} />,
  )

  const VideoGrid = createComponentImplementation(
    { name: 'VideoGrid', schema: z.object({ items: DynamicValueSchema, selection: DynamicValueSchema }) },
    ({ props }) => {
      const items = ResultItemsSchema.safeParse(props.items)
      const selection = SelectionSchema.safeParse(props.selection)
      const dialog = useRef<HTMLDialogElement>(null)
      const [opened, setOpened] = useState(false)
      if (!items.success) return <p role="alert">검토할 구간을 읽지 못했습니다.</p>
      const active = items.data.find(item => item.matchRef === selection.data?.matchRef)
      return (
        <>
          <ol className="scene-grid" aria-label="검색 결과 목록">
            {items.data.map(item => (
              <li key={item.matchRef}>
                <button type="button" data-testid="video-result" data-rank={item.rank}
                  aria-haspopup="dialog" aria-pressed={active === item}
                  onClick={() => {
                    props.setSelection({ matchRef: item.matchRef, startSec: item.startSec, endSec: item.endSec })
                    setOpened(true)
                    dialog.current?.showModal()
                  }}>
                  <span className="scene-frame">
                    <img src={thumbnailUrl(item.matchRef)} alt="" loading="lazy" />
                    <span data-field="rank">{item.rank}위</span><b aria-hidden="true">▶</b>
                  </span>
                  <strong>{item.title}</strong>
                  <span className="scene-meta">
                    <span data-field="range">{formatSeconds(item.startSec)}–{formatSeconds(item.endSec)}</span>
                    <span data-field="score">{item.score === undefined ? item.evidence : '점수 ' + item.score.toFixed(2)}</span>
                  </span>
                </button>
                <ReportButton item={item} />
              </li>
            ))}
          </ol>
          <dialog ref={dialog} className="scene-dialog" aria-label="구간 확대 재생"
            onClose={() => setOpened(false)} onClick={e => { if (e.target === e.currentTarget) dialog.current?.close() }}>
            <header><strong>{active?.title}</strong>
              <button type="button" className="button" onClick={() => dialog.current?.close()}>닫기</button>
            </header>
            {opened && active && <SegmentPlayer loadMedia={loadMedia} key={active.matchRef} value={active} />}
          </dialog>
        </>
      )
    },
  )

  const VideoMetrics = createComponentImplementation(
    { name: 'VideoMetrics', schema: z.object({ items: DynamicValueSchema, selection: DynamicValueSchema }) },
    ({ props }) => {
      const items = ResultItemsSchema.safeParse(props.items)
      const selected = SelectionSchema.safeParse(props.selection)
      if (!items.success) return <p role="alert">구간 기록을 읽지 못했습니다.</p>
      const fields = [
        ['peakAltitudeM', '최고 고도', 'm'],
        ['deltaAltitudeM', '고도 변화', 'm'],
        ['rotationDps', '기체 회전', '°/s'],
        ['jitterDps', '자이로 변동', '°/s RMS'],
      ] as const
      const columns = fields.filter(([key]) => items.data.filter(item => item[key] !== undefined).length >= 2)
      if (!columns.length) return null
      const missing = items.data.some(item => columns.some(([key]) => item[key] === undefined))
      return (
        <section className="segment-metrics" aria-label="구간별 기록 비교">
          <header><strong>구간별 기록 비교</strong><span>영상 제목을 누르면 해당 구간이 선택돼요</span></header>
          <div className="metrics-scroll">
            <table>
              <thead><tr>
                <th scope="col">영상</th><th scope="col">구간</th>
                {columns.map(([key, name, unit]) => <th key={key} scope="col">{name} <small>({unit})</small></th>)}
              </tr></thead>
              <tbody>{items.data.map(({ matchRef, title, rank, startSec, endSec, ...metrics }) => {
                const active = selected.data?.matchRef === matchRef
                return (
                  <tr key={matchRef} data-active={active}>
                    <th scope="row"><button type="button" aria-pressed={active}
                      onClick={() => props.setSelection({ matchRef, startSec, endSec })}>
                      <b>{rank}위</b> {title}
                    </button></th>
                    <td>{formatSeconds(startSec)} – {formatSeconds(endSec)}</td>
                    {columns.map(([key]) => {
                      const value = metrics[key]
                      return <td key={key}>{value === undefined ? '—' :
                        (key === 'deltaAltitudeM' && value > 0 ? '+' : '') + value.toFixed(2)}</td>
                    })}
                  </tr>
                )
              })}</tbody>
            </table>
          </div>
          {missing && <small>— 해당 구간에 비교할 기록이 없습니다.</small>}
          {columns.some(([key]) => key === 'jitterDps') &&
            <small>자이로 변동은 기체 센서 측정값입니다. 화면에 보이는 흔들림과 다를 수 있어요.</small>}
        </section>
      )
    },
  )

  const VideoScoreChart = createComponentImplementation(
    { name: 'VideoScoreChart', schema: z.object({ items: DynamicValueSchema, selection: DynamicValueSchema }) },
    ({ props }) => {
      const items = z.array(ResultItemSchema.extend({ score: z.number() })).safeParse(props.items)
      const selected = SelectionSchema.safeParse(props.selection)
      if (!items.success) return <p role="alert">점수 정보를 표시할 수 없습니다.</p>
      return (
        <section className="score-chart" aria-label="검색 점수 비교">
          <header><strong>검색 점수 비교</strong><span>막대를 누르면 해당 구간이 열려요</span></header>
          {items.data.map(({ matchRef, title, rank, score, startSec, endSec }) => (
            <button type="button" key={matchRef}
              aria-pressed={selected.success && selected.data.matchRef === matchRef}
              onClick={() => props.setSelection({ matchRef, startSec, endSec })}>
              <span>{rank}위</span>
              <span className="score-chart__label">{title}</span>
              <span>{formatSeconds(startSec)}</span>
              <span className="score-chart__track" aria-hidden="true">
                <span style={{ width: Math.max(0, Math.min(100, score * 100)) + '%' }} />
              </span>
              <strong>{score.toFixed(3)}</strong>
            </button>
          ))}
        </section>
      )
    },
  )

  return new Catalog<ReactCatalogComponent>(VIDEO_CATALOG_ID, '1.0', [VideoResultList, VideoPlayer, VideoScoreChart, VideoGrid, VideoMetrics])
}
