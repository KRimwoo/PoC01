import { getMediaSources, HarnessError, parseGenerationEvent } from './harnessClient'

const GEN = 'gen_1'

describe('parseGenerationEvent', () => {
  it('accepts a contract-conforming event and extracts seq', () => {
    const event = parseGenerationEvent(
      'generation.completed',
      `${GEN}:10`,
      JSON.stringify({ generationId: GEN, summary: { resultCount: 2, fallbackUsed: false } }),
      GEN,
    )
    expect(event).toEqual({ type: 'generation.completed', seq: 10, data: { generationId: GEN, summary: { resultCount: 2, fallbackUsed: false } } })
  })

  it.each([
    ['unknown type', 'generation.exploded', `${GEN}:1`, { generationId: GEN }],
    ['missing field', 'generation.failed', `${GEN}:1`, { generationId: GEN, code: 'X' }],
    ['extra field', 'generation.cancelled', `${GEN}:1`, { generationId: GEN, filePath: '/etc' }],
    ['other generation', 'generation.cancelled', `${GEN}:1`, { generationId: 'gen_2' }],
    ['bad event id', 'generation.cancelled', 'gen_2:1', { generationId: GEN }],
    ['bad seq', 'generation.cancelled', `${GEN}:0`, { generationId: GEN }],
  ])('rejects %s', (_, type, id, data) => {
    expect(() => parseGenerationEvent(type, id, JSON.stringify(data), GEN)).toThrow()
  })
})

describe('getMediaSources', () => {
  const REF = `mr_${'0'.repeat(32)}`
  const respond = (body: unknown, status = 200) =>
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify(body), { status }))

  afterEach(() => vi.restoreAllMocks())

  it('returns validated playback candidates for the matchRef', async () => {
    const fetchSpy = respond({ durationSec: 60, sources: [{ url: `/api/media/${REF}/0`, type: 'video/webm; codecs="vp9"' }] })

    await expect(getMediaSources(REF)).resolves.toEqual({
      durationSec: 60,
      sources: [{ url: `/api/media/${REF}/0`, type: 'video/webm; codecs="vp9"' }],
    })
    expect(fetchSpy).toHaveBeenCalledWith(`/api/media/${REF}/sources`)
  })

  it('does not request malformed references', async () => {
    const fetchSpy = respond({})
    await expect(getMediaSources('../secret')).rejects.toBeInstanceOf(HarnessError)
    await expect(getMediaSources('public/a.webm')).rejects.toBeInstanceOf(HarnessError)
    expect(fetchSpy).not.toHaveBeenCalled()
  })

  it.each([
    ['foreign url', { durationSec: 60, sources: [{ url: 'https://evil.example/x.mp4', type: 'video/mp4' }] }],
    ['other matchRef', { durationSec: 60, sources: [{ url: `/api/media/mr_${'1'.repeat(32)}/0`, type: 'video/mp4' }] }],
    ['path-like index', { durationSec: 60, sources: [{ url: `/api/media/${REF}/../x`, type: 'video/mp4' }] }],
    ['no sources', { durationSec: 60, sources: [] }],
    ['unknown field', { durationSec: 60, sources: [{ url: `/api/media/${REF}/0`, type: 'video/mp4' }], path: '/x' }],
  ])('rejects %s', async (_, body) => {
    respond(body)
    await expect(getMediaSources(REF)).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
  })

  it('reports HTTP errors', async () => {
    respond({ detail: 'x' }, 404)
    await expect(getMediaSources(REF)).rejects.toMatchObject({ status: 404 })
  })
})
