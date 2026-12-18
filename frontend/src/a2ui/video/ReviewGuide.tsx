import { useEffect, useState, type RefObject } from 'react'
import type { MediaSources } from '../../api/harnessClient'

type Difference = NonNullable<MediaSources['visualEvidence']>
type Player = RefObject<HTMLVideoElement | null>

export function DifferenceMask({ data, video }: { data: Difference; video: Player }) {
  const [visible, setVisible] = useState(false)
  useEffect(() => {
    const el = video.current
    if (!el) return
    const update = () => setVisible(el.paused && !el.seeking &&
      Math.floor(el.currentTime * data.fps) === data.peakFrame)
    const events = ['pause', 'play', 'seeking', 'seeked', 'timeupdate']
    events.forEach(name => el.addEventListener(name, update))
    return () => events.forEach(name => el.removeEventListener(name, update))
  }, [video, data])
  if (!visible || !data.cells.length) return null
  return (
    <svg className="difference-mask" viewBox={'0 0 ' + data.width + ' ' + data.height}
      aria-label="기준 영상과 밝기 차이가 큰 영역" role="img">
      <g transform={'scale(' + data.width / 40 + ' ' + data.height / 38 + ')'}>
        {data.cells.map(cell => <rect key={cell} x={cell % 40} y={Math.floor(cell / 40)}
          width="1" height="1" fill="#ffb422" fillOpacity=".34" stroke="#ffcf61" strokeWidth=".045" />)}
      </g>
    </svg>
  )
}

export function ReviewGuide({ inspect, data, start, end, duration, play }: {
  inspect: (second: number) => void; data: MediaSources['visualEvidence']; start: number; end: number; duration: number
  play: (from: number, until: number, rate: number) => void
}) {
  const before = Math.max(0, start - 3)
  const after = Math.min(duration, end + 3)
  const peak = data && data.cells.length > 0 ? data.peakFrame / data.fps : null
  return (
    <section className="review-guide" aria-label="구간 검토 가이드">
      <div className="review-controls">
        <strong>구간 검토</strong>
        <button type="button" onClick={() => play(before, after, 1)}>전후 3초 포함</button>
        <button type="button" onClick={() => play(start, end, 0.5)}>구간 0.5배속</button>
        {data && peak !== null && <button type="button" className="peak-action" onClick={() => {
          inspect((data.peakFrame + 0.5) / data.fps)
        }}>차이 영역 보기 · {peak.toFixed(2)}초</button>}
      </div>
      {data && <div className="difference-info">
        <strong>기준 영상과 프레임 비교</strong> · {data.referenceTitle}
        {peak === null ? <p>이 구간에는 밝기 차이가 기준을 넘은 영역이 없어요.</p> : <>
          <svg viewBox={'0 0 ' + data.counts.length + ' 100'} preserveAspectRatio="none" role="img"
            aria-label="시각별로 밝기 차이가 큰 격자 수">
            {data.counts.map((n, i) => {
              const height = n / data.cells.length * 96
              return <rect key={i} x={i} y={100 - height} width=".92" height={height}
                fill={data.firstFrame + i === data.peakFrame ? '#ffc151' : '#69baf9'} />
            })}
          </svg>
          <div className="difference-times"><span>{start.toFixed(2)}초</span>
            <b>최대 차이 {peak.toFixed(2)}초 · 격자 {(data.cells.length / 15.2).toFixed(1)}%</b>
            <span>{end.toFixed(2)}초</span></div>
          <p>‘차이 영역 보기’를 누르면 해당 프레임에 주황색으로 표시돼요. 재생하면 표시가 사라져요.</p>
        </>}
        <details><summary>판단 근거와 확인할 기록</summary>
          <p>동일한 장면의 두 영상을 같은 시각에 40 × 38칸으로 나눠 비교했어요. 픽셀 밝기 차이의 절댓값을 칸마다 평균 내서 255 중 20을 넘는 칸을 표시했어요. 그래프는 구간 내 최댓값을 기준으로 그렸어요.</p>
          <p>이 값은 영상 간 차이입니다. 검색 유사도나 통신 손실률이 아닙니다. 원인을 좁히려면 같은 시각의 송신 원본, 수신 기록과 디코더 오류를 대조하세요.</p>
        </details>
      </div>}
    </section>
  )
}
