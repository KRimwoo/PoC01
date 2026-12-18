import { afterEach, expect, test, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { ResultReport } from './ResultReport'
import { asksForReport } from './asksForReport'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

test('distinguishes a report request from a scene query', () => {
  for (const text of ['보고서로 정리해줘', '이 결과를 보고서로 만들어 줘', '검색 결과 보고서', '지금 결과를 보고서처럼 보여줘']) {
    expect(asksForReport(text)).toBe(true)
  }
  expect(asksForReport('보고서가 찍힌 영상 찾아줘')).toBe(false)
})

const results = [1, 2].map(rank => ({
  rank, matchRef: 'mr_' + String(rank).repeat(32), title: '재현본', startSec: 8 + 2 * rank, endSec: 10 + 2 * rank, score: 1 / rank,
}))
const outputs = { planning: { query: '픽셀 깨짐' }, searching: { model: 'test', videoCount: 1, results } }

test('reports measured peak separately from rank and reopens the selected clip', async () => {
  vi.stubGlobal('fetch', async (url: string) => {
    const prefix = url.replace(/sources$/, '')
    const count = url.includes(results[1]!.matchRef) ? 409 : 182
    return Response.json({ durationSec: 28, sources: [{ url: prefix+'0', type: 'video/mp4' }],
      visualEvidence: { referenceTitle: '정상본', width: 636, height: 600, fps: 30,
        firstFrame: 360, peakFrame: count === 409 ? 384 : 356, counts: [count], cells: Array.from({ length: count }, (_, i) => i) },
    })
  })
  render(<ResultReport outputs={outputs} />)
  await screen.findByText(/2위 구간의 12.80초.*26.9%/)
  fireEvent.click(screen.getByRole('button', { name: /2위/ }))
  expect((await screen.findByTestId('video-player')).getAttribute('data-match-ref')).toBe(results[1]!.matchRef)
})

test('keeps candidates available when comparisons fail', async () => {
  vi.stubGlobal('fetch', async () => new Response(null, {status: 404}))
  render(<ResultReport outputs={outputs} />)
  await screen.findByText(/자료를 불러오지 못했습니다/)
  expect(screen.getAllByText(/비교 자료 조회 실패/)).toHaveLength(2)
  expect(screen.queryByText(/전체 격자의/)).toBeNull()
})

test('individual report loads only the requested match, even for repeated titles', async () => {
  const fetchMedia = vi.fn(async () => new Response(null, {status: 404}))
  vi.stubGlobal('fetch', fetchMedia)
  const ref = results[1]!.matchRef
  render(<ResultReport outputs={outputs} matchRef={ref} />)
  await screen.findByText(/비교 자료 조회 실패/)
  expect(screen.getByText(/2위 ·/)).toBeTruthy()
  expect(screen.queryByText(/1위/)).toBeNull()
  expect(screen.queryByText(/첫 번째 후보/)).toBeNull()
  expect(fetchMedia).toHaveBeenCalledTimes(1)
  for (const call of fetchMedia.mock.calls) expect(call).toEqual(['/api/media/' + ref + '/sources'])
})
