import type { SearchStatus } from './useSearchSession'

const STATE_LABELS: Record<string, string> = {
  accepted: '요청 접수',
  planning: '요청 분석 중',
  searching: '영상 검색 중',
  composing: '결과 화면 구성 중',
}

export function statusText(status: SearchStatus): string {
  switch (status.kind) {
    case 'idle':
      return '검색어를 입력하세요.'
    case 'running':
      return STATE_LABELS[status.state] ?? status.state
    case 'completed':
      return `완료: 결과 ${status.resultCount}건${status.fallbackUsed ? ' (기본 화면으로 표시)' : ''}`
    case 'failed':
      return `실패: ${status.message}`
    case 'cancelled':
      return '취소되었습니다.'
  }
}
