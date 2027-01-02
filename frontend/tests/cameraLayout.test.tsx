import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { CameraLayoutPage } from '../src/pages/CameraLayoutPage'

const camera = { id: 7, facility_id: 2, name: 'Fixed camera', camera_type: 'fixed', stream_url: null,
  parking_capacity: 12, status: 'offline', created_at: '2025-01-01T00:00:00Z' }
const layout = (bays: unknown[] = []) => ({ layout_id: 'layout-7', camera_id: 7,
  reference_width: 100, reference_height: 80, active: false, has_reference_frame: true,
  created_at: '2025-01-01T00:00:00Z', updated_at: '2025-01-01T00:00:00Z', bays })

describe('camera parking layout editor', () => {
  it('uploads a reference frame, draws a bay and saves normalized layout geometry', async () => {
    const calls: Array<{ url: string; options?: RequestInit }> = []
    let saved: ReturnType<typeof layout> | null = null
    const fetchMock = vi.fn(async (input: string | URL | Request, options?: RequestInit) => {
      const url = String(input)
      calls.push({ url, options })
      if (url.endsWith('/api/v1/cameras?limit=100&offset=0')) return Response.json({ items: [camera], total: 1 })
      if (url.endsWith('/parking-layout') && options?.method === 'PUT') {
        const body = JSON.parse(String(options.body))
        saved = layout(body.bays)
        return Response.json(saved)
      }
      if (url.endsWith('/parking-layout/reference-frame') && options?.method === 'PUT') return Response.json(layout())
      if (url.includes('/parking-layout/reference-frame?')) return new Response(new Blob(['image'], { type: 'image/jpeg' }))
      if (url.endsWith('/parking-layout')) return new Response(JSON.stringify({ detail: 'missing' }), { status: 404 })
      return new Response(JSON.stringify({ detail: 'missing' }), { status: 404 })
    })
    vi.stubGlobal('fetch', fetchMock)
    vi.spyOn(SVGElement.prototype, 'getBoundingClientRect').mockReturnValue({
      x: 0, y: 0, left: 0, top: 0, right: 100, bottom: 80, width: 100, height: 80, toJSON: () => ({}),
    })
    render(<MemoryRouter initialEntries={['/cctv-cameras/7/parking-layout']}>
      <Routes><Route path="cctv-cameras/:cameraId/parking-layout" element={<CameraLayoutPage />} /></Routes>
    </MemoryRouter>)
    await screen.findByText(/Fixed camera/)
    fireEvent.change(screen.getByLabelText(/choose reference frame/i), {
      target: { files: [new File(['png'], 'frame.png', { type: 'image/png' })] },
    })
    const svg = await screen.findByLabelText('Parking bay polygon editor')
    fireEvent.click(svg, { clientX: 10, clientY: 10 })
    fireEvent.click(svg, { clientX: 45, clientY: 10 })
    fireEvent.click(svg, { clientX: 45, clientY: 40 })
    fireEvent.click(screen.getByRole('button', { name: /finish bay/i }))
    fireEvent.click(screen.getByRole('button', { name: /save layout/i }))
    await waitFor(() => expect(saved).not.toBeNull())
    expect((saved as ReturnType<typeof layout>).bays).toHaveLength(1)
    const saveCall = calls.find(call => call.url.endsWith('/parking-layout') && call.options?.method === 'PUT')
    expect(JSON.parse(String(saveCall?.options?.body))).toMatchObject({
      reference_width: 100, reference_height: 80, active: false,
    })
    expect((JSON.parse(String(saveCall?.options?.body)).bays[0].polygon as number[][])[2]).toEqual([0.45, 0.5])
  })
})
