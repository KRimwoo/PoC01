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

it('links a dynamically added score chart to the list and player', async () => {
  const processor = createA2uiProcessor({ loadMedia: fakeMedia })
  const surface = resultSurface(RESULTS)
  const nodes = surface.createSurface.components
  nodes.push({ ...nodes[0]!, id: 'chart', component: 'VideoScoreChart' })
  nodes.find(node => node.id === 'root')!.children!.unshift('chart')
  render(<AgentSurfaces processor={processor} />)
  await act(async () => {
    expect(applyMessages(processor, [surface])).toEqual([])
  })
  const chart = await screen.findByRole('region', { name: '검색 점수 비교' })
  await act(async () => {
    fireEvent.click(within(chart).getByRole('button', { name: /2위/ }))
  })
  expect((await screen.findAllByTestId('video-result'))[1]).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByText(/전체 0:40.0/)).toBeInTheDocument()
})

it('opens the selected candidate in the grid player', async () => {
  const processor = createA2uiProcessor({ loadMedia: fakeMedia })
  const surface = resultSurface(RESULTS)
  const nodes = surface.createSurface.components
  nodes[0]!.component = 'VideoGrid'
  nodes.splice(1, 1)
  nodes[1]!.children = ['list']
  render(<AgentSurfaces processor={processor} />)
  await act(async () => {
    expect(applyMessages(processor, [surface])).toEqual([])
  })
  expect(screen.queryByTestId('video-player')).toBeNull()
  const dialog = document.querySelector('dialog')!
  dialog.showModal = () => dialog.setAttribute('open', '')
  fireEvent.click((await screen.findAllByTestId('video-result'))[1]!)
  expect(await screen.findByTestId('video-player')).toHaveAttribute('data-start-sec', '18.5')
  fireEvent(dialog, new Event('close'))
  expect(screen.queryByTestId('video-player')).toBeNull()
})

it('compares recorded values, preserves zero and selects the corresponding video', async () => {
  const processor = createA2uiProcessor({ loadMedia: fakeMedia })
  const surface = resultSurface([
    { ...RESULTS[0], deltaAltitudeM: 0, jitterDps: 5 },
    { ...RESULTS[1], deltaAltitudeM: -2.5 },
  ])
  const nodes = surface.createSurface.components
  nodes.push({ ...nodes[0]!, id: 'metrics', component: 'VideoMetrics' })
  nodes.find(node => node.id === 'root')!.children!.push('metrics')
  render(<AgentSurfaces processor={processor} />)
  await act(async () => { expect(applyMessages(processor, [surface])).toEqual([]) })
  const table = within(await screen.findByRole('table'))
  expect(table.getByText('0.00')).toBeVisible()
  expect(table.getByText('-2.50')).toBeVisible()
  expect(table.queryByText(/자이로/)).toBeNull()
  await act(async () => { fireEvent.click(table.getByRole('button', { name: /2위/ })) })
  expect((await screen.findAllByTestId('video-result'))[1]).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByText(/전체 0:40.0/)).toBeInTheDocument()
})

it('only highlights the paired peak frame and clears it on seek', async () => {
  const processor = createA2uiProcessor({ loadMedia: async key => ({
    ...await fakeMedia(key), visualEvidence: {
      referenceTitle: '정상 기록', width: 636, height: 600, fps: 1, firstFrame: 4,
      peakFrame: 6, counts: [0, 1, 2, 1, 0, 0], cells: [40, 41],
    },
  }) })
  render(<AgentSurfaces processor={processor} />)
  await act(async () => { expect(applyMessages(processor, [resultSurface(RESULTS)])).toEqual([]) })
  const player = await screen.findByTestId<HTMLVideoElement>('video-player')
  vi.spyOn(player, 'pause').mockImplementation(() => undefined)
  fireEvent.click(screen.getByRole('button', { name: /차이 영역 보기/ }))
  expect(player.currentTime).toBe(6.5)
  fireEvent.seeked(player)
  expect(screen.getByRole('img', { name: /밝기 차이가 큰 영역/ })).toBeVisible()
  player.currentTime = 7
  fireEvent.seeked(player)
  expect(screen.queryByRole('img', { name: /밝기 차이가 큰 영역/ })).toBeNull()
})

it('allows contextual playback without inventing reference data', async () => {
  await renderSurface(RESULTS)
  const player = await screen.findByTestId<HTMLVideoElement>('video-player')
  vi.spyOn(player, 'play').mockResolvedValue(undefined)
  expect(screen.queryByText(/차이 영역 보기/)).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: /전후 3초/ }))
  expect(player.currentTime).toBe(1)
  fireEvent.click(screen.getByRole('button', { name: /0.5배속/ }))
  expect(player.currentTime).toBe(4)
  expect(player.playbackRate).toBe(0.5)
})
