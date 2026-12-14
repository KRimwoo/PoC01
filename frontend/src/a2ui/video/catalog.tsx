// 영상 검색 catalog (catalogs/video/v1/catalog.json 과 일치해야 한다: tests/architecture/catalogConsistency.test.ts).
import { createComponentImplementation, type ReactCatalogComponent } from '@a2ui/react'
import { Catalog, DynamicValueSchema } from '@a2ui/web_core/v1_0'
import { useEffect, useRef, useState } from 'react'
import { z } from 'zod'
import { formatSeconds } from './format'

export const VIDEO_CATALOG_ID = 'https://catalogs.sentrysearchpoc.invalid/video/v1/catalog.json'

const ResultItemSchema = z.object({
  matchRef: z.string(),
  title: z.string(),
  startSec: z.number().nonnegative(),
  endSec: z.number().nonnegative(),
  score: z.number(),
  rank: z.number().int().positive(),
})
const ResultItemsSchema = z.array(ResultItemSchema)
const SelectionSchema = z.object({ matchRef: z.string(), startSec: z.number().nonnegative(), endSec: z.number().nonnegative() })

export type VideoSelection = z.infer<typeof SelectionSchema>

/** 재생 후보 (Harness GET /api/media/{matchRef}/sources). */
export type MediaSourceList = { durationSec: number; sources: { url: string; type: string }[] }

export type VideoCatalogOptions = {
  /** matchRef → 재생 후보. 네트워크 계층(src/api)이 주입하고 응답 검증도 그쪽에서 한다. */
  loadMedia: (matchRef: string) => Promise<MediaSourceList>
}

type MediaState = { matchRef: string } & ({ status: 'loading' } | { status: 'ready'; media: MediaSourceList } | { status: 'error' })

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
            const scorePercent = Math.round(Math.min(Math.max(item.score, 0), 1) * 100)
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
                  <span className="video-result__rank" data-field="rank">
                    {item.rank}위
                  </span>
                  <span className="video-result__body">
                    <span className="video-result__title">{item.title}</span>
                    <span className="video-result__range" data-field="range">
                      {formatSeconds(item.startSec)}–{formatSeconds(item.endSec)}
                    </span>
                  </span>
                  <span className="video-result__score" data-field="score">
                    점수 {item.score.toFixed(2)}
                    <span className="score-bar" aria-hidden="true">
                      <span style={{ width: `${scorePercent}%` }} />
                    </span>
                  </span>
                </button>
              </li>
            )
          })}
        </ol>
      )
    },
  )

  const VideoPlayer = createComponentImplementation(
    { name: 'VideoPlayer', schema: z.object({ source: DynamicValueSchema }) },
    ({ props }) => {
      const ref = useRef<HTMLVideoElement>(null)
      const parsed = SelectionSchema.safeParse(props.source)
      const source = parsed.success ? parsed.data : null
      const matchRef = source?.matchRef
      const startSec = source?.startSec
      const endSec = source?.endSec
      const [media, setMedia] = useState<MediaState | null>(null)
      const [unplayable, setUnplayable] = useState<string | null>(null)
      const ready = media?.status === 'ready' && media.matchRef === matchRef ? media.media : null

      useEffect(() => {
        if (matchRef === undefined) {
          return
        }
        let active = true
        setMedia({ matchRef, status: 'loading' })
        loadMedia(matchRef).then(
          (loaded) => active && setMedia({ matchRef, status: 'ready', media: loaded }),
          () => active && setMedia({ matchRef, status: 'error' }),
        )
        return () => {
          active = false
        }
      }, [matchRef])

      // UC01-R3: 선택한 구간의 시작 시각부터 재생한다. 같은 영상의 다른 구간이면 위치만 옮긴다.
      useEffect(() => {
        const video = ref.current
        if (!video || !ready || startSec === undefined) {
          return
        }
        const seek = () => playFrom(video, startSec)
        if (video.readyState >= HTMLMediaElement.HAVE_METADATA) {
          seek()
          return
        }
        video.addEventListener('loadedmetadata', seek, { once: true })
        return () => video.removeEventListener('loadedmetadata', seek)
      }, [ready, startSec])

      useEffect(() => {
        const video = ref.current
        if (!video || !ready || endSec === undefined) {
          return
        }
        const stopAtEnd = () => {
          if (video.currentTime >= endSec) {
            video.pause()
          }
        }
        video.addEventListener('timeupdate', stopAtEnd)
        return () => video.removeEventListener('timeupdate', stopAtEnd)
      }, [ready, endSec])

      if (!source) {
        return <p role="status">재생할 구간을 선택하세요.</p>
      }
      if (media?.matchRef === source.matchRef && media.status === 'error') {
        return (
          <p role="alert" className="video-player__error">
            영상을 불러오지 못했습니다.
          </p>
        )
      }
      if (!ready) {
        return (
          <p role="status" className="video-player__loading">
            영상을 준비하고 있습니다.
          </p>
        )
      }
      const segmentLeft = (source.startSec / ready.durationSec) * 100
      const segmentWidth = (Math.max(source.endSec - source.startSec, 0) / ready.durationSec) * 100
      const lastSource = ready.sources.length - 1
      return (
        <figure className="video-player">
          <video
            key={source.matchRef}
            ref={ref}
            data-testid="video-player"
            data-match-ref={source.matchRef}
            data-start-sec={source.startSec}
            controls
            muted
            playsInline
            preload="metadata"
          >
            {ready.sources.map((s, i) => (
              <source
                key={s.url}
                src={s.url}
                type={s.type}
                // 모든 후보가 실패하면 마지막 <source>에서 error가 난다 (HTML media resource selection).
                onError={i === lastSource ? () => setUnplayable(source.matchRef) : undefined}
              />
            ))}
          </video>
          {unplayable === source.matchRef && (
            <p role="alert" className="video-player__error">
              이 브라우저가 재생할 수 있는 형식이 없습니다.
            </p>
          )}
          <div className="segment-track" aria-hidden="true">
            <span style={{ left: `${segmentLeft}%`, width: `${Math.max(segmentWidth, 0.5)}%` }} />
          </div>
          <figcaption>
            <span>
              {formatSeconds(source.startSec)}–{formatSeconds(source.endSec)} 구간 · 전체 {formatSeconds(ready.durationSec)}
            </span>
            <button type="button" className="video-player__replay" onClick={() => ref.current && playFrom(ref.current, source.startSec)}>
              구간 다시 재생
            </button>
          </figcaption>
        </figure>
      )
    },
  )

  return new Catalog<ReactCatalogComponent>(VIDEO_CATALOG_ID, '1.0', [VideoResultList, VideoPlayer])
}

function playFrom(video: HTMLVideoElement, startSec: number) {
  video.currentTime = startSec
  video.play().catch(() => undefined)
}
