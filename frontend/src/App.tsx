import { type FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import { AgentSurfaces } from './a2ui/AgentSurfaces'
import { type GenerationScenarios, type HarnessInfo, getHarnessInfo } from './api/harnessClient'
import { asksForReport } from './app/asksForReport'
import { ResultReport } from './app/ResultReport'
import { CombinedEvidence } from './app/CombinedEvidence'
import { ScreenChecks } from './app/ScreenChecks'
import { SearchInput } from './app/Scenarios'
import { VideoLibrary } from './app/VideoLibrary'
import { StepIndicator } from './app/StepIndicator'
import { statusText } from './app/statusText'
import { useSearchSession } from './app/useSearchSession'

/** mock 프로파일 시나리오(?search=empty&llm=malformed). 다른 프로파일에서는 Harness가 거부한다. */
function scenariosFromUrl(search: string): GenerationScenarios | undefined {
  const params = new URLSearchParams(search)
  const scenarios: GenerationScenarios = {}
  const s = params.get('search')
  const l = params.get('llm')
  if (s) scenarios.search = s
  if (l) scenarios.llm = l
  return Object.keys(scenarios).length > 0 ? scenarios : undefined
}

// 고정 Shell(검색 입력, 상태 영역) + 동적 Surface 영역(현재 Generation의 A2UI 화면).
export default function App({ locationSearch = typeof window === 'undefined' ? '' : window.location.search }: { locationSearch?: string }) {
  const scenarios = useMemo(() => scenariosFromUrl(locationSearch), [locationSearch])
  const [videoIds, setVideoIds] = useState<string[] | undefined>()
  const emptySelection = videoIds?.length === 0
  const session = useSearchSession(scenarios, videoIds)
  const [hasMotionData, setHasMotionData] = useState(false)
  const [hasFlightData, setHasFlightData] = useState(false)
  const [text, setText] = useState('')
  const running = session.status.kind === 'running'
  const [info, setInfo] = useState<HarnessInfo | null>(null)
  useEffect(() => {
    let active = true
    getHarnessInfo().then(
      (loaded) => active && setInfo(loaded),
      () => undefined, // 표시용 정보다. 실패해도 검색은 막지 않는다.
    )
    return () => {
      active = false
    }
  }, [])

  const resultArea = useRef<HTMLElement>(null)
  const reportDialog = useRef<HTMLDialogElement>(null)
  const [report, setReport] = useState<{ matchRef?: string }>()
  function openReport(target: { matchRef?: string }) {
    setReport(target)
    reportDialog.current?.showModal()
  }
  const canReport = session.status.kind === 'completed' && session.status.resultCount > 0
  const wantsReport = canReport && asksForReport(text)

  function ask(query: string) {
    if (emptySelection) return
    setText(query)
    void session.search(query)
  }

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (wantsReport) {
      openReport({})
      setText('')
      return
    }
    if (!emptySelection && text.trim()) {
      void session.search(text.trim())
    }
  }

  return (
    <main className="app a2ui-dark">
      <header className="app__header">
        <h1>영상 검색·분석</h1>
        {info && (
          <span className={`profile-badge profile-badge--${info.profile}`} data-testid="profile-badge">
            {info.profile}
          </span>
        )}
      </header>
      {info?.profile === 'mock' && (
        <p className="notice" data-testid="mock-notice">
          Mock 프로파일: 검색어와 관계없이 미리 정한 결과(공개 항공 영상 7개 구간)를 돌려줍니다. 화면 흐름과 재생을 확인하는 용도입니다.
        </p>
      )}
      <form className="search-bar" aria-label="검색" onSubmit={onSubmit}>
        <SearchInput text={text} onChange={setText} onSearch={ask}
          enabled={!emptySelection && !running && !!info && info.profile !== 'mock'}
          hasMotionData={hasMotionData} hasFlightData={hasFlightData} />
        <button type="submit" className="button button--primary" disabled={(emptySelection && !wantsReport) || !text.trim()}>
          {wantsReport ? '보고서 보기' : '검색'}
        </button>
        {running && (
          <button type="button" className="button" onClick={() => void session.cancel()}>
            취소
          </button>
        )}
      </form>
      <StepIndicator info={info} key={session.generationId} status={session.status} outputs={session.outputs} timing={session.timing} />
      <div className="status-row">
        <p role="status" className="status" data-testid="search-status" data-kind={session.status.kind}>
          {statusText(session.status)}
        </p>
        <ScreenChecks key={session.generationId} status={session.status} />
      </div>
      <dialog className="scene-dialog report-modal" aria-label="검토 보고서" ref={reportDialog}
        onClose={() => {
          if (!report?.matchRef) resultArea.current?.focus({ preventScroll: true })
          setReport(undefined)
        }}>
        <button className="button report-close" type="button" onClick={() => reportDialog.current?.close()}>닫기</button>
        {report && <ResultReport outputs={session.outputs} {...report} />}
      </dialog>
      <CombinedEvidence output={session.outputs.searching} />
      {emptySelection && <p className="view-note" role="alert">검색할 영상을 한 개 이상 선택해 주세요.</p>}
      <VideoLibrary selected={videoIds} onSelect={setVideoIds} locked={running} onMotionData={setHasMotionData} onFlightData={setHasFlightData} idle={session.status.kind === 'idle'} chunks={info?.sentrysearchService?.indexManifest?.chunksByVideo} />
      {session.rendererErrors.length > 0 && (
        <p role="alert">화면 일부를 표시하지 못했습니다 ({session.rendererErrors.length}건).</p>
      )}
      <section ref={resultArea} tabIndex={-1} className="surfaces" aria-label="결과" onClick={event => {
        const target = event.target
        const matchRef = target instanceof Element && target.closest<HTMLElement>('button[data-report-ref]')?.dataset['reportRef']
        if (canReport && matchRef) openReport({ matchRef })
      }}>
        <AgentSurfaces processor={session.processor} visibleSurfaceIds={
          session.status.kind === 'completed'
            ? session.surfaceIds.filter((id) => !id.startsWith('progress-'))
            : session.surfaceIds
        } />
      </section>
    </main>
  )
}
