// @vitest-environment node
// CONTRACTS §4: 에이전트용 catalog 정의(catalogs/video/v1/catalog.json)와 프론트엔드 구현이 일치해야 한다.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { VIDEO_CATALOG_ID, createVideoCatalog } from '../../src/a2ui/video/catalog'

type CatalogDefinition = { catalogId: string; components: Record<string, { properties: Record<string, unknown>; required: string[] }> }

const definition = JSON.parse(
  readFileSync(fileURLToPath(new URL('../../../catalogs/video/v1/catalog.json', import.meta.url)), 'utf8'),
) as CatalogDefinition

describe('video catalog consistency', () => {
  const catalog = createVideoCatalog({ loadMedia: () => Promise.reject(new Error('unused')) })

  it('uses the same catalogId', () => {
    expect(catalog.id).toBe(definition.catalogId)
    expect(VIDEO_CATALOG_ID).toBe(definition.catalogId)
  })

  it('implements exactly the components the definition declares, with the same props', () => {
    const implemented = [...catalog.components.keys()].sort()
    expect(implemented).toEqual(Object.keys(definition.components).sort())
    for (const [name, component] of catalog.components) {
      const declared = Object.keys(definition.components[name]!.properties).filter((p) => p !== 'component').sort()
      const shape = (component.schema as unknown as { shape: Record<string, unknown> }).shape
      expect(Object.keys(shape).sort(), name).toEqual(declared)
    }
  })
})
