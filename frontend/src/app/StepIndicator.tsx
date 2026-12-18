import { useEffect, useState } from 'react'
import type { HarnessInfo } from '../api/harnessClient'
import type { SearchStatus, Timing, StepOutputs } from './useSearchSession'

const STEPS = [
  { key: 'planning', label: '요청 분석' },
  { key: 'searching', label: '영상 검색' },
  { key: 'composing', label: '화면 구성' },
  { key: 'done', label: '완료' },
] as const

type StepState = 'pending' | 'active' | 'done' | 'failed'

function stepStates(status: SearchStatus): StepState[] | null {
  switch (status.kind) {
    case 'idle':
      return null
    case 'completed':
      return STEPS.map(() => 'done')
    case 'running': {
      const current = Math.max(
        STEPS.findIndex((s) => s.key === status.state),
        0,
      )
      return STEPS.map((_, i) => (i < current ? 'done' : i === current ? 'active' : 'pending'))
    }
    case 'failed':
    case 'cancelled':
      // 어느 단계에서 멈췄는지는 Progress Surface가 보여준다. 여기서는 마지막 단계만 실패로 표시한다.
      return STEPS.map((_, i) => (i === STEPS.length - 1 ? 'failed' : 'pending'))
  }
}

function field(output: unknown, key: string): unknown {
  if (!output || typeof output !== 'object') return undefined
  return (output as Record<string, unknown>)[key]
}

function processors(info: HarnessInfo | null, status: SearchStatus, outputs: StepOutputs) {
  const completed = status.kind === 'completed' ? status : undefined
  const strategy = completed?.taskContract?.strategy ?? info?.composeStrategy
  const llm = info?.a2uiService?.llm
  const mock = info?.profile === 'mock'
  const model = mock ? '모의 모델' : llm?.model || '모델 정보 없음'
  const provider = mock ? 'Mock' : llm?.provider
  const actual = field(outputs.searching, 'model')
  const previous = field(outputs.planning, 'previousAction')
  const combined = field(outputs.planning, 'source') === 'combined'
  const telemetry = field(outputs.planning, 'source') === 'telemetry' ||
    field(outputs.searching, 'backend') === 'telemetry'
  const embedding = typeof actual === 'string' && actual ? actual : info?.sentrysearchService?.model
  const count = completed?.resultCount ?? field(outputs.searching, 'resultCount')
  const skip = strategy === 'fallback_only' || (count === 0 && (strategy === 'adaptive' || strategy === 'dynamic'))
  const role = strategy === 'adaptive' ? '목적 판단' : strategy === 'dynamic' ? '배치 선택' : '화면 생성'
  return {
    planning: [model, provider ? provider + ' · 의도 추론' : '의도 추론'],
    searching: typeof previous === 'string' ? [previous, previous === '최고 고도 비교' ? '이전 후보 · FlightIndex' : '이전 후보 · 재검색 생략']
      : field(outputs.planning, 'source') === 'highlights' || field(outputs.searching, 'highlights') === true
        ? ['SentrySearch Highlights', '기존 임베딩 비교 · k-NN']
      : field(outputs.planning, 'source') === 'motion' || field(outputs.searching, 'backend') === 'motion'
        ? ['OpenCV · Optical Flow', '화면 축척 변화 · 사전 분석']
      : telemetry ? ['FlightIndex', '비행 기록 계산 · 모델 미사용']
      : mock ? ['모의 검색', '고정 결과 · 모델 미사용']
      : [embedding || '모델 정보 없음', combined ? 'SentrySearch + FlightIndex' : 'SentrySearch · 벡터 검색'],
    composing: skip ? ['A2UI 기본 화면', '모델 미사용']
      : [model, completed?.fallbackUsed ? '생성 시도 → 기본 화면' : role + ' · A2UI 조립'],
    done: ['Harness', completed?.taskContract ? '화면 검증 · 모델 미사용' : '상태 집계 · 모델 미사용'],
  }
}

/** 고정 Shell의 진행 단계 표시. 동적 Progress Surface와 별개로 현재 Generation 상태를 요약한다. */
export function StepIndicator({ status, info = null, timing = {}, outputs = {} }: {
  status: SearchStatus; info?: HarnessInfo | null; timing?: Timing; outputs?: StepOutputs
}) {
  const [open, setOpen] = useState<keyof Timing | null>(null)
  const active = status.kind === 'running' ? status.state : null
  const [live, setLive] = useState({ active, ms: 0 })
  useEffect(() => {
    if (!active || active === 'accepted') return
    const start = performance.now()
    const timer = setInterval(() => setLive({ active, ms: performance.now() - start }), 100)
    return () => clearInterval(timer)
  }, [active])

  function duration(key: (typeof STEPS)[number]['key']) {
    if (key === 'done') return timing.done === undefined ? '' : '총 ' + formatMs(timing.done)
    const start = timing[key]
    if (start === undefined) return ''
    const end = (key === 'planning' ? timing.searching : key === 'searching' ? timing.composing : undefined) ?? timing.done
    if (end !== undefined) return formatMs(end - start)
    return active === key ? formatMs(live.active === key ? live.ms : 0) : ''
  }

  const labels = processors(info, status, outputs)
  const states = stepStates(status)
  if (!states) {
    return null
  }
  return (
    <section className="pipeline">
    <ol className="steps" aria-label="진행 단계">
      {STEPS.map((step, i) => (
        <li key={step.key} className={`steps__item steps__item--${states[i]}`} aria-current={states[i] === 'active' ? 'step' : undefined}>
          {step.key === 'done' && status.kind === 'failed' ? '실패' :
            step.key === 'done' && status.kind === 'cancelled' ? '취소' : step.label}
          <span className="step-time">{duration(step.key)}</span>
          <span className="step-processor">
            {states[i] === 'pending' && timing[step.key] === undefined && outputs[step.key] === undefined
              ? (status.kind === 'running' ? '대기 중' : '미실행')
              : <><strong>{labels[step.key][0]}</strong><span>{labels[step.key][1]}</span></>}
          </span>
          {outputs[step.key] !== undefined && (
            <button type="button" aria-expanded={open === step.key} aria-controls="stage-output"
              aria-label={step.label + ' JSON'} onClick={() => setOpen(open === step.key ? null : step.key)}>
              {open === step.key ? '▴ 닫기' : '▾ JSON'}
            </button>
          )}
        </li>
      ))}
    </ol>
    <div id="stage-output" hidden={!open}>
      {open && <>
        <strong>{{ planning: '요청 해석', searching: '검색 후보와 모델 정보', composing: 'A2UI 화면 메시지', done: '표시 방식과 검증 결과' }[open]}</strong>
        <pre tabIndex={0}>{JSON.stringify(outputs[open], null, 2)}</pre>
      </>}
    </div>
    </section>
  )
}

function formatMs(ms: number) {
  return ms < 1000 ? Math.round(ms) + ' ms' : (ms / 1000).toFixed(2) + '초'
}
