import { useRef, useState, type KeyboardEvent } from 'react'

type SearchInputProps = {
  text: string
  onChange: (text: string) => void
  onSearch: (text: string) => void
  enabled: boolean
  hasFlightData: boolean
  hasMotionData: boolean
}

const examples = [
  { label: '화면 깨짐', query: '픽셀 깨진구간 찾아줘', keywords: '이상현상 화질 스트림 손상 깨짐 깨진 구간' },
  { label: '흔들림', query: '화면이 심하게 흔들리는 구간 찾아줘', keywords: '이상현상 선회 진동 떨림 자이로' },
  { label: '노이즈', query: '디지털 노이즈가 보이는 구간 찾아줘', keywords: '이상현상 화질 스트림 손상' },
  { label: '지붕 파손', query: '지붕 일부가 뜯겨 나간 건물을 찾아줘', keywords: '이상 이상현상 피해 시설 파손' },
  { label: '잔해 적치', query: '공장 건물 옆에 하얀 잔해가 쌓여 있는 장면을 보여줘', keywords: '이상 이상현상 피해 시설 잔해' },
  { label: '기상 현상', query: '구름이 소용돌이치는 허리케인 장면을 찾아줘', keywords: '이상 이상현상 태풍' },
  { label: '기록 누락', query: '차량 기록이 끊긴 구간을 찾아줘', requires: 'flight', keywords: '이상 이상현상 데이터 공백' },
  { label: '차량 검색', query: '주차장에 자동차가 여러 대 있는 장면을 모두 찾아줘' },
  { label: '점수 비교', query: '해안선이 보이는 구간의 검색 점수를 비교해 줘' },
  { label: '복합 검색', query: '주차장이 보이는 장면 중 고도가 가장 빠르게 오른 구간을 보여줘', requires: 'flight' },
  { label: '비행 기록', query: '고도 400m 이상인 장면을 모두 찾아줘', requires: 'flight' },
  { label: '영상 추정', query: '영상만 보고 하강하는 것 같은 구간을 보여줘', requires: 'motion' },
]

export function SearchInput({ text, onChange, onSearch, enabled, hasFlightData, hasMotionData }: SearchInputProps) {
  const [open, setOpen] = useState(false)
  const [filter, setFilter] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const panel = useRef<HTMLElement>(null)
  const words = filter.trim().toLowerCase().split(/\s+/)
  const matches = examples.filter(({ label, query, requires, keywords = '' }) => {
    if (requires === 'flight' && !hasFlightData) return false
    if (requires === 'motion' && !hasMotionData) return false
    return words.every(word => (label + ' ' + query + ' ' + keywords).toLowerCase().includes(word))
  })
  const visible = enabled && open && matches.length > 0

  function dismiss() {
    input.current?.focus()
    setOpen(false)
  }

  function navigate(event: KeyboardEvent<HTMLDivElement>) {
    if (event.nativeEvent.isComposing) return
    if (event.key === 'Escape' && open) {
      event.preventDefault()
      dismiss()
    }
    if (event.key === 'Enter' && event.target === input.current) setOpen(false)
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return
    if (!visible) {
      if (enabled && !open) {
        event.preventDefault()
        setFilter('')
        setOpen(true)
      }
      return
    }
    event.preventDefault()
    const buttons = Array.from(panel.current!.querySelectorAll<HTMLButtonElement>('.suggestion'))
    const current = buttons.findIndex(button => button === event.target)
    const next = current + (event.key === 'ArrowDown' ? 1 : -1)
    if (current === -1 && event.key === 'ArrowUp') buttons.at(-1)?.focus()
    else (buttons[next] ?? input.current)?.focus()
  }

  return (
    <div className="search-input" onKeyDown={navigate} onBlur={event => {
      if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false)
    }}>
      <input ref={input} type="search" aria-label="검색어" placeholder="어떤 장면을 찾고 있나요?"
        value={text} maxLength={2000} autoComplete="off"
        aria-controls={visible ? 'search-examples' : undefined}
        onFocus={event => {
          if (!event.currentTarget.parentElement?.contains(event.relatedTarget)) setFilter('')
          setOpen(true)
        }}
        onClick={() => { if (!open) setFilter(''); setOpen(true) }}
        onChange={event => {
          onChange(event.target.value)
          setFilter(event.target.value)
          setOpen(true)
        }}
      />
      {visible && (
        <section ref={panel} id="search-examples" className="scenarios" aria-label="자연어 검색 예시"
          onMouseDown={event => event.preventDefault()}>
          <header><strong>이렇게 물어보세요</strong>
            <button type="button" aria-label="추천 질문 닫기" onClick={dismiss}>×</button>
          </header>
          {matches.map(({ label, query }) => (
            <button key={query} className="suggestion" type="button" onClick={() => {
              setOpen(false)
              onSearch(query)
            }}>
              <small>{label}</small><span>{query}</span><span aria-hidden="true">↗</span>
            </button>
          ))}
        </section>
      )}
    </div>
  )
}
