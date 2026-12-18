// Harness API 클라이언트. 브라우저의 모든 네트워크 호출(fetch, EventSource)은 이 디렉터리에서만 한다
// (CLAUDE.md §2-1, tests/architecture/networkBoundary.test.ts 로 검증). 계약: contracts/harness.openapi.json
import { z } from 'zod'

const SessionCreatedSchema = z.object({ sessionId: z.string().min(1) }).strict()
const GenerationAcceptedSchema = z.object({ generationId: z.string().min(1), eventsUrl: z.string().startsWith('/api/') }).strict()
const ActionAcceptedSchema = z
  .object({ generationId: z.string().min(1).nullable(), eventsUrl: z.string().startsWith('/api/').nullable() })
  .strict()
const ProblemSchema = z.object({ code: z.string().optional(), detail: z.string().optional(), previousOutput: z.record(z.unknown()).optional() }).passthrough()

export type JsonObject = Record<string, unknown>

export type GenerationScenarios = { search?: string; llm?: string }

export class HarnessError extends Error {
  readonly status: number
  readonly code: string | undefined

  constructor(message: string, status: number, code?: string) {
    super(message)
    this.name = 'HarnessError'
    this.status = status
    this.code = code
  }
}

async function postJson<T>(url: string, body: unknown, schema: z.ZodType<T>): Promise<T> {
  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? null : JSON.stringify(body),
  })
  const payload: unknown = await response.json().catch(() => undefined)
  if (!response.ok) {
    const problem = ProblemSchema.safeParse(payload)
    const detail = problem.success ? problem.data.detail : undefined
    throw new HarnessError(detail ?? `요청 실패: HTTP ${response.status}`, response.status, problem.success ? problem.data.code : undefined)
  }
  const parsed = schema.safeParse(payload)
  if (!parsed.success) {
    throw new HarnessError(`Harness 응답 형식 오류: ${url}`, response.status, 'INVALID_RESPONSE')
  }
  return parsed.data
}

const HarnessInfoSchema = z
  .object({
    profile: z.enum(['mock', 'local-ai', 'gpu']),
    egressPolicy: z.enum(['local-only', 'allowlist', 'public']),
    composeStrategy: z.enum(['baseline', 'fallback_only', 'dynamic', 'adaptive']),
    a2uiService: z.object({
      llm: z.object({ provider: z.string().nullish(), model: z.string().nullish() }).nullish(),
    }).nullish(),
    sentrysearchService: z.object({
      model: z.string().nullish(),
      indexManifest: z.object({ chunksByVideo: z.record(z.number().int().nonnegative()).optional() }).nullish(),
    }).optional(),
  })
  .passthrough()

export type HarnessInfo = z.infer<typeof HarnessInfoSchema>

/** 실행환경 정보 (GET /api/info). 단계별 모델과 화면 구성 방식도 포함한다. */
export async function getHarnessInfo(): Promise<HarnessInfo> {
  const response = await fetch('/api/info')
  const parsed = HarnessInfoSchema.safeParse(await response.json().catch(() => undefined))
  if (!response.ok || !parsed.success) {
    throw new HarnessError('실행환경 정보를 가져오지 못했습니다.', response.status, 'INVALID_RESPONSE')
  }
  return parsed.data
}

export async function createSession(): Promise<string> {
  return (await postJson('/api/sessions', undefined, SessionCreatedSchema)).sessionId
}

export async function startGeneration(
  sessionId: string,
  text: string,
  rendererCapabilities: JsonObject,
  scenarios?: GenerationScenarios,
  videoIds?: string[],
): Promise<string> {
  const body = { sessionId, text, rendererCapabilities, videoIds, ...(scenarios ? { scenarios } : {}) }
  return (await postJson('/api/generations', body, GenerationAcceptedSchema)).generationId
}

export async function cancelGeneration(generationId: string): Promise<void> {
  const response = await fetch(`/api/generations/${encodeURIComponent(generationId)}/cancel`, { method: 'POST' })
  if (!response.ok && response.status !== 409) {
    throw new HarnessError(`취소 실패: HTTP ${response.status}`, response.status)
  }
}

export type RendererActionInput = {
  name: string
  surfaceId: string
  sourceComponentId: string
  timestamp: string
  context: JsonObject
}

/** A2UI action을 Harness로 전달한다. 새 Generation이 시작되면 그 id를 돌려준다. */
export async function submitAction(sessionId: string, action: RendererActionInput, videoIds?: string[]): Promise<string | null> {
  const body = { sessionId, surfaceId: action.surfaceId, action, videoIds }
  return (await postJson('/api/actions', body, ActionAcceptedSchema)).generationId
}

const MATCH_REF = /^mr_[0-9a-f]{32}$/

const MediaSourcesSchema = z
  .object({
    durationSec: z.number().positive(),
    visualEvidence: z.object({
      referenceTitle: z.string(), width: z.number().positive(), height: z.number().positive(),
      fps: z.number().positive(), firstFrame: z.number().int().nonnegative(), peakFrame: z.number().int().nonnegative(),
      counts: z.array(z.number().int().min(0).max(1520)).min(1),
      cells: z.array(z.number().int().min(0).max(1519)),
    }).nullish(),
    gyro: z.object({ startSec: z.number(), endSec: z.number(), rotation: z.number(), jitter: z.number() }).nullish(),
    flight: z.array(z.object({ second: z.number(), altitude: z.number(), vehicleAvailable: z.boolean() })).min(2).nullish(),
    sources: z.array(z.object({ url: z.string(), type: z.string().startsWith('video/') }).strict()).min(1),
  })
  .strict()

export type MediaSources = z.infer<typeof MediaSourcesSchema>

/**
 * matchRef → 재생 후보 목록 (ADR-009). 브라우저가 순서대로 시도한다.
 * 형식이 맞지 않는 참조는 요청하지 않고, 후보 URL은 같은 matchRef의 Harness 경로만 받아들인다.
 */
export async function getMediaSources(matchRef: string): Promise<MediaSources> {
  if (!MATCH_REF.test(matchRef)) {
    throw new HarnessError('잘못된 영상 참조입니다.', 0, 'INVALID_REFERENCE')
  }
  const url = `/api/media/${matchRef}/sources`
  const response = await fetch(url)
  if (!response.ok) {
    throw new HarnessError(`영상 정보를 가져오지 못했습니다: HTTP ${response.status}`, response.status)
  }
  const parsed = MediaSourcesSchema.safeParse(await response.json().catch(() => undefined))
  const prefix = `/api/media/${matchRef}/`
  if (!parsed.success || parsed.data.sources.some((s) => !(s.url.startsWith(prefix) && /^\d+$/.test(s.url.slice(prefix.length))))) {
    throw new HarnessError(`Harness 응답 형식 오류: ${url}`, response.status, 'INVALID_RESPONSE')
  }
  return parsed.data
}

// --- SSE (CONTRACTS §1.2) ---

const MessagesSchema = z.array(z.record(z.unknown()))

const ContractReport = z.object({
  dynamic: z.boolean().optional(),
  strategy: z.string().optional(),
  view: z.enum(['detail', 'grid', 'scores', 'empty']).optional(),
  rejected: z.array(z.enum(['chart', 'surface', 'results', 'playback', 'empty', 'references', 'refine'])),
}).strict()

export type TaskContractReport = z.infer<typeof ContractReport>

export const GenerationEventSchemas = {
  'generation.started': z.object({ generationId: z.string(), state: z.literal('accepted') }).strict(),
  'generation.state': z
    .object({ generationId: z.string(), elapsedMs: z.number().nonnegative().optional(), state: z.enum(['planning', 'searching', 'composing']), detail: z.string().optional(), previousOutput: z.record(z.unknown()).optional() })
    .strict(),
  'a2ui.messages': z.object({ generationId: z.string(), surfaceId: z.string(), messages: MessagesSchema }).strict(),
  'generation.completed': z
    .object({
      generationId: z.string(),
      elapsedMs: z.number().nonnegative().optional(),
      summary: z.object({
        resultCount: z.number().int(),
        fallbackUsed: z.boolean(),
        taskContract: ContractReport.optional(),
      }).strict(),
    })
    .strict(),
  'generation.failed': z.object({ generationId: z.string(), elapsedMs: z.number().nonnegative().optional(), code: z.string(), message: z.string() }).strict(),
  'generation.cancelled': z.object({ generationId: z.string(), elapsedMs: z.number().nonnegative().optional() }).strict(),
} as const

export type GenerationEventType = keyof typeof GenerationEventSchemas

export type GenerationEvent = {
  [K in GenerationEventType]: { type: K; seq: number; data: z.infer<(typeof GenerationEventSchemas)[K]> }
}[GenerationEventType]

const TERMINAL: ReadonlySet<GenerationEventType> = new Set(['generation.completed', 'generation.failed', 'generation.cancelled'])

export function isTerminal(type: GenerationEventType): boolean {
  return TERMINAL.has(type)
}

/** SSE 한 건을 검증한다. 형식이 틀리면 Error (임의 보정 금지). */
export function parseGenerationEvent(type: string, lastEventId: string, rawData: string, generationId: string): GenerationEvent {
  if (!(type in GenerationEventSchemas)) {
    throw new Error(`알 수 없는 이벤트: ${type}`)
  }
  const eventType = type as GenerationEventType
  const separator = lastEventId.lastIndexOf(':')
  const seq = Number(lastEventId.slice(separator + 1))
  if (separator <= 0 || lastEventId.slice(0, separator) !== generationId || !Number.isInteger(seq) || seq < 1) {
    throw new Error(`이벤트 id 형식 오류: ${lastEventId}`)
  }
  const data = GenerationEventSchemas[eventType].parse(JSON.parse(rawData))
  if (data.generationId !== generationId) {
    throw new Error('다른 Generation의 이벤트다.')
  }
  return { type: eventType, seq, data } as GenerationEvent
}

export type GenerationStreamHandlers = {
  onEvent: (event: GenerationEvent) => void
  onProtocolError: (error: Error) => void
}

/**
 * Generation 이벤트 구독. 연결이 끊기면 EventSource가 Last-Event-ID로 재연결하고 Harness가 이후 이벤트를 재전송한다.
 * seq 중복은 무시하고, 종료 이벤트를 받으면 연결을 닫는다.
 */
export function subscribeGeneration(generationId: string, handlers: GenerationStreamHandlers): () => void {
  const source = new EventSource(`/api/generations/${encodeURIComponent(generationId)}/events`)
  let lastSeq = 0
  const listener = (raw: Event) => {
    const message = raw as MessageEvent<string>
    try {
      const event = parseGenerationEvent(message.type, message.lastEventId, message.data, generationId)
      if (event.seq <= lastSeq) {
        return
      }
      lastSeq = event.seq
      handlers.onEvent(event)
      if (isTerminal(event.type)) {
        source.close()
      }
    } catch (error) {
      source.close()
      handlers.onProtocolError(error instanceof Error ? error : new Error(String(error)))
    }
  }
  for (const type of Object.keys(GenerationEventSchemas)) {
    source.addEventListener(type, listener)
  }
  return () => source.close()
}

export function thumbnailUrl(matchRef: string) {
  return MATCH_REF.test(matchRef) ? `/api/media/${matchRef}/thumbnail` : undefined
}

const LibraryVideo = z.object({
  hasGyroData: z.boolean().optional(),
  flightSourceFormat: z.string().nullish(),
  hasFlightData: z.boolean().optional(),
  hasMotionData: z.boolean().optional(),
  id: z.string().regex(/^[0-9a-f]{16}$/),
  title: z.string().min(1),
  durationSec: z.number().positive(),
}).strict()

export async function getLibrary(signal: AbortSignal) {
  const response = await fetch('/api/library', { signal })
  if (!response.ok) throw new HarnessError('영상 목록을 가져오지 못했습니다.', response.status)
  return z.array(LibraryVideo).parse(await response.json()).map((item) => ({
    ...item, preview: `/api/library/${item.id}/preview`,
  }))
}
