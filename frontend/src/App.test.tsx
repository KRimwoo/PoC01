import { render, screen } from '@testing-library/react'
import App from './App'
import { StepIndicator } from './app/StepIndicator'

function mockInfo(body: unknown, status = 200) {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify(body), { status }))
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

  it('shows the profile and warns that mock results are fixed', async () => {
    mockInfo({ profile: 'mock', egressPolicy: 'local-only', services: {} })
    render(<App />)
    expect(await screen.findByTestId('profile-badge')).toHaveTextContent('mock')
    expect(screen.getByTestId('mock-notice')).toHaveTextContent('검색어와 관계없이')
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
