// 영상 검색 catalog (catalogs/video/v1/catalog.json 과 일치해야 한다: tests/architecture/catalogConsistency.test.ts).
import { createComponentImplementation, type ReactCatalogComponent } from '@a2ui/react'
import { Catalog, DynamicValueSchema } from '@a2ui/web_core/v1_0'
import { useEffect, useRef } from 'react'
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

export type VideoCatalogOptions = {
  /** matchRef → 재생 URL. 네트워크 계층(src/api)이 주입한다. */
  mediaUrl: (matchRef: string) => string | null
}

export function createVideoCatalog({ mediaUrl }: VideoCatalogOptions): Catalog<ReactCatalogComponent> {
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
            return (
              <li key={`${item.matchRef}`}>
                <button
                  type="button"
                  aria-pressed={selected}
                  data-testid="video-result"
                  data-rank={item.rank}
                  onClick={() => props.setSelection({ matchRef: item.matchRef, startSec: item.startSec, endSec: item.endSec })}
                >
                  <span data-field="rank">{item.rank}위</span>
                  <span data-field="range">
                    {formatSeconds(item.startSec)}–{formatSeconds(item.endSec)}
                  </span>
                  <span data-field="score">점수 {item.score.toFixed(2)}</span>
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
      const url = source ? mediaUrl(source.matchRef) : null
      const startSec = source?.startSec
      const endSec = source?.endSec

      // UC01-R3: 선택한 구간의 시작 시각부터 재생한다. 같은 영상의 다른 구간이면 위치만 옮긴다.
      useEffect(() => {
        const video = ref.current
        if (!video || startSec === undefined) {
          return
        }
        const seek = () => {
          video.currentTime = startSec
          video.play().catch(() => undefined)
        }
        if (video.readyState >= HTMLMediaElement.HAVE_METADATA) {
          seek()
          return
        }
        video.addEventListener('loadedmetadata', seek, { once: true })
        return () => video.removeEventListener('loadedmetadata', seek)
      }, [url, startSec])

      useEffect(() => {
        const video = ref.current
        if (!video || endSec === undefined) {
          return
        }
        const stopAtEnd = () => {
          if (video.currentTime >= endSec) {
            video.pause()
          }
        }
        video.addEventListener('timeupdate', stopAtEnd)
        return () => video.removeEventListener('timeupdate', stopAtEnd)
      }, [url, endSec])

      if (!source || !url) {
        return <p role="status">재생할 구간을 선택하세요.</p>
      }
      return (
        <figure className="video-player">
          <video
            ref={ref}
            data-testid="video-player"
            data-start-sec={source.startSec}
            src={url}
            controls
            muted
            playsInline
            preload="metadata"
          />
          <figcaption>
            {formatSeconds(source.startSec)}–{formatSeconds(source.endSec)} 구간
          </figcaption>
        </figure>
      )
    },
  )

  return new Catalog<ReactCatalogComponent>(VIDEO_CATALOG_ID, '1.0', [VideoResultList, VideoPlayer])
}
