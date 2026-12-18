import { useEffect, useRef, useState } from 'react'
import { DifferenceMask, ReviewGuide } from './ReviewGuide'
import { FlightTrace } from './FlightTrace'
import { formatSeconds } from './format'
import { SelectionSchema } from './selection'
import type { VideoCatalogOptions, MediaSourceList } from './selection'

type MediaState = { matchRef: string } & ({ status: 'ready'; media: MediaSourceList } | { status: 'error' })

function playFrom(video: HTMLVideoElement, startSec: number) {
  video.currentTime = startSec
  video.play().catch(() => undefined)
}

export function SegmentPlayer({ value, loadMedia }: { value: unknown } & VideoCatalogOptions) {
  const ref = useRef<HTMLVideoElement>(null)
  const stop = useRef<number | null>(null)
  const parsed = SelectionSchema.safeParse(value)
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
    loadMedia(matchRef).then(
      (loaded) => active && setMedia({ matchRef, status: 'ready', media: loaded }),
      () => active && setMedia({ matchRef, status: 'error' }),
    )
    return () => {
      active = false
    }
  }, [matchRef, loadMedia])

  // UC01-R3: 선택한 구간의 시작 시각부터 재생한다. 같은 영상의 다른 구간이면 위치만 옮긴다.
  useEffect(() => {
    const video = ref.current
    if (!video || !ready || startSec === undefined) {
      return
    }
    stop.current = null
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
    if (!video || !ready || startSec === undefined || endSec === undefined) {
      return
    }
    // timeupdate alone can arrive after the next short segment has begun.
    let frame = 0
    const stopAtEnd = () => {
      const limit = stop.current ?? endSec
      if (video.currentTime >= limit && !video.seeking && !video.paused) {
        video.pause()
        video.currentTime = Math.max(startSec, limit - 0.04)
      }
    }
    const checkPlayback = () => {
      stopAtEnd()
      if (!video.paused) frame = requestAnimationFrame(checkPlayback)
    }
    const startChecking = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(checkPlayback)
    }
    video.addEventListener('playing', startChecking)
    video.addEventListener('timeupdate', stopAtEnd)
    if (!video.paused) startChecking()
    return () => {
      cancelAnimationFrame(frame)
      video.removeEventListener('playing', startChecking)
      video.removeEventListener('timeupdate', stopAtEnd)
    }
  }, [ready, startSec, endSec])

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
  function play(from: number, until: number, rate: number) {
    if (!ref.current) return
    stop.current = until
    ref.current.playbackRate = rate
    playFrom(ref.current, from)
  }
  return (
    <figure className="video-player">
      <div className="review-frame">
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
      {ready.visualEvidence && <DifferenceMask key={source.matchRef} video={ref} data={ready.visualEvidence} />}
      </div>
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
        <button type="button" className="video-player__replay" onClick={() => play(source.startSec, source.endSec, 1)}>
          구간 다시 재생
        </button>
      </figcaption>
      <ReviewGuide inspect={second => {
        if (!ref.current) return
        ref.current.pause()
        ref.current.currentTime = second
      }} data={ready.visualEvidence} start={source.startSec} end={source.endSec}
        duration={ready.durationSec} play={play} />
      {ready.gyro && <p className="flight-tag">기체 회전 {ready.gyro.rotation}°/s · 자이로 변동 {ready.gyro.jitter}°/s RMS (센서 기록)</p>}
      {ready.flight && <FlightTrace key={source.matchRef} samples={ready.flight} video={ref} seek={second => { if (ref.current) ref.current.currentTime = second }} />}
    </figure>
  )
}

