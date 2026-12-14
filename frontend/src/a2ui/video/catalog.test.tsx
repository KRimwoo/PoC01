import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { AgentSurfaces } from '../AgentSurfaces'
import { applyMessages, createA2uiProcessor } from '../session'
import { VIDEO_CATALOG_ID } from './catalog'

const BASIC = 'https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json'
const REF_A = `mr_${'a'.repeat(32)}`
const REF_B = `mr_${'b'.repeat(32)}`

// a2ui-service가 만드는 결과 Surface와 같은 구조 (services/a2ui-service domain/tasks/video_search.py)
function resultSurface(results: unknown) {
  return {
    version: '1.0',
    createSurface: {
      surfaceId: 'result-g1',
      components: [
        { id: 'list', component: 'VideoResultList', '@catalogId': VIDEO_CATALOG_ID, items: { '@path': '/results' }, selection: { '@path': '/selection' } },
        { id: 'player', component: 'VideoPlayer', '@catalogId': VIDEO_CATALOG_ID, source: { '@path': '/selection' } },
        { id: 'root', component: 'Column', '@catalogId': BASIC, children: ['list', 'player'] },
      ],
      dataModel: {
        results,
        selection: { matchRef: REF_A, startSec: 4, endSec: 10 },
      },
    },
  }
}

const DURATION: Record<string, number> = { [REF_A]: 60, [REF_B]: 40 }

function fakeMedia(matchRef: string) {
  const durationSec = DURATION[matchRef]
  return durationSec === undefined
    ? Promise.reject(new Error('not found'))
    : Promise.resolve({
        durationSec,
        sources: [
          { url: `/media/${matchRef}/0`, type: 'video/webm; codecs="vp9"' },
          { url: `/media/${matchRef}/1`, type: 'video/mp4' },
        ],
      })
}

async function renderSurface(results: unknown, loadMedia = fakeMedia) {
  const processor = createA2uiProcessor({ loadMedia })
  render(<AgentSurfaces processor={processor} />)
  await act(async () => {
    expect(applyMessages(processor, [resultSurface(results)])).toEqual([])
  })
}

const RESULTS = [
  { matchRef: REF_A, title: '결과 1', startSec: 4, endSec: 10, score: 0.82, rank: 1 },
  { matchRef: REF_B, title: '결과 2', startSec: 18.5, endSec: 30, score: 0.74, rank: 2 },
]

describe('video catalog', () => {
  it('shows rank, time range and score of each result (UC01-R2)', async () => {
    await renderSurface(RESULTS)

    const items = await screen.findAllByTestId('video-result')
    expect(items).toHaveLength(2)
    expect(within(items[1]!).getByText('2위')).toBeInTheDocument()
    expect(within(items[1]!).getByText('0:18.5–0:30.0')).toBeInTheDocument()
    expect(within(items[1]!).getByText('점수 0.74')).toBeInTheDocument()
    expect(items[0]).toHaveAttribute('aria-pressed', 'true')
  })

  it('selecting a result points the player at its candidates and start time (UC01-R3)', async () => {
    await renderSurface(RESULTS)
    const player = await screen.findByTestId('video-player')
    expect([...player.querySelectorAll('source')].map((s) => [s.getAttribute('src'), s.getAttribute('type')])).toEqual([
      [`/media/${REF_A}/0`, 'video/webm; codecs="vp9"'],
      [`/media/${REF_A}/1`, 'video/mp4'],
    ])
    expect(screen.getByText(/전체 1:00.0/)).toBeInTheDocument()

    await act(async () => {
      fireEvent.click((await screen.findAllByTestId('video-result'))[1]!)
    })

    const next = await screen.findByTestId('video-player')
    await vi.waitFor(() => expect(next.querySelector('source')).toHaveAttribute('src', `/media/${REF_B}/0`))
    expect(screen.getByTestId('video-player')).toHaveAttribute('data-start-sec', '18.5')
    expect(screen.getAllByTestId('video-result')[1]).toHaveAttribute('aria-pressed', 'true')
  })

  it('shows an error when the media cannot be loaded', async () => {
    await renderSurface(RESULTS, () => Promise.reject(new Error('404')))

    expect(await screen.findByRole('alert')).toHaveTextContent('영상을 불러오지 못했습니다.')
    expect(screen.queryByTestId('video-player')).not.toBeInTheDocument()
  })

  it('shows an error when no candidate is playable', async () => {
    await renderSurface(RESULTS)
    const player = await screen.findByTestId('video-player')

    fireEvent.error([...player.querySelectorAll('source')].at(-1)!)

    expect(await screen.findByRole('alert')).toHaveTextContent('재생할 수 있는 형식이 없습니다')
  })

  it('reports malformed result data instead of guessing', async () => {
    await renderSurface([{ matchRef: REF_A, startSec: 'soon' }])

    expect(await screen.findByRole('alert')).toHaveTextContent('결과 목록 형식이 올바르지 않습니다.')
  })
})
