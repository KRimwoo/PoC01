import { fireEvent, render, screen } from '@testing-library/react'
import { FlightTrace } from './FlightTrace'

const samples = [
  { second: 50, altitude: 350, vehicleAvailable: true },
  { second: 55, altitude: 380, vehicleAvailable: true },
  { second: 60, altitude: 410, vehicleAvailable: false },
]

it('synchronizes by elapsed time and marks only the unavailable portion', () => {
  const video = { current: document.createElement('video') }
  const seek = vi.fn()
  render(<FlightTrace samples={samples} video={video} seek={seek} />)
  fireEvent.change(screen.getByRole('slider'), { target: { value: '55' } })
  expect(seek).toHaveBeenCalledWith(55)
  video.current.currentTime = 55
  fireEvent.timeUpdate(video.current)
  expect(screen.getByText('고도 380.0 m')).toBeVisible()
  expect(screen.queryByText(/차량 기록이 없어요/)).toBeNull()
  video.current.currentTime = 60
  fireEvent.timeUpdate(video.current)
  expect(screen.getByText(/차량 기록이 없어요/)).toBeVisible()
})

it('omits the graph for a constant observation', () => {
  const video = { current: document.createElement('video') }
  render(<FlightTrace samples={samples.map(p => ({ ...p, altitude: 150 }))} video={video} seek={vi.fn()} />)
  expect(screen.getByText('고도 150.0 m')).toBeVisible()
  expect(screen.queryByRole('slider')).toBeNull()
})
