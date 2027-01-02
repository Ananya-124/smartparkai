import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Film, Upload } from 'lucide-react'
import { cameraApi, errorMessage } from '../services/cameraApi'
import { recordingApi, type Frame, type PKLotReference, type Recording, type VehicleFrame } from '../services/recordingApi'
import type { Camera, Facility } from '../types/camera'
import { RecordingDiagnostics } from '../components/RecordingDiagnostics'
import { RecordingInsights } from '../components/RecordingInsights'

const active = (r: Recording) => r.status === 'queued' || r.status === 'running'

export function RecordingsPage() {
  const [searchParams] = useSearchParams()
  const deepLinkApplied = useRef('')
  const requestedRecording = searchParams.get('recording')
  const requestedFrame = searchParams.get('frame')
  const [facilities, setFacilities] = useState<Facility[]>([])
  const [facility, setFacility] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [captureTime, setCaptureTime] = useState('')
  const [editCapture, setEditCapture] = useState('')
  const [cameras, setCameras] = useState<Camera[]>([])
  const [cameraId, setCameraId] = useState('')
  const [editCamera, setEditCamera] = useState('')
  const [preview, setPreview] = useState('')
  const [progress, setProgress] = useState<number | null>(null)
  const [rows, setRows] = useState<Recording[]>([])
  const [selected, setSelected] = useState('')
  const [frames, setFrames] = useState<Frame[]>([])
  const [frameIndex, setFrameIndex] = useState(0)
  const [frameOffset, setFrameOffset] = useState(0)
  const [frameTotal, setFrameTotal] = useState(0)
  const [vehicleFrame, setVehicleFrame] = useState<VehicleFrame | null>(null)
  const [pklotReference, setPklotReference] = useState<PKLotReference | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [addingFacility, setAddingFacility] = useState(false)
  const [facilityName, setFacilityName] = useState('')
  const [facilityAddress, setFacilityAddress] = useState('')
  const current = rows.find(r => r.id === selected)

  useEffect(() => {
    if (requestedRecording && selected !== requestedRecording && rows.some(row => row.id === requestedRecording)) {
      choose(requestedRecording)
    }
  }, [requestedRecording, rows, selected])

  useEffect(() => {
    if (!requestedRecording || requestedFrame === null || selected !== requestedRecording || !frames.length) return
    const key = `${requestedRecording}:${requestedFrame}`
    if (deepLinkApplied.current === key) return
    const target = Number(requestedFrame)
    const index = frames.findIndex(item => item.frame_number === target)
    if (index >= 0) { setFrameIndex(index); deepLinkApplied.current = key }
  }, [requestedRecording, requestedFrame, selected, frames])

  useEffect(() => {
    let alive = true
    cameraApi.facilities().then(f => { if (alive) setFacilities(f) }).catch(e => { if (alive) setError(errorMessage(e)) })
    cameraApi.list().then(c => { if (alive) setCameras(c) }).catch(e => { if (alive) setError(errorMessage(e)) })
    return () => { alive = false }
  }, [])
  useEffect(() => {
    if (!file) { setPreview(''); return }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])
  useEffect(() => {
    let alive = true
    const refresh = () => recordingApi.list().then(items => { if (alive) setRows(items) })
      .catch(e => { if (alive) setError(errorMessage(e)) })
    void refresh()
    const timer = window.setInterval(refresh, 2500)
    return () => { alive = false; window.clearInterval(timer) }
  }, [])
  useEffect(() => {
    let alive = true
    if (!selected) { setFrames([]); return }
    const refresh = () => recordingApi.frames(selected, frameOffset).then(p => {
      if (alive) { setFrames(p.items); setFrameTotal(p.total) }
    }).catch(e => { if (alive) setError(errorMessage(e)) })
    void refresh()
    const timer = window.setInterval(refresh, 2500)
    return () => { alive = false; window.clearInterval(timer) }
  }, [selected, frameOffset])
  function choose(id: string) {
    setSelected(id); setFrameIndex(0); setFrameOffset(0); setFrames([]); setFrameTotal(0)
    setEditCapture(''); setEditCamera('')
  }
  async function upload() {
    if (!file || !facility) return
    setBusy(true); setError(''); setProgress(0)
    try {
      const row = await recordingApi.upload(file, Number(facility), setProgress,
        captureTime ? new Date(captureTime).toISOString() : undefined, cameraId ? Number(cameraId) : undefined)
      setRows(old => [row, ...old]); choose(row.id); setFile(null)
      setCaptureTime('')
    } catch (e) { setError(errorMessage(e)) }
    finally { setBusy(false); setProgress(null) }
  }
  async function start(id: string) {
    setBusy(true); setError('')
    try {
      const row = await recordingApi.start(id)
      setRows(old => old.map(r => r.id === id ? row : r)); choose(id)
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  async function remove(id: string) {
    if (!window.confirm('Delete this recording and its results?')) return
    setBusy(true); setError('')
    try {
      await recordingApi.remove(id)
      setRows(old => old.filter(r => r.id !== id))
      if (selected === id) choose('')
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  async function createFacility(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true); setError('')
    try {
      const row = await cameraApi.createFacility(facilityName.trim(), facilityAddress.trim())
      setFacilities(old => [...old, row]); setFacility(String(row.id))
      setCameraId('')
      setAddingFacility(false); setFacilityName(''); setFacilityAddress('')
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  async function saveCapture(id: string) {
    if (!editCapture) return
    setBusy(true); setError('')
    try {
      const row = await recordingApi.captureTime(id, new Date(editCapture).toISOString(),
        editCamera ? Number(editCamera) : undefined)
      setRows(old => old.map(r => r.id === id ? row : r)); setEditCapture(''); setEditCamera('')
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  const frame = frames[frameIndex]
  const frameSpaces = frame?.spaces ?? []
  const frameSummary = frame ? {
    total: frameSpaces.length,
    available: frameSpaces.filter(space => space.status === 'available').length,
    occupied: frameSpaces.filter(space => space.status === 'occupied').length,
    uncertain: frameSpaces.filter(space => space.status === 'uncertain').length,
    percentage: frameSpaces.length
      ? 100 * frameSpaces.filter(space => space.status === 'occupied').length / frameSpaces.length
      : null,
  } : null
  useEffect(() => {
    let alive = true
    if (!selected || !frame) { setVehicleFrame(null); return () => { alive = false } }
    recordingApi.vehicles(selected, frame.frame_number)
      .then(result => { if (alive) setVehicleFrame(result) })
      .catch(() => { if (alive) setVehicleFrame({ status: 'unavailable', count: 0,
        counts_by_class: { car: 0, motorcycle: 0, bus: 0, truck: 0 }, items: [] }) })
    return () => { alive = false }
  }, [selected, frame?.frame_number])
  useEffect(() => {
    let alive = true
    if (!selected || !frame) { setPklotReference(null); return () => { alive = false } }
    recordingApi.pklotReference(selected, frame.frame_number)
      .then(result => { if (alive) setPklotReference(result) })
      .catch(() => { if (alive) setPklotReference({ available: false, reason: 'frame_mismatch' }) })
    return () => { alive = false }
  }, [selected, frame?.frame_number])
  return <>
    <div className="page-heading"><div className="eyebrow section-eyebrow">VIDEO OPERATIONS</div>
      <h1>Recorded CCTV analysis</h1><p>Upload a recording to identify parking bays and review estimated occupancy.</p></div>
    {error && <div className="notice error" role="alert">{error} <button className="text-button" onClick={() => setError('')}>Dismiss</button></div>}
    <section className="panel register-panel">
      <div className="panel-heading"><div className="panel-icon"><Upload size={21} /></div>
        <div><h2>Upload recording</h2><p>MP4, AVI or MOV</p></div></div>
      <div className="form-grid">
        <label>Parking facility<select value={facility} onChange={e => { setFacility(e.target.value); setCameraId('') }}>
          <option value="">Select a facility</option>{facilities.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
        </select></label>
        <label>Video file<input type="file" accept=".mp4,.avi,.mov" onChange={e => setFile(e.target.files?.[0] ?? null)} /></label>
        <label>Capture start time (optional, local time)<input type="datetime-local" value={captureTime}
          onChange={e => setCaptureTime(e.target.value)} /></label>
        <label>Source camera (optional)<select value={cameraId} onChange={e => setCameraId(e.target.value)}>
          <option value="">No camera linked</option>{cameras.filter(c => String(c.facility_id) === facility)
            .map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      </div>
      <p className="help-text">For historical forecasts, supply the real capture start and link the source camera.</p>
      <button className="text-button" onClick={() => setAddingFacility(!addingFacility)}>
        {addingFacility ? 'Cancel facility creation' : 'Add a facility'}
      </button>
      {addingFacility && <form className="form-grid" onSubmit={createFacility}>
        <label>Facility name<input required maxLength={160} value={facilityName} onChange={e => setFacilityName(e.target.value)} /></label>
        <label>Address<input required maxLength={500} value={facilityAddress} onChange={e => setFacilityAddress(e.target.value)} /></label>
        <button className="primary-button" disabled={busy}>Save facility</button>
      </form>}
      {preview && <video className="recording-video" src={preview} controls />}
      {progress !== null && <div role="status">Uploading {progress}% <progress value={progress} max={100} /></div>}
      <div className="button-row"><button className="primary-button" disabled={busy || !file || !facility} onClick={upload}>Upload video</button></div>
      {!facilities.length && <p className="help-text">A parking facility must exist before uploading.</p>}
    </section>
    <section className="panel register-panel">
      <div className="panel-heading"><div className="panel-icon"><Film size={21} /></div>
        <div><h2>Processing sessions</h2><p>Recent recorded videos</p></div></div>
      {!rows.length && <p className="help-text">No recordings uploaded yet.</p>}
      <div className="recording-list">{rows.map(r => <div className="recording-row" key={r.id}>
        <div><strong>{r.filename}</strong><p className="help-text">Facility #{r.facility_id} · {r.status} · {r.sampled_frames} sampled frames</p></div>
        <div className="button-row">
          <button className="secondary-button" onClick={() => choose(r.id)}>View</button>
          {r.status === 'uploaded' && <button className="primary-button" disabled={busy} onClick={() => start(r.id)}>Start processing</button>}
          {!active(r) && <button className="text-button" disabled={busy} onClick={() => remove(r.id)}>Delete</button>}
        </div>
      </div>)}</div>
    </section>
    {current && <section className="panel register-panel">
      <div className="panel-heading"><div><h2>Results · {current.filename}</h2><p>{current.status} · Selected frame summary</p></div></div>
      <p className="help-text">Capture time: {current.capture_started_at
        ? new Date(current.capture_started_at).toLocaleString() : 'Not provided. Required for historical analytics.'}</p>
      <div className="inline-form"><label>Set capture start (local time)<input type="datetime-local"
        value={editCapture} onChange={e => setEditCapture(e.target.value)} /></label>
        <label>Source camera<select value={editCamera} onChange={e => setEditCamera(e.target.value)}>
          <option value="">Keep current camera</option>{cameras.filter(c => c.facility_id === current.facility_id)
            .map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <button className="secondary-button" disabled={!editCapture || busy} onClick={() => saveCapture(current.id)}>Save capture time</button></div>
      {current.error && <div className="notice error" role="alert">{current.error}</div>}
      <video className="recording-video" src={recordingApi.source(current.id)} controls />
      <p className="help-text">{frame
        ? `Selected frame ${frame.frame_number} at ${frame.video_time_seconds.toFixed(2)}s.`
        : 'Results will appear when a sampled frame is available.'}</p>
      <RecordingInsights id={current.id} status={current.status} selectedFrame={frame?.frame_number}
        onSelectFrame={number => {
          const index = frames.findIndex(item => item.frame_number === number)
          if (index >= 0) setFrameIndex(index)
        }} />
      {pklotReference?.available && frame && <section className="pklot-reference" aria-label="Verified PKLot parking space analysis">
        <div className="panel-heading"><div><h2>Parking Space Analysis — Verified PKLot Reference</h2>
          <p>Original PKLot polygons and occupancy labels for this matched frame.</p></div></div>
        <p className="help-text">Source: {pklotReference.source_image} · pHash distance {pklotReference.perceptual_hash_distance}
          {' · '}pixel MAE {pklotReference.mean_absolute_pixel_error_rgb?.toFixed(2)}</p>
        <div className="metric-list">
          <div><span>Total spaces</span><strong>{pklotReference.total_spaces}</strong></div>
          <div><span>Known spaces</span><strong>{pklotReference.known_spaces}</strong></div>
          <div><span>Available</span><strong>{pklotReference.available_spaces}</strong></div>
          <div><span>Occupied</span><strong>{pklotReference.occupied_spaces}</strong></div>
          <div><span>Unknown</span><strong>{pklotReference.unknown_spaces}</strong></div>
        </div>
        <img className="recording-image" src={recordingApi.pklotReferenceImage(current.id, frame.frame_number)}
          alt={`Verified PKLot parking-space reference for frame ${frame.frame_number}`} />
        <p className="help-text">Green = available · red = occupied · yellow = unknown. This is ground-truth reference data, not a live AI prediction.</p>
      </section>}
      {pklotReference && !pklotReference.available && <>
        <div className="notice neutral">No verified PKLot reference matches this recording frame. The PKLot demo annotations are not applied.</div>
        <h2>Parking Space Analysis — Production AI</h2>
        <div className="metric-list">
          <div><span>Detected spaces</span><strong>{frameSummary?.total ?? '—'}</strong></div>
          <div><span>Available</span><strong>{frameSummary?.available ?? '—'}</strong></div>
          <div><span>Occupied</span><strong>{frameSummary?.occupied ?? '—'}</strong></div>
          <div><span>Uncertain</span><strong>{frameSummary?.uncertain ?? '—'}</strong></div>
          <div><span>Occupied / detected</span><strong>{frameSummary?.percentage == null ? '—' : frameSummary.percentage.toFixed(1) + '%'}</strong></div>
        </div>
        <p className="help-text">Counts describe production AI predictions for this selected frame. Uncertain candidates remain visible and are not counted as available.</p>
        {current.status === 'completed' && frame && frameSummary?.total === 0 &&
          <div className="notice neutral">No parking bays were detected by production AI in selected frame {frame.frame_number} at {frame.video_time_seconds.toFixed(2)}s.</div>}
        {frame && <img className="recording-image" src={recordingApi.image(current.id, frame.frame_number)} alt="Production AI parking-space predictions" />}
        {frame && <div className="recording-list">{frame.spaces.map(s => <div className="recording-row" key={s.space_id}>
          <span>{s.space_id.slice(0, 8)} · {s.status}</span>
          <span className="help-text">Detection {(s.detection_confidence * 100).toFixed(1)}% · Occupancy {s.occupancy_confidence == null ? '—' : (s.occupancy_confidence * 100).toFixed(1) + '%'}</span>
        </div>)}</div>}
      </>}
      {pklotReference === null && <p className="help-text" role="status">Checking for a verified PKLot source-frame match…</p>}
      <section className="vehicle-detections" aria-label="AI vehicle detections">
      <h3>Vehicle detections · selected frame · AI</h3>
      {vehicleFrame?.status === 'unavailable' && <p className="help-text">Vehicle detection is unavailable for this frame.</p>}
      {vehicleFrame?.status === 'not_recorded' && <p className="help-text">Vehicle results were not saved for this older recording.</p>}
      {vehicleFrame?.status === 'available' && <>
        <img className="recording-image" src={recordingApi.vehicleImage(current.id, frame?.frame_number ?? 0)}
          alt={`AI vehicle detections for frame ${frame?.frame_number ?? 0}`} />
        {!pklotReference?.available && <>
          <div className="metric-list">
            <div><span>Detected vehicles</span><strong>{vehicleFrame.count}</strong></div>
            <div><span>Cars</span><strong>{vehicleFrame.counts_by_class.car}</strong></div>
            <div><span>Motorcycles</span><strong>{vehicleFrame.counts_by_class.motorcycle}</strong></div>
            <div><span>Buses</span><strong>{vehicleFrame.counts_by_class.bus}</strong></div>
            <div><span>Trucks</span><strong>{vehicleFrame.counts_by_class.truck}</strong></div>
          </div>
          <p className="help-text">Vehicle counts are detections in this frame; they are not parking-space or availability counts.</p>
        </>}
      </>}
      </section>
      {frame && <>
        <div className="button-row">
          <button className="secondary-button" disabled={!frameIndex && !frameOffset} onClick={() => {
            if (frameIndex) setFrameIndex(i => i - 1)
            else { setFrameOffset(o => o - 100); setFrameIndex(99) }
          }}>Previous</button>
          <span>{frame.video_time_seconds.toFixed(2)}s · Frame {frame.frame_number}</span>
          <button className="secondary-button" disabled={frameOffset + frameIndex + 1 >= frameTotal} onClick={() => {
            if (frameIndex === 99) { setFrameOffset(o => o + 100); setFrameIndex(0) }
            else setFrameIndex(i => i + 1)
          }}>Next</button>
        </div>
      </>}
      {!frames.length && <p className="help-text">No sampled frames available yet.</p>}
    </section>}
    {current && <RecordingDiagnostics key={current.id} id={current.id} />}
  </>
}
