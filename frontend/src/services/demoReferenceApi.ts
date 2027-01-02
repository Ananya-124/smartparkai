import { apiUrl } from './api'

export interface PKLotDemoFrame {
  frame_number: number
  source_capture_time: string
  source_image: string
  total_spaces: number
  known_spaces: number
  available: number
  occupied: number
  unknown: number
}

export interface PKLotDemoSummary {
  label: string
  source_site: string
  weather: string
  capture_date: string
  frame_count: number
  average_available_per_frame: number
  average_occupied_per_frame: number
  average_unknown_per_frame: number
  frames: PKLotDemoFrame[]
  latest_reference: PKLotDemoFrame
  recommendation_status: 'historical_reference_only'
  recommendation_note: string
}

export async function getPKLotDemoSummary(signal?: AbortSignal): Promise<PKLotDemoSummary> {
  const response = await fetch(apiUrl('/api/v1/demo/pklot-sunny-reference'), { signal, cache: 'no-store' })
  if (!response.ok) throw new Error('PKLot demo reference is unavailable.')
  return response.json() as Promise<PKLotDemoSummary>
}
