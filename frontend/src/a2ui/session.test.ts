import { createA2uiProcessor, rendererCapabilities } from './session'
import { VIDEO_CATALOG_ID } from './video/catalog'

describe('rendererCapabilities', () => {
  // Harness(GenerationEndpoints)와 a2ui-agent-sdk(A2uiRendererCapabilities)가 읽는 형식: {"1.0": {supportedCatalogIds}}
  it('declares the v1.0 basic and video catalogs under the "1.0" key', () => {
    const caps = rendererCapabilities(createA2uiProcessor({ loadMedia: () => Promise.reject(new Error('unused')) }))

    expect(Object.keys(caps)).toEqual(['1.0'])
    expect(caps['1.0']).toEqual({
      supportedCatalogIds: ['https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json', VIDEO_CATALOG_ID],
    })
  })
})
