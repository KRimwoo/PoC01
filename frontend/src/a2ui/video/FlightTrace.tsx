import { useEffect, useState, type RefObject } from 'react'
import { formatSeconds } from './format'

export type FlightPoint = { second: number; altitude: number; vehicleAvailable: boolean }

export function FlightTrace({ samples, video, seek }: {
  seek: (second: number) => void
  samples: FlightPoint[]
  video: RefObject<HTMLVideoElement | null>
}) {
  const [index, setIndex] = useState(0)
  useEffect(() => {
    const player = video.current
    if (!player) return
    const update = () => {
      const next = samples.findIndex(p => p.second > player.currentTime)
      setIndex(next < 0 ? samples.length - 1 : Math.max(0, next - 1))
    }
    update()
    player.addEventListener('timeupdate', update)
    return () => player.removeEventListener('timeupdate', update)
  }, [video, samples])
  const current = samples[index] ?? samples[0]!
  const first = samples[0]!.second
  const span = samples.at(-1)!.second - first
  const values = samples.map(p => p.altitude)
  const low = Math.min(...values)
  const high = Math.max(...values)
  const x = (p: FlightPoint) => 600 * (p.second - first) / span
  const y = (p: FlightPoint) => 84 - 76 * (p.altitude - low) / Math.max(high - low, 1)
  return (
    <section className="flight-trace" aria-label="비행 기록">
      <header><strong>고도 {current.altitude.toFixed(1)} m</strong><span>{formatSeconds(current.second)}</span></header>
      {!current.vehicleAvailable && <p>이 시점에는 차량 기록이 없어요. 드론 고도는 기록돼 있어요.</p>}
      {span > 0 && high - low >= 1 && <>
        <div className="trace-plot">
          <svg viewBox="0 0 600 92" preserveAspectRatio="none" aria-hidden="true">
            <polyline points={samples.map(p => x(p) + ',' + y(p)).join(' ')} fill="none" stroke="currentColor" strokeWidth="2" />
            <line x1={x(current)} x2={x(current)} y1="0" y2="92" stroke="white" strokeWidth="2" />
          </svg>
          <input type="range" aria-label="고도 그래프에서 영상 위치 이동" min={first} max={first + span}
            value={current.second} step="any" aria-valuetext={formatSeconds(current.second)}
            onChange={event => seek(event.currentTarget.valueAsNumber)} />
        </div>
        <div>최저 {low.toFixed(1)} m · 최고 {high.toFixed(1)} m · 그래프를 눌러 이동</div>
      </>}
    </section>
  )
}
