import { A2uiSurface, type ReactCatalogComponent } from '@a2ui/react'
import type { SurfaceModel } from '@a2ui/web_core/v1_0'
import { useEffect, useState } from 'react'
import type { A2uiProcessor } from './session'

// 공식 가이드(client-integration, React)의 Surface 마운트 패턴을 따른다.
export function AgentSurfaces({ processor }: { processor: A2uiProcessor }) {
  const [surfaces, setSurfaces] = useState<SurfaceModel<ReactCatalogComponent>[]>(() =>
    Array.from(processor.getSurfaces().values()),
  )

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

  return (
    <div className="a2ui-surfaces">
      {surfaces.map((surface) => (
        <A2uiSurface key={surface.id} surface={surface} />
      ))}
    </div>
  )
}
