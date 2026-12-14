import type { SearchStatus } from './useSearchSession'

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

/** 고정 Shell의 진행 단계 표시. 동적 Progress Surface와 별개로 현재 Generation 상태를 요약한다. */
export function StepIndicator({ status }: { status: SearchStatus }) {
  const states = stepStates(status)
  if (!states) {
    return null
  }
  return (
    <ol className="steps" aria-label="진행 단계">
      {STEPS.map((step, i) => (
        <li key={step.key} className={`steps__item steps__item--${states[i]}`} aria-current={states[i] === 'active' ? 'step' : undefined}>
          {step.label}
        </li>
      ))}
    </ol>
  )
}
