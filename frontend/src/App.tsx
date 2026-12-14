import { type FormEvent, useMemo, useState } from 'react'
import { AgentSurfaces } from './a2ui/AgentSurfaces'
import type { GenerationScenarios } from './api/harnessClient'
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
  const session = useSearchSession(scenarios)
  const [text, setText] = useState('')
  const running = session.status.kind === 'running'

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (text.trim()) {
      void session.search(text.trim())
    }
  }

  return (
    <main>
      <header>
        <h1>영상 검색·분석</h1>
      </header>
      <form aria-label="검색" onSubmit={onSubmit}>
        <input
          type="search"
          aria-label="검색어"
          placeholder="찾을 장면을 설명하세요"
          value={text}
          maxLength={2000}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" disabled={!text.trim()}>
          검색
        </button>
        {running && (
          <button type="button" onClick={() => void session.cancel()}>
            취소
          </button>
        )}
      </form>
      <p role="status" data-testid="search-status" data-kind={session.status.kind}>
        {statusText(session.status)}
      </p>
      {session.rendererErrors.length > 0 && (
        <p role="alert">화면 일부를 표시하지 못했습니다 ({session.rendererErrors.length}건).</p>
      )}
      <section aria-label="결과">
        <AgentSurfaces processor={session.processor} visibleSurfaceIds={session.surfaceIds} />
      </section>
    </main>
  )
}
