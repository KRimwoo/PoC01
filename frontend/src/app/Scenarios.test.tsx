import { fireEvent, render, screen } from '@testing-library/react'
import { SearchInput } from './Scenarios'

const props = { text: '', onChange: vi.fn(), onSearch: vi.fn(), enabled: true, hasMotionData: false, hasFlightData: false }

it('shows available examples only on focus, filters, then submits a clicked example once', () => {
  const onSearch = vi.fn()
  render(<SearchInput {...props} onSearch={onSearch} />)
  const input = screen.getByRole('searchbox')
  expect(screen.queryByText('이렇게 물어보세요')).toBeNull()
  fireEvent.focus(input)
  expect(screen.getByText('이렇게 물어보세요')).toBeVisible()
  expect(screen.queryByText(/평소와 다른/)).toBeNull()
  expect(screen.queryByText('비행 기록')).toBeNull()
  fireEvent.change(input, { target: { value: '해안선' } })
  expect(screen.queryByText('차량 검색')).toBeNull()
  fireEvent.click(screen.getByText('점수 비교'))
  expect(onSearch).toHaveBeenCalledExactlyOnceWith('해안선이 보이는 구간의 검색 점수를 비교해 줘')
  expect(screen.queryByText('이렇게 물어보세요')).toBeNull()
})

it('supports keyboard navigation, escape and leaving the search area', () => {
  render(<SearchInput {...props} hasFlightData />)
  const input = screen.getByRole('searchbox')
  fireEvent.focus(input)
  expect(screen.getByText('기록 누락')).toBeVisible()
  fireEvent.keyDown(input, { key: 'ArrowDown' })
  const first = screen.getByRole('button', { name: /픽셀 깨진구간/ })
  expect(first).toHaveFocus()
  fireEvent.keyDown(first, { key: 'Escape' })
  expect(input).toHaveFocus()
  expect(screen.queryByText('이렇게 물어보세요')).toBeNull()
  fireEvent.click(input)
  expect(screen.getByText('지붕 파손')).toBeVisible()
  fireEvent.blur(input)
  expect(screen.queryByText('지붕 파손')).toBeNull()
})

it('keeps suggestions hidden when disabled', () => {
  render(<SearchInput {...props} enabled={false} />)
  fireEvent.focus(screen.getByRole('searchbox'))
  expect(screen.queryByText('이렇게 물어보세요')).toBeNull()
})

it('suggests concrete visual and data anomalies for 이상현상', () => {
  render(<SearchInput {...props} hasFlightData />)
  const input = screen.getByRole('searchbox')
  fireEvent.focus(input)
  fireEvent.change(input, { target: { value: '이상현상' } })
  for (const label of ['지붕 파손', '잔해 적치', '기상 현상', '기록 누락']) {
    expect(screen.getByText(label)).toBeVisible()
  }
  expect(screen.queryByText('차량 검색')).toBeNull()
})

it('submits a short pixel query without a video name or comparison mode', () => {
  const onSearch = vi.fn()
  render(<SearchInput {...props} onSearch={onSearch} />)
  fireEvent.focus(screen.getByRole('searchbox'))
  expect(screen.queryByText(/레이싱/)).toBeNull()
  fireEvent.click(screen.getByText('픽셀 깨진구간 찾아줘'))
  expect(onSearch).toHaveBeenCalledExactlyOnceWith('픽셀 깨진구간 찾아줘')
})
