import { useState } from 'react'
import { AgentSurfaces } from './a2ui/AgentSurfaces'
import { createA2uiProcessor } from './a2ui/session'

// 고정 Shell(검색 입력, 상태 영역) + 동적 Surface 영역. 검색 연결은 단계 2에서 구현한다.
export default function App() {
  const [processor] = useState(() => createA2uiProcessor())

  return (
    <main>
      <header>
        <h1>영상 검색·분석</h1>
      </header>
      <form aria-label="검색" onSubmit={(event) => event.preventDefault()}>
        <input type="search" aria-label="검색어" placeholder="찾을 장면을 설명하세요" disabled />
        <button type="submit" disabled>
          검색
        </button>
      </form>
      <section aria-label="결과">
        <AgentSurfaces processor={processor} />
      </section>
    </main>
  )
}
