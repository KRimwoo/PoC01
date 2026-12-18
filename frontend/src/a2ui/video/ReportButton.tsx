export function ReportButton({ item }: { item: { rank: number; matchRef: string } }) {
  return (
    <button type="button" className="clip-report" aria-haspopup="dialog"
      aria-label={item.rank + '위 구간 보고서'} data-report-ref={item.matchRef}>
      <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" aria-hidden="true">
        <path d="M3 1.5h7l3 3v10H3zM5 7h6M5 10h5" />
      </svg>구간 보고서
    </button>
  )
}

