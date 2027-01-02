import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../src/App'

afterEach(() => vi.unstubAllGlobals())
const response = (body: unknown) => new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } })

describe('historical analytics', () => {
  it('shows empty observations without invented values', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      const path = new URL(url).pathname
      if (path.endsWith('/demo/pklot-sunny-reference')) return response({
        label: 'PKLot historical demo reference', source_site: 'PUCPR', weather: 'Sunny',
        capture_date: '2012-09-11', frame_count: 10, average_available_per_frame: 25.6,
        average_occupied_per_frame: 73.6, average_unknown_per_frame: 0.8,
        frames: [{ frame_number: 7, source_capture_time: '2012-09-11 16:48:36', source_image: 'frame.jpg',
          total_spaces: 100, known_spaces: 99, available: 24, occupied: 75, unknown: 1 }],
        latest_reference: {}, recommendation_status: 'historical_reference_only', recommendation_note: 'Historical only.',
      })
      if (path.endsWith('/analytics/overview')) return response({ facilities: [{
        facility_id: 1, facility_name: 'Test garage', capacity: null, source: null,
        observation_count: 0, latest: null, daily: [], weekly: [], peak: null,
      }] })
      if (path.endsWith('/history')) return response({ points: [] })
      return response({ status: 'healthy' })
    }))
    render(<MemoryRouter initialEntries={['/analytics']}><App /></MemoryRouter>)
    await screen.findByText(/No valid observations in this date range/)
    await screen.findByText('No occupancy observations')
    expect(screen.getByText('Test garage', { selector: 'option' })).toBeInTheDocument()
    expect(await screen.findByText('Demo analytics · verified PKLot reference')).toBeInTheDocument()
    expect(screen.getByText('Avg. available / frame').nextElementSibling).toHaveTextContent('25.6')
  })
  it('shows insufficient forecast data and evaluation separately', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      const path = new URL(url).pathname
      if (path.endsWith('/facilities')) return response({ items: [{ id: 1, name: 'Test garage' }], total: 1 })
      if (path.endsWith('/evaluation')) return response({ split: 'Chronological', minimum_pairs: 5,
        horizons: [30, 60, 120].map(horizon_minutes => ({ horizon_minutes, samples: 0,
          status: 'insufficient_data', moving_average: null, persistence: null })) })
      if (path.endsWith('/predictions/facilities/1')) return response({ status: 'insufficient_data',
        methodology: 'Moving average', quality: { samples: 0, days: 0, reasons: ['Need more observations.'] },
        predictions: [], history: [] })
      return response({ status: 'healthy' })
    }))
    render(<MemoryRouter initialEntries={['/demand-prediction']}><App /></MemoryRouter>)
    await screen.findByText('Insufficient data')
    await screen.findByText('Need more observations.')
    await waitFor(() => expect(screen.getAllByText('Insufficient evaluation data')).toHaveLength(3))
  })
})
