import { apiUrl } from './api'
import type { Page } from '../types/camera'

export interface Recording {
  id: string
  facility_id: number
  camera_id: number | null
  filename: string
  size_bytes: number
  fps: number
  frame_count: number
  width: number
  height: number
  status: 'uploaded' | 'queued' | 'running' | 'completed' | 'error'
  error: string | null
  sampled_frames: number
  total_spaces: number | null
  available: number | null
  occupied: number | null
  uncertain: number | null
  occupancy_percentage: number | null
  created_at: string
  capture_started_at: string | null
}
export interface Space {
  space_id: string
  polygon: [number, number][]
  status: 'available' | 'occupied' | 'uncertain'
  detection_confidence: number
  occupancy_confidence: number | null
}
export interface Frame {
  frame_number: number
  video_time_seconds: number
  spaces: Space[]
}
export interface VehicleFrame {
  status: 'available' | 'unavailable' | 'not_recorded'
  count: number
  counts_by_class: { car: number; motorcycle: number; bus: number; truck: number }
  items: { track_id: number | null; vehicle_class: string; confidence: number; box: [number, number, number, number] }[]
}
export interface PKLotReference {
  available: boolean
  reason?: 'video_mismatch' | 'frame_mismatch'
  label?: string
  source_image?: string
  source_label_file?: string
  perceptual_hash_distance?: number
  mean_absolute_pixel_error_rgb?: number
  total_spaces?: number
  known_spaces?: number
  available_spaces?: number
  occupied_spaces?: number
  unknown_spaces?: number
}
export interface RecordingAnalysisFrame {
  frame_number: number
  video_time_seconds: number
  source: 'pklot_ground_truth_reference' | 'production_ai'
  total_spaces: number
  known_spaces: number
  available: number
  occupied: number
  unknown: number
  occupancy_percentage: number | null
}
export interface RecordingAnalysis {
  status: Recording['status']
  source: 'pklot_ground_truth_reference' | 'production_ai'
  source_label: string
  scope_note: string
  frame_count: number
  averages_per_frame: { total_spaces: number | null; known_spaces: number | null; available: number | null;
    occupied: number | null; unknown: number | null }
  recommendation: { status: string; frame_number: number | null; video_time_seconds: number | null;
    available: number | null; message: string }
  frames: RecordingAnalysisFrame[]
}
const base = '/api/v1/recordings'
async function call<T>(path: string, method = 'GET'): Promise<T> {
  const res = await fetch(apiUrl(base + path), { method, cache: 'no-store' })
  if (!res.ok) {
    const body = await res.json().catch(() => ({})) as { detail?: string }
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Recording request failed.')
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}
export const recordingApi = {
  list: async (): Promise<Recording[]> => {
    const rows: Recording[] = []
    while (true) {
      const page = await call<Page<Recording>>('?limit=100&offset=' + rows.length)
      rows.push(...page.items)
      if (!page.items.length || rows.length >= page.total) return rows
    }
  },
  detail: (id: string) => call<Recording>('/' + id),
  start: (id: string) => call<Recording>('/' + id + '/start', 'POST'),
  remove: (id: string) => call<void>('/' + id, 'DELETE'),
  frames: (id: string, offset = 0) => call<Page<Frame>>('/' + id + '/frames?limit=100&offset=' + offset),
  vehicles: (id: string, number: number) => call<VehicleFrame>('/' + id + '/frames/' + number + '/vehicles'),
  vehicleImage: (id: string, number: number) => apiUrl(base + '/' + id + '/frames/' + number + '/vehicles/image'),
  pklotReference: (id: string, number: number) => call<PKLotReference>('/' + id + '/frames/' + number + '/pklot-reference'),
  pklotReferenceImage: (id: string, number: number) => apiUrl(base + '/' + id + '/frames/' + number + '/pklot-reference/image'),
  analysis: (id: string) => call<RecordingAnalysis>('/' + id + '/analysis'),
  analysisReport: (id: string) => apiUrl(base + '/' + id + '/analysis-report'),
  image: (id: string, number: number) => apiUrl(base + '/' + id + '/frames/' + number + '/image'),
  source: (id: string) => apiUrl(base + '/' + id + '/source'),
  captureTime: async (id: string, capture_started_at: string, camera_id?: number): Promise<Recording> => {
    const res = await fetch(apiUrl(base + '/' + id + '/capture-time'), {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ capture_started_at, camera_id }),
    })
    if (!res.ok) throw new Error('Could not save capture time.')
    return res.json() as Promise<Recording>
  },
  upload: (file: File, facility: number, progress: (percent: number) => void, captureTime?: string, cameraId?: number): Promise<Recording> =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', apiUrl(base + '?facility_id=' + facility + '&filename=' + encodeURIComponent(file.name) +
        (captureTime ? '&capture_started_at=' + encodeURIComponent(captureTime) : '') +
        (cameraId ? '&camera_id=' + cameraId : '')))
      xhr.setRequestHeader('Content-Type', file.type.startsWith('video/') ? file.type : 'application/octet-stream')
      xhr.upload.onprogress = e => { if (e.lengthComputable) progress(Math.round(e.loaded / e.total * 100)) }
      xhr.onerror = () => reject(new Error('Cannot reach the SmartPark API.'))
      xhr.onload = () => {
        try {
          const body = JSON.parse(xhr.responseText) as Recording & { detail?: string }
          if (xhr.status < 200 || xhr.status >= 300) reject(new Error(body.detail || 'Upload failed.'))
          else resolve(body)
        } catch { reject(new Error('Invalid upload response.')) }
      }
      xhr.send(file)
    }),
}
