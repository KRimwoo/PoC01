import { A2uiSurface, type ReactCatalogComponent } from '@a2ui/react'
import type { SurfaceModel } from '@a2ui/web_core/v1_0'
import { useEffect, useState } from 'react'
import type { A2uiProcessor } from './session'

// 공식 가이드(client-integration, React)의 Surface 마운트 패턴을 따른다.
// visibleSurfaceIds가 주어지면 해당 Surface만 그린다(현재 Generation의 화면).
export function AgentSurfaces({ processor, visibleSurfaceIds }: { processor: A2uiProcessor; visibleSurfaceIds?: readonly string[] }) {
  const [surfaces, setSurfaces] = useState<SurfaceModel<ReactCatalogComponent>[]>(() => Array.from(processor.getSurfaces().values()))

  useEffect(() => {
    const sync = () => setSurfaces(Array.from(processor.getSurfaces().values()))
    const created = processor.onSurfaceCreated(sync)
    const deleted = processor.onSurfaceDeleted(sync)
    sync()
    return () => {
      created.unsubscribe()
      deleted.unsubscribe()
    }
  }, [processor])

  const shown = visibleSurfaceIds ? surfaces.filter((s) => visibleSurfaceIds.includes(s.id)) : surfaces
  return (
    <div className="a2ui-surfaces">
      {shown.map((surface) => (
        <section key={surface.id} data-surface-id={surface.id} aria-label={surface.id.startsWith('progress-') ? '진행 상태' : '검색 결과'}>
          <A2uiSurface surface={surface} />
        </section>
      ))}
    </div>
  )
}
