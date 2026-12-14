// A2UI 렌더러 SDK 연동 지점. @a2ui/* import는 src/a2ui/ 안에서만 허용한다 (.dependency-cruiser.cjs).
import type { ReactCatalogComponent } from '@a2ui/react'
import { type ActionPayload, MessageProcessor, basicCatalog } from '@a2ui/web_core/v1_0'
import { type VideoCatalogOptions, createVideoCatalog } from './video/catalog'

export type A2uiProcessor = MessageProcessor<ReactCatalogComponent>
export type A2uiAction = ActionPayload

export function createA2uiProcessor(options: VideoCatalogOptions, onAction?: (action: A2uiAction) => void): A2uiProcessor {
  return new MessageProcessor<ReactCatalogComponent>([basicCatalog, createVideoCatalog(options)], onAction)
}

// v1.0의 ProtocolVersion 문자열은 'v' 접두사가 없다 (v0.x는 'v0.9'). 타입이 string을 허용하므로 상수로 고정한다.
// 확인: @a2ui/web_core 0.18.0 processing/adapters/base.d.ts, a2ui-agent-sdk 0.14.1 schema/v1_0/constants.py
const PROTOCOL_VERSION = '1.0'

/** Harness로 보내는 renderer capabilities (A2UI v1.0). catalog 협상은 a2ui-service의 SDK가 한다. */
export function rendererCapabilities(processor: A2uiProcessor): Record<string, unknown> {
  return processor.getRendererCapabilities({ versions: [PROTOCOL_VERSION] }) as unknown as Record<string, unknown>
}

/** 검증된 메시지를 적용한다. 렌더러가 거부한 메시지는 오류 목록으로 돌려준다. */
export function applyMessages(processor: A2uiProcessor, messages: unknown[]): string[] {
  return processor.processMessagesWithErrors(messages).map((error) => JSON.stringify(error))
}
