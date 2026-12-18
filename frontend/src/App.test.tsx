import { fireEvent, render, screen } from '@testing-library/react'
import App from './App'
import { StepIndicator } from './app/StepIndicator'

function mockInfo(body: unknown, status = 200) {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) =>
    new Response(JSON.stringify(url === '/api/library' ? [] : body), { status }))
}

describe('App shell', () => {
  afterEach(() => vi.restoreAllMocks())

  it('renders the fixed shell with search input and result region', () => {
    mockInfo({}, 503)
    render(<App />)
    expect(screen.getByRole('heading', { name: '영상 검색·분석' })).toBeInTheDocument()
    expect(screen.getByRole('searchbox', { name: '검색어' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: '결과' })).toBeInTheDocument()
  })

  it('shows video titles, thumbnail and duration before a search', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => Response.json(
      url === '/api/library' ? [{ id: '0123456789abcdef', durationSec: 119.8, title: '해안선' }] : {},
    ))
    render(<App />)
    expect(await screen.findByText('해안선')).toBeVisible()
    expect(screen.getByText('2:00')).toBeVisible()
    expect(screen.getByRole('presentation')).toHaveAttribute('src', '/api/library/0123456789abcdef/preview')
  })

  it('selects individual videos separately from playback and excludes empty searches', async () => {
    let request: { videoIds?: string[] } | undefined
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, init) => {
      if (url === '/api/library') return Response.json([
        { id: '0123456789abcdef', durationSec: 40, title: '해안선' },
        { id: '123456789abcdef0', durationSec: 60, title: '도심' },
      ])
      if (url === '/api/sessions') return Response.json({ sessionId: 'ses_1' }, { status: 201 })
      if (url === '/api/generations') request = JSON.parse(String(init?.body))
      return new Response('{}', { status: 503 })
    })
    render(<App />)
    const city = await screen.findByRole('checkbox', { name: '도심 검색에 포함' })
    expect(city).toBeChecked()
    const search = screen.getByRole('button', { name: /^검색$/ })
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: '건물' } })
    fireEvent.click(screen.getByText('전체 해제'))
    expect(search).toBeDisabled()
    fireEvent.click(screen.getByText('전체 선택'))
    expect(city).toBeChecked()
    fireEvent.click(screen.getByText('전체 해제'))
    fireEvent.click(city)
    expect(screen.queryByRole('dialog')).toBeNull()
    fireEvent.click(search)
    await vi.waitFor(() => expect(request?.videoIds).toEqual(['123456789abcdef0']))
  })

  it('shows the profile and warns that mock results are fixed', async () => {
    mockInfo({ profile: 'mock', egressPolicy: 'local-only', composeStrategy: 'baseline', services: {} })
    render(<App />)
    expect(await screen.findByTestId('profile-badge')).toHaveTextContent('mock')
    expect(screen.getByTestId('mock-notice')).toHaveTextContent('검색어와 관계없이')
    // 배치 요청을 반영하지 않는 설정에서는 배치 예시를 보이지 않는다.
    expect(screen.queryByRole('group', { name: '화면 구성 예시' })).not.toBeInTheDocument()
  })

  it('keeps the request unchanged without layout controls', async () => {
    const calls: { url: string; body?: string }[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, init) => {
      calls.push({ url: String(url), body: init?.body as string | undefined })
      if (url === '/api/info') return Response.json({ profile: 'gpu', egressPolicy: 'local-only', composeStrategy: 'adaptive' })
      if (url === '/api/library') return Response.json([])
      if (url === '/api/sessions') return Response.json({ sessionId: 'ses_1' }, { status: 201 })
      return new Response('{}', { status: 503 })
    })
    render(<App />)
    await screen.findByTestId('profile-badge')
    expect(screen.queryByRole('group', { name: '화면 구성 예시' })).not.toBeInTheDocument()
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: '습지 흙길' } })
    fireEvent.click(screen.getByRole('button', { name: /^검색$/ }))
    await vi.waitFor(() => expect(calls.some(c => c.body && JSON.parse(c.body).text === '습지 흙길')).toBe(true))
  })

  it('shows no badge when the info response is malformed', async () => {
    mockInfo({ profile: 'prod' })
    render(<App />)
    await Promise.resolve()
    expect(screen.queryByTestId('profile-badge')).not.toBeInTheDocument()
    expect(screen.queryByTestId('mock-notice')).not.toBeInTheDocument()
  })
})

describe('StepIndicator', () => {
  const classes = () => screen.getAllByRole('listitem').map((li) => li.className.replace('steps__item steps__item--', ''))

  it('uses server timing deltas even when events arrive together', () => {
    render(<StepIndicator status={{ kind: 'completed', resultCount: 5, fallbackUsed: true }}
      timing={{ planning: 5, searching: 2005, composing: 2175, done: 2200 }} />)
    expect(screen.getByText('2.00초')).toBeVisible()
    expect(screen.getByText('170 ms')).toBeVisible()
    expect(screen.getByText('25 ms')).toBeVisible()
    expect(screen.getByText('총 2.20초')).toBeVisible()
  })

  it('marks earlier steps done and the current one active', () => {
    render(<StepIndicator status={{ kind: 'running', state: 'searching' }} />)
    expect(classes()).toEqual(['done', 'active', 'pending', 'pending'])
  })

  it('marks every step done on completion and the last one failed on failure', () => {
    const { rerender } = render(<StepIndicator status={{ kind: 'completed', resultCount: 1, fallbackUsed: false }} />)
    expect(classes()).toEqual(['done', 'done', 'done', 'done'])
    rerender(<StepIndicator status={{ kind: 'failed', code: 'X', message: 'x' }} />)
    expect(classes()).toEqual(['pending', 'pending', 'pending', 'failed'])
  })

  it('renders nothing before the first search', () => {
    const { container } = render(<StepIndicator status={{ kind: 'idle' }} />)
    expect(container).toBeEmptyDOMElement()
  })
})

it('reveals completed step output and lets the user close it', () => {
  render(<StepIndicator status={{ kind: 'running', state: 'searching' }} outputs={{ planning: { query: '해안선' } }} />)
  const toggle = screen.getByRole('button', { name: '요청 분석 JSON' })
  expect(screen.queryByRole('button', { name: '영상 검색 JSON' })).toBeNull()
  fireEvent.click(toggle)
  expect(screen.getByText(/"query": "해안선"/)).toBeVisible()
  fireEvent.click(toggle)
  expect(screen.queryByText(/"query": "해안선"/)).toBeNull()
})

describe('step processor labels', () => {
  const info = {
    profile: 'local-ai', composeStrategy: 'adaptive', egressPolicy: 'local-only',
    a2uiService: { llm: { provider: 'ollama', model: 'test-llm' } },
    sentrysearchService: { model: 'configured-vector' },
  } as const

  it('shows the configured model during search and the reported model afterwards', () => {
    const { rerender } = render(<StepIndicator info={info} status={{ kind: 'running', state: 'searching' }} />)
    expect(screen.getByText('configured-vector')).toBeVisible()
    rerender(<StepIndicator info={info} status={{ kind: 'completed', resultCount: 3, fallbackUsed: false }}
      outputs={{ searching: { model: 'actual-vector' } }} />)
    expect(screen.getAllByText('test-llm')).toHaveLength(2)
    expect(screen.getByText('actual-vector')).toBeVisible()
    expect(screen.queryByText('configured-vector')).toBeNull()
  })

  it('distinguishes measurement lookup and empty results from model calls', () => {
    render(<StepIndicator info={info} status={{ kind: 'completed', resultCount: 0, fallbackUsed: true }}
      outputs={{ planning: { source: 'telemetry' } }} />)
    expect(screen.getByText('FlightIndex')).toBeVisible()
    expect(screen.getByText('A2UI 기본 화면')).toBeVisible()
    expect(screen.getAllByText('test-llm')).toHaveLength(1)
    expect(screen.queryByText('configured-vector')).toBeNull()
  })

  it('distinguishes fallback after model use from template-only mode', () => {
    const status = { kind: 'completed', resultCount: 3, fallbackUsed: true } as const
    const { rerender } = render(<StepIndicator info={info} status={status} />)
    expect(screen.getByText('생성 시도 → 기본 화면')).toBeVisible()
    rerender(<StepIndicator info={{ ...info, composeStrategy: 'fallback_only' }} status={status} />)
    expect(screen.getByText('A2UI 기본 화면')).toBeVisible()
    expect(screen.getAllByText('test-llm')).toHaveLength(1)
  })
})

it('shows both engines and explains missing records without claiming a negative detection', async () => {
  const { CombinedEvidence } = await import('./app/CombinedEvidence')
  const output = { model: 'vision-model', combined: {
    scene: '해변', condition: '약 10초 순상승량', scanned: 102, candidates: 17, linked: 0,
    cutoff: 0.48246, explanation: '기록이 없어 확인할 수 없습니다.',
  } }
  render(<><StepIndicator status={{ kind: 'completed', resultCount: 0, fallbackUsed: true }}
    outputs={{ planning: { source: 'combined' }, searching: output }} />
    <CombinedEvidence output={output} /></>)
  expect(screen.getByText('SentrySearch + FlightIndex')).toBeVisible()
  expect(screen.getByText(/비행 기록 연결 0개/)).toBeVisible()
  expect(screen.getByText('기록이 없어 확인할 수 없습니다.')).toBeVisible()
})

it('distinguishes retained parent clips from the number of short windows', async () => {
  const { CombinedEvidence } = await import('./app/CombinedEvidence')
  render(<CombinedEvidence output={{ combined: {
    scene: '주차장', condition: '상승', scanned: 102, candidates: 20, linked: 18,
    cutoff: 0.48, detail: { scanned: 95, retained: 7, cutoff: 0.5321 }, explanation: '세부 구간 비교',
  } }} />)
  expect(screen.getByText(/두 검색에서 모두 선택된 시간대/)).toBeVisible()
  expect(screen.getByText(/세부 검색 통과 7개/)).toBeVisible()
  expect(screen.getByText(/세부 유사도 0.5321 이상 .*95구간/)).toBeVisible()
})

it('labels scale estimates and abstentions independently of measured altitude', async () => {
  const { CombinedEvidence } = await import('./app/CombinedEvidence')
  const output = { backend: 'motion', resultCount: 0,
    motion: { videos: 2, analyzed: 8, unknown: 8, windowSec: 10, usedTelemetry: false } }
  render(<><StepIndicator status={{ kind: 'completed', resultCount: 0, fallbackUsed: false }}
    outputs={{ planning: { source: 'motion' }, searching: output }} />
    <CombinedEvidence output={output} /></>)
  expect(screen.getByText('OpenCV · Optical Flow')).toBeVisible()
  expect(screen.getByText(/비행 기록 미사용/)).toBeVisible()
  expect(screen.getByText(/판단 보류 8개 · 표시 0개/)).toBeVisible()
})

it('shows the first motion candidate at three points inside the matched interval', async () => {
  const { CombinedEvidence } = await import('./app/CombinedEvidence')
  const matchRef = 'mr_' + 'a'.repeat(32)
  render(<CombinedEvidence output={{ resultCount: 1, results: [{ matchRef, title: '드론', startSec: 10, endSec: 20 }],
    motion: { videos: 1, analyzed: 8, unknown: 7, windowSec: 10, usedTelemetry: false } }} />)
  expect(screen.getAllByRole('img').map(img => img.getAttribute('src'))).toEqual(
    ['start', 'middle', 'end'].map(frame => '/api/media/' + matchRef + '/thumbnail?frame=' + frame))
})
