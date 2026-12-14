// A2UI 렌더러 SDK 연동 지점. @a2ui/* import는 src/a2ui/ 안에서만 허용한다 (.dependency-cruiser.cjs).
import type { ReactCatalogComponent } from '@a2ui/react'
import { type ActionPayload, MessageProcessor, basicCatalog } from '@a2ui/web_core/v1_0'

export type A2uiProcessor = MessageProcessor<ReactCatalogComponent>

export function createA2uiProcessor(onAction?: (action: ActionPayload) => void): A2uiProcessor {
  // 커스텀 영상 catalog(VideoPlayer 등)는 단계 2에서 추가한다.
  return new MessageProcessor<ReactCatalogComponent>([basicCatalog], onAction)
}
