import { render, screen } from '@testing-library/react'
import { ScreenChecks } from './ScreenChecks'

const completed = { kind: 'completed', resultCount: 2, fallbackUsed: true } as const

it('does not claim validation for baseline or historical responses', () => {
  const { container } = render(<ScreenChecks status={completed} />)
  expect(container).toBeEmptyDOMElement()
})

it('shows the reason for replacement and the verified final screen', () => {
  render(<ScreenChecks status={{ ...completed, taskContract: { rejected: ['playback'] } }} />)
  screen.getByText('기본 화면으로 교체 후 검증 통과').click()
  expect(screen.getByText(/처음 만든 화면.*플레이어/)).toBeVisible()
  expect(screen.getByText('영상 제목·순위·구간·점수 일치')).toBeVisible()
})

it('only shows applicable checks for empty results', () => {
  render(<ScreenChecks status={{ ...completed, resultCount: 0, taskContract: { rejected: [] } }} />)
  screen.getByText('화면 검증 통과').click()
  expect(screen.getByText(/결과 없음 안내/)).toBeVisible()
  expect(screen.queryByText(/플레이어/)).toBeNull()
})
