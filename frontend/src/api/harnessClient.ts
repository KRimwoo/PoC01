// Harness API 클라이언트. 브라우저의 모든 네트워크 호출(fetch, EventSource)은 이 디렉터리에서만 한다
// (CLAUDE.md §2-1, tests/architecture/networkBoundary.test.ts 로 검증).

export type HarnessLiveStatus = { status: 'live' }

export async function getHarnessLive(signal?: AbortSignal): Promise<HarnessLiveStatus> {
  const response = await fetch('/health/live', { signal: signal ?? null })
  if (!response.ok) {
    throw new Error(`Harness 상태 확인 실패: HTTP ${response.status}`)
  }
  const body: unknown = await response.json()
  if (!isLiveStatus(body)) {
    throw new Error('Harness 상태 응답 형식 오류')
  }
  return body
}

// 외부 JSON은 런타임 검증한다 (CLAUDE.md §5). 단계 2에서 계약 스키마 기반 검증으로 교체한다.
function isLiveStatus(value: unknown): value is HarnessLiveStatus {
  return typeof value === 'object' && value !== null && (value as Record<string, unknown>)['status'] === 'live'
}
