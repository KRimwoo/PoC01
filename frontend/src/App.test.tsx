import { render, screen } from '@testing-library/react'
import App from './App'

describe('App shell', () => {
  it('renders the fixed shell with search input and result region', () => {
    render(<App />)
    expect(screen.getByRole('heading', { name: '영상 검색·분석' })).toBeInTheDocument()
    expect(screen.getByRole('searchbox', { name: '검색어' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: '결과' })).toBeInTheDocument()
  })
})
