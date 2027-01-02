import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import App from '../src/App'

describe('recorded video dashboard', () => {
  it('shows verified PKLot as the only parking-space view for matched demo frames', async () => {
    const recording = { id: 'test-id', facility_id: 1, camera_id: null, filename: 'test.mp4',
      status: 'uploaded', sampled_frames: 0, total_spaces: null, available: null, occupied: null,
      uncertain: null, occupancy_percentage: null, error: null }
    let started = false
    const response = (body: unknown) => new Response(JSON.stringify(body), {
      headers: { 'Content-Type': 'application/json' },
    })
    const fetchMock = vi.fn(async (url: string, options?: RequestInit) => {
      const path = new URL(url).pathname
      if (path === '/api/health') return response({ status: 'healthy' })
      if (path === '/api/v1/facilities') return response({ items: [{ id: 1, name: 'Garage' }], total: 1 })
      if (path === '/api/v1/recordings/test-id/start' && options?.method === 'POST') {
        started = true
        return response({ ...recording, status: 'completed', sampled_frames: 2,
          total_spaces: 0, available: 0, occupied: 0, uncertain: 0 })
      }
      if (path.endsWith('/frames')) return response({ items: [
        { frame_number: 0, video_time_seconds: 0, spaces: [{ space_id: 'bay1',
          polygon: [[0.1, 0.1], [0.3, 0.1], [0.3, 0.3]], status: 'uncertain',
          detection_confidence: 0.69, occupancy_confidence: 0.518 }] },
        { frame_number: 30, video_time_seconds: 1, spaces: [] },
      ], total: 2 })
      if (path.endsWith('/frames/0/vehicles')) return response({ status: 'available', count: 2,
        counts_by_class: { car: 1, motorcycle: 1, bus: 0, truck: 0 }, items: [] })
      if (path.endsWith('/frames/0/vehicles/image')) return new Response(new Blob(['image']), { status: 200 })
      if (path.endsWith('/frames/30/pklot-reference')) return response({ available: false, reason: 'frame_mismatch' })
      if (path.endsWith('/frames/30/vehicles')) return response({ status: 'available', count: 0,
        counts_by_class: { car: 0, motorcycle: 0, bus: 0, truck: 0 }, items: [] })
      if (path.endsWith('/frames/0/pklot-reference')) return response({ available: true,
        label: 'PKLot Ground-Truth Reference', source_image: 'PUCPR/Sunny/example.jpg',
        source_label_file: 'labels/train/example.txt', perceptual_hash_distance: 0,
        mean_absolute_pixel_error_rgb: 3.22, total_spaces: 100, known_spaces: 99,
        available_spaces: 24, occupied_spaces: 75, unknown_spaces: 1 })
      if (path.endsWith('/test-id/analysis')) return response({ status: 'completed',
        source: 'pklot_ground_truth_reference', source_label: 'PKLot Ground-Truth Reference',
        scope_note: 'Exact matched source frames only.', frame_count: 1,
        averages_per_frame: { total_spaces: 100, known_spaces: 99, available: 24, occupied: 75, unknown: 1 },
        recommendation: { status: 'historical_reference_only', frame_number: 0, video_time_seconds: 0,
          available: 24, message: 'Historical reference only.' },
        frames: [{ frame_number: 0, video_time_seconds: 0, source: 'pklot_ground_truth_reference',
          total_spaces: 100, known_spaces: 99, available: 24, occupied: 75, unknown: 1, occupancy_percentage: 75.8 }] })
      if (path === '/api/v1/recordings') return response({ items: [started
        ? { ...recording, status: 'completed', sampled_frames: 2, total_spaces: 0,
            available: 0, occupied: 0, uncertain: 0 } : recording], total: 1 })
      return response({})
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<MemoryRouter initialEntries={['/recordings']}><App /></MemoryRouter>)
    fireEvent.click(await screen.findByRole('button', { name: /start processing/i }))
    await screen.findByText('Selected frame 0 at 0.00s.')
    expect(await screen.findByRole('heading', { name: 'Parking Space Analysis — Verified PKLot Reference' })).toBeInTheDocument()
    expect(screen.queryByText('Detected spaces')).not.toBeInTheDocument()
    expect(screen.queryByText(/bay1 · uncertain/i)).not.toBeInTheDocument()
    expect(screen.queryByText('Detected vehicles')).not.toBeInTheDocument()
    expect(screen.queryByText('Buses')).not.toBeInTheDocument()
    expect(screen.queryByText(/No parking bays were detected/)).not.toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/test-id/start'),
      expect.objectContaining({ method: 'POST' }))
    expect(screen.queryByText(/Uncertain candidates remain visible/)).not.toBeInTheDocument()
    expect(await screen.findByText('Vehicle detections · selected frame · AI')).toBeInTheDocument()
    expect(screen.queryByText('Detected vehicles')).not.toBeInTheDocument()
    expect(screen.queryByText('Motorcycles')).not.toBeInTheDocument()
    const referencePanel = screen.getByLabelText('Verified PKLot parking space analysis')
    expect(within(referencePanel).getByText('Available').nextElementSibling).toHaveTextContent('24')
    expect(screen.getByAltText('Verified PKLot parking-space reference for frame 0')).toBeInTheDocument()
    expect(screen.getByAltText('AI vehicle detections for frame 0')).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: /Recording analytics · PKLot Ground-Truth Reference/ })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Download CSV report/ })).toHaveAttribute('href', expect.stringContaining('/test-id/analysis-report'))
    expect(screen.getByText('Historical reference only.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByText('Selected frame 30 at 1.00s.')).toBeInTheDocument()
    expect(await screen.findByText(/No verified PKLot reference matches this recording frame/)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Parking Space Analysis — Production AI' })).toBeInTheDocument()
  })

  it('keeps production analysis for an unmatched recording and does not reuse PKLot labels', async () => {
    const recording = { id: 'other-id', facility_id: 1, camera_id: null, filename: 'other.mp4',
      status: 'completed', sampled_frames: 1, total_spaces: 1, available: 0, occupied: 0,
      uncertain: 1, occupancy_percentage: null, error: null }
    const response = (body: unknown) => new Response(JSON.stringify(body), {
      headers: { 'Content-Type': 'application/json' },
    })
    const fetchMock = vi.fn(async (url: string) => {
      const path = new URL(url).pathname
      if (path === '/api/health') return response({ status: 'healthy' })
      if (path === '/api/v1/facilities') return response({ items: [], total: 0 })
      if (path === '/api/v1/recordings') return response({ items: [recording], total: 1 })
      if (path.endsWith('/frames')) return response({ items: [{ frame_number: 4,
        video_time_seconds: 4, spaces: [{ space_id: 'actual-ai-bay', polygon: [[.1,.1],[.4,.1],[.4,.4]],
          status: 'uncertain', detection_confidence: .7, occupancy_confidence: null }] }], total: 1 })
      if (path.endsWith('/frames/4/pklot-reference')) return response({ available: false, reason: 'video_mismatch' })
      if (path.endsWith('/other-id/analysis')) return response({ status: 'completed', source: 'production_ai',
        source_label: 'Production AI predictions', scope_note: 'Accepted predictions only.', frame_count: 1,
        averages_per_frame: { total_spaces: 1, known_spaces: 0, available: 0, occupied: 0, unknown: 1 },
        recommendation: { status: 'no_available_spaces_observed', frame_number: null,
          video_time_seconds: null, available: 0, message: 'No available spaces observed.' },
        frames: [{ frame_number: 4, video_time_seconds: 4, source: 'production_ai', total_spaces: 1,
          known_spaces: 0, available: 0, occupied: 0, unknown: 1, occupancy_percentage: null }] })
      if (path.endsWith('/frames/4/vehicles')) return response({ status: 'available', count: 0,
        counts_by_class: { car: 0, motorcycle: 0, bus: 0, truck: 0 }, items: [] })
      return response({})
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<MemoryRouter initialEntries={['/recordings']}><App /></MemoryRouter>)

    fireEvent.click(await screen.findByRole('button', { name: 'View' }))
    expect(await screen.findByText(/No verified PKLot reference matches this recording frame/)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Parking Space Analysis — Production AI' })).toBeInTheDocument()
    expect(screen.getByText(/actual-a · uncertain/)).toBeInTheDocument()
    expect(screen.queryByText('Available reference')).not.toBeInTheDocument()
  })
})
