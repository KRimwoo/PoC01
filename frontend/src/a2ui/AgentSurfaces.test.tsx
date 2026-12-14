import { act, render, screen } from '@testing-library/react'
import { AgentSurfaces } from './AgentSurfaces'
import { createA2uiProcessor } from './session'

// 공식 SDK가 이 툴체인(React 19, TypeScript 6, jsdom)에서 v1.0 메시지를 렌더링하는지 확인한다.
describe('AgentSurfaces', () => {
  it('renders a surface created from an A2UI v1.0 createSurface message', async () => {
    const processor = createA2uiProcessor({ loadMedia: () => Promise.reject(new Error('unused')) })
    render(<AgentSurfaces processor={processor} />)

    await act(async () => {
      await processor.processMessagesAsync([
        {
          version: '1.0',
          createSurface: {
            surfaceId: 'smoke',
            catalogId: 'https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json',
            components: [{ id: 'root', component: 'Text', text: { '@path': '/greeting' } }],
            dataModel: { greeting: '검색 준비 완료' },
          },
        },
      ])
    })

    expect(await screen.findByText('검색 준비 완료')).toBeInTheDocument()
  })
})
