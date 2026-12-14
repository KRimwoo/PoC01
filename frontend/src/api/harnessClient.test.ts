import { mediaUrl, parseGenerationEvent } from './harnessClient'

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

describe('mediaUrl', () => {
  it('builds URLs only for well-formed matchRefs', () => {
    expect(mediaUrl(`mr_${'0'.repeat(32)}`)).toBe(`/api/media/mr_${'0'.repeat(32)}`)
    expect(mediaUrl('../secret')).toBeNull()
    expect(mediaUrl('public/a.webm')).toBeNull()
  })
})
