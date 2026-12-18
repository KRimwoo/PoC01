import type { SearchStatus } from './useSearchSession'

const labels = {
  chart: '점수 차트와 선택 구간 연결',
  surface: '화면 구성 요소 연결',
  results: '영상 제목·순위·구간·점수 일치',
  playback: '목록과 플레이어 연결 및 첫 구간 설정',
  references: '이번 검색에서 발급한 영상 참조만 사용',
  empty: '결과 없음 안내 및 빈 목록 처리',
  refine: '검색어 수정과 재검색 버튼 연결',
}

export function ScreenChecks({ status }: { status: SearchStatus }) {
  if (status.kind !== 'completed' || !status.taskContract) return null

  const { rejected } = status.taskContract
  const checks = status.resultCount
    ? [labels.results, labels.references, status.taskContract.view === 'grid' ? '카드와 확대 재생 구간 연결' : labels.playback, labels.refine]
    : [labels.empty, labels.refine]

  return (
    <details className="checks">
      <summary>{rejected.length ? '기본 화면으로 교체 후 검증 통과' : '화면 검증 통과'}</summary>
      {rejected.length > 0 && <p>처음 만든 화면에서 확인된 문제 항목은 {rejected.map(key => labels[key]).join(', ')}입니다.</p>}
      <ul>
        {[labels.surface, ...checks].map((label) => <li key={label}>{label}</li>)}
      </ul>
      <small>화면 구성과 검색 데이터의 일치 여부를 검사했어요. 검색 정확도와 실제 재생 여부는 평가하지 않아요.</small>
    </details>
  )
}
