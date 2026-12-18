// 검색 흐름 조립: Harness API(src/api)와 A2UI 렌더러(src/a2ui)를 잇는다.
import { useCallback, useEffect, useRef, useState } from 'react'
import { ActionRelay } from './actionRelay'
import { type A2uiAction, type A2uiProcessor, applyMessages, createA2uiProcessor, rendererCapabilities } from '../a2ui/session'
import {
  type TaskContractReport,
  type GenerationEvent,
  type GenerationScenarios,
  HarnessError,
  cancelGeneration,
  createSession,
  getMediaSources,
  startGeneration,
  submitAction,
  subscribeGeneration,
} from '../api/harnessClient'

export type SearchStatus =
  | { kind: 'idle' }
  | { kind: 'running'; state: string }
  | { kind: 'completed'; resultCount: number; fallbackUsed: boolean; taskContract?: TaskContractReport }
  | { kind: 'failed'; code: string; message: string }
  | { kind: 'cancelled' }

export type Timing = Partial<Record<'planning' | 'searching' | 'composing' | 'done', number>>

export type StepOutputs = Partial<Record<keyof Timing, unknown>>

export type SearchSession = {
  outputs: StepOutputs
  timing: Timing
  processor: A2uiProcessor
  status: SearchStatus
  generationId: string | null
  surfaceIds: readonly string[]
  rendererErrors: readonly string[]
  search: (text: string) => Promise<void>
  cancel: () => Promise<void>
}

function describeError(error: unknown): { code: string; message: string } {
  if (error instanceof HarnessError) {
    return { code: error.code ?? `HTTP_${error.status}`, message: error.message }
  }
  return { code: 'CLIENT_ERROR', message: error instanceof Error ? error.message : String(error) }
}

export function useSearchSession(scenarios?: GenerationScenarios, videoIds?: string[]): SearchSession {
  const sessionRef = useRef<Promise<string> | null>(null)
  const closeRef = useRef<(() => void) | null>(null)
  // processor는 한 번만 만든다. action 처리기는 최신 콜백으로 교체할 수 있도록 dispatcher를 거친다.
  const [relay] = useState(() => new ActionRelay<A2uiAction>())
  const [processor] = useState(() => createA2uiProcessor({ loadMedia: getMediaSources }, (action) => relay.dispatch(action)))
  const [outputs, setOutputs] = useState<StepOutputs>({})
  const [timing, setTiming] = useState<Timing>({})
  const [status, setStatus] = useState<SearchStatus>({ kind: 'idle' })
  const [generationId, setGenerationId] = useState<string | null>(null)
  const [surfaceIds, setSurfaceIds] = useState<string[]>([])
  const [rendererErrors, setRendererErrors] = useState<string[]>([])

  const ensureSession = useCallback(() => {
    sessionRef.current ??= createSession()
    return sessionRef.current
  }, [])

  const onEvent = useCallback(
    (event: GenerationEvent) => {
      if (event.type !== 'a2ui.messages' && event.type !== 'generation.started') {
        const { elapsedMs } = event.data
        const key = event.type === 'generation.state' ? event.data.state : 'done'
        if (elapsedMs !== undefined) setTiming((prev) => ({ ...prev, [key]: elapsedMs }))
      }
      if (event.type === 'generation.state' && event.data.previousOutput) {
        const key = event.data.state === 'searching' ? 'planning' : 'searching'
        setOutputs(prev => ({ ...prev, [key]: event.data.previousOutput }))
      }
      switch (event.type) {
        case 'generation.started':
        case 'generation.state':
          setStatus({ kind: 'running', state: event.data.state })
          break
        case 'a2ui.messages': {
          if (event.data.surfaceId.startsWith('result-')) {
            const messages = structuredClone(event.data.messages)
            setOutputs(prev => ({ ...prev, composing: messages }))
          }
          const errors = applyMessages(processor, event.data.messages)
          if (errors.length > 0) {
            setRendererErrors((prev) => [...prev, ...errors])
          }
          const surfaceId = event.data.surfaceId
          setSurfaceIds((prev) => (prev.includes(surfaceId) ? prev : [...prev, surfaceId]))
          break
        }
        case 'generation.completed':
          setOutputs(prev => ({ ...prev, done: event.data.summary }))
          setStatus({ kind: 'completed', ...event.data.summary })
          break
        case 'generation.failed':
          setStatus({ kind: 'failed', code: event.data.code, message: event.data.message })
          break
        case 'generation.cancelled':
          setStatus({ kind: 'cancelled' })
          break
      }
    },
    [processor],
  )

  const follow = useCallback(
    (id: string) => {
      closeRef.current?.()
      setOutputs({})
      setTiming({})
      setGenerationId(id)
      setSurfaceIds([])
      setRendererErrors([])
      setStatus({ kind: 'running', state: 'accepted' })
      closeRef.current = subscribeGeneration(id, {
        onEvent,
        onProtocolError: (error) => setStatus({ kind: 'failed', code: 'PROTOCOL_ERROR', message: error.message }),
      })
    },
    [onEvent],
  )

  const search = useCallback(
    async (text: string) => {
      try {
        const session = await ensureSession()
        follow(await startGeneration(session, text, rendererCapabilities(processor), scenarios, videoIds))
      } catch (error) {
        setStatus({ kind: 'failed', ...describeError(error) })
      }
    },
    [ensureSession, follow, processor, scenarios, videoIds],
  )

  const cancel = useCallback(async () => {
    if (generationId) {
      await cancelGeneration(generationId).catch((error: unknown) => setStatus({ kind: 'failed', ...describeError(error) }))
    }
  }, [generationId])

  useEffect(() => {
    relay.setHandler((action) => {
      void (async () => {
        try {
          const session = await ensureSession()
          if (videoIds?.length === 0) return
          const next = await submitAction(session, {
            name: action.name,
            surfaceId: action.surfaceId,
            sourceComponentId: action.sourceComponentId,
            timestamp: action.timestamp,
            context: action.context,
          }, videoIds)
          if (next) {
            follow(next)
          }
        } catch (error) {
          setStatus({ kind: 'failed', ...describeError(error) })
        }
      })()
    })
  }, [relay, ensureSession, follow, videoIds])

  useEffect(() => () => closeRef.current?.(), [])

  return { processor, timing, outputs, status, generationId, surfaceIds, rendererErrors, search, cancel }
}
