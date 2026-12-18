import { useEffect, useRef, useState } from 'react'
import { getLibrary } from '../api/harnessClient'

export function VideoLibrary({ idle, chunks, onFlightData, onMotionData, selected, onSelect, locked }: { selected: string[] | undefined; onSelect: (ids: string[] | undefined) => void; locked: boolean; onMotionData?: (value: boolean) => void; onFlightData: (value: boolean) => void; idle: boolean; chunks?: Record<string, number> | undefined }) {
  const scope = useRef<HTMLDialogElement>(null)
  const modal = useRef<HTMLDialogElement>(null)
  const [previewVideo, setPreviewVideo] = useState<{ id: string; title: string; preview: string } | null>(null)
  const [playError, setPlayError] = useState(false)
  const [failed, setFailed] = useState(false)
  const [videos, setVideos] = useState<Awaited<ReturnType<typeof getLibrary>> | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    getLibrary(controller.signal).then(items => {
      if (controller.signal.aborted) return
      setVideos(items)
      onFlightData(items.some(item => item.hasFlightData))
      onMotionData?.(items.some(item => item.hasMotionData))
    }, () => {
      if (!controller.signal.aborted) setFailed(true)
    })
    return () => controller.abort()
  }, [onFlightData, onMotionData])
  if (failed) return <p className="view-note">영상 목록을 불러오지 못했습니다.</p>
  if (!videos) return <p className="view-note">영상 목록을 불러오는 중이에요.</p>
  if (!videos.length) return <p className="view-note">표시할 영상 목록이 없습니다.</p>

  const included = new Set(selected ?? videos.map(v => v.id))
  function choose(ids: string[]) {
    const active = videos?.filter(v => ids.includes(v.id)) ?? []
    onSelect(active.length === videos?.length ? undefined : ids)
    onFlightData(active.some(v => v.hasFlightData))
    onMotionData?.(active.some(v => v.hasMotionData))
  }

  const content = (
    <>
      <div className="library-tools">
        <span>썸네일을 누르면 영상이 재생됩니다.</span>
        <button type="button" className="button" disabled={locked || included.size === videos.length}
          onClick={() => choose(videos.map(v => v.id))}>전체 선택</button>
        <button type="button" className="button" disabled={locked || !included.size}
          onClick={() => choose([])}>전체 해제</button>
      </div>
      <ul>
        {videos.map(({ id, preview, durationSec, title, hasFlightData, flightSourceFormat, hasMotionData, hasGyroData }) => {
          const seconds = Math.round(durationSec)
          return (
            <li key={id} data-selected={included.has(id)}>
              <button type="button" className="library-frame" aria-label={title + ' 재생'} onClick={() => {
                setPlayError(false)
                setPreviewVideo({ id, title, preview })
                modal.current?.showModal()
              }}>
                <img src={preview} loading="lazy" alt="" onError={(e) => { e.currentTarget.hidden = true }} />
                <span>{Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}</span>
              </button>
              <label className="library-choice">
                <input type="checkbox" checked={included.has(id)} disabled={locked} aria-label={title + ' 검색에 포함'}
                  onChange={e => choose(e.target.checked ? [...included, id] : [...included].filter(key => key !== id))} />
              </label>
              <strong>{title}</strong>
              {hasFlightData && <small className="flight-tag">비행 기록 연결됨 ({flightSourceFormat ? flightSourceFormat + ' → JSON' : 'JSON'})</small>}
              {hasMotionData && <small>영상 움직임 분석됨</small>}
              {hasGyroData && <small className="flight-tag">자이로 기록 (TXT → JSON)</small>}
              {chunks && <small>{chunks[id] == null ? '인덱스 정보 없음' : chunks[id] === 0 ? '검색 구간 없음' : '인덱싱 완료 · ' + chunks[id] + '개 구간'}</small>}
            </li>
          )
        })}
      </ul>
      {videos.some(item => item.hasGyroData) && (
        <small>레이싱 드론 영상 2편 · <a href="https://fpv.ifi.uzh.ch/datasets/">UZH Robotics and Perception Group · Race 1</a> · <a href="https://creativecommons.org/licenses/by-nc-sa/3.0/">CC BY-NC-SA 3.0</a> · 비상업 연구용 · 영상 변환 및 손상 재현</small>
      )}
      {idle && videos.some(item => item.hasFlightData && item.title.includes('오스틴')) && (
        <small>AirLock+ · Zhiyun Deng, Austin Case, Luis Sentis · <a href="https://huggingface.co/datasets/zhiyundeng/AirLock-WACV2026">원본</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> · 재생본 변환 및 기록 발췌</small>
      )}
      <dialog ref={modal} className="scene-dialog library-dialog" aria-label="영상 재생" onClose={() => setPreviewVideo(null)}>
        <header><strong>{previewVideo?.title}</strong>
          <button type="button" className="button" onClick={() => modal.current?.close()}>닫기</button>
        </header>
        {previewVideo && <video controls autoPlay playsInline key={previewVideo.id}
          aria-label={previewVideo.title} poster={previewVideo.preview}
          src={'/api/library/' + previewVideo.id + '/play'} onError={() => setPlayError(true)} />}
        {playError && <p role="alert">영상을 재생할 수 없습니다. 재생 파일을 확인해 주세요.</p>}
      </dialog>
    </>
  )
  const heading = <strong>검색 대상 영상 · {included.size}/{videos.length}개 선택</strong>
  if (idle) return <section className="library">{heading}{content}</section>
  return <>
    <button className="scope-button" type="button" aria-haspopup="dialog" disabled={locked}
      onClick={() => scope.current?.showModal()}>검색 대상　{included.size}/{videos.length} ▾</button>
    <dialog className="scene-dialog library scope-modal" ref={scope} aria-label="검색 대상 변경">
      <header>{heading}<button type="button" className="button" onClick={() => scope.current?.close()}>완료</button></header>
      {content}
    </dialog>
  </>
}
