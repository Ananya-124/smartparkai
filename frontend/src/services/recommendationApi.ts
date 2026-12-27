import { apiUrl } from './api'
import type { Prediction } from './analyticsApi'

export interface Preferences {
  vehicle_type?: string
  preferred_facility_id?: number
  accessibility_required: boolean
  parking_category?: string
}
export interface Recommendation {
  facility_id: number
  name: string
  address: string
  description: string | null
  access_type: 'unknown' | 'public' | 'permit_required' | 'private'
  accessible: boolean | null
  parking_category: string | null
  capacity: number | null
  availability: 'confirmed' | 'estimated' | 'unknown'
  recommended: boolean
  confirmed_available: number | null
  compatible_available: number | null
  confirmed_occupied: number | null
  estimated_available: number | null
  estimated_occupied: number | null
  uncertain: number | null
  unknown_spaces: number | null
  occupancy_percentage: number | null
  last_updated: string | null
  reasons: string[]
  forecasts: Prediction[]
  forecast_note: string | null
}
export interface RecommendationResponse {
  items: Recommendation[]
  freshness_minutes: number
  ranking: string
}
export async function evaluateRecommendations(preferences: Preferences, signal?: AbortSignal) {
  const response = await fetch(apiUrl('/api/v1/recommendations/evaluate'), {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(preferences), signal, cache: 'no-store',
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as { detail?: string }
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Recommendations are unavailable.')
  }
  return response.json() as Promise<RecommendationResponse>
}
