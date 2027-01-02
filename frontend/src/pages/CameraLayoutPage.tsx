import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Check, ImagePlus, MapPinned, RotateCcw, Save, Trash2 } from 'lucide-react'
import { cameraApi, errorMessage } from '../services/cameraApi'
import type { Camera, CameraParkingLayout } from '../types/camera'

type Point = [number, number]
type Bay = CameraParkingLayout['bays'][number]

export function CameraLayoutPage() {
  const { cameraId: rawCameraId } = useParams()
  const cameraId = Number(rawCameraId)
  const svgRef = useRef<SVGSVGElement>(null)
  const [camera, setCamera] = useState<Camera | null>(null)
  const [layout, setLayout] = useState<CameraParkingLayout | null>(null)
  const [bays, setBays] = useState<Bay[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const [draft, setDraft] = useState<Point[]>([])
  const [editing, setEditing] = useState(false)
  const [dragging, setDragging] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [active, setActive] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    if (!Number.isInteger(cameraId) || cameraId <= 0) {
      setError('Choose a valid camera.'); setLoading(false); return () => controller.abort()
    }
    Promise.all([cameraApi.list(controller.signal), cameraApi.layout(cameraId, controller.signal)])
      .then(([cameras, saved]) => {
        setCamera(cameras.find(item => item.id === cameraId) ?? null)
        setLayout(saved)
        setBays(saved?.bays ?? [])
        setActive(saved?.active ?? false)
      })
      .catch(reason => { if (!controller.signal.aborted) setError(errorMessage(reason)) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [cameraId])

  const imageUrl = useMemo(() => layout?.has_reference_frame
    ? cameraApi.layoutReferenceFrame(cameraId, layout.updated_at) : undefined, [cameraId, layout])
  const selectedBay = bays.find(item => item.bay_id === selected)

  function pointFromEvent(event: React.MouseEvent<SVGSVGElement> | React.PointerEvent<SVGCircleElement>): Point {
    const rect = svgRef.current?.getBoundingClientRect()
    if (!rect || !rect.width || !rect.height) return [0, 0]
    return [Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width)),
      Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height))]
  }

  function addPoint(event: React.MouseEvent<SVGSVGElement>) {
    if (event.target !== svgRef.current || !layout) return
    setSelected(null)
    setEditing(true)
    setDraft(points => [...points, pointFromEvent(event)])
  }

  function finishBay() {
    setError(''); setMessage('')
    if (draft.length < 3) { setError('A parking bay needs at least three points.'); return }
    if (selected && editing) {
      setBays(items => items.map(item => item.bay_id === selected ? { ...item, polygon: draft } : item))
      setMessage(`Updated ${selectedBay?.bay_id ?? 'bay'} in the editor. Save the layout to persist it.`)
    } else {
      const bayId = crypto.randomUUID()
      const now = new Date().toISOString()
      setBays(items => [...items, { bay_id: bayId, polygon: draft, created_at: now, updated_at: now }])
      setSelected(bayId)
      setMessage(`Bay ${bays.length + 1} added. Its stable ID is ${bayId}. Save the layout to persist it.`)
    }
    setDraft([]); setEditing(false)
  }

  async function uploadReference(file?: File, replace = false) {
    if (!file) return
    setBusy(true); setError(''); setMessage('')
    try {
      const updated = await cameraApi.saveLayoutReferenceFrame(cameraId, file, replace)
      setLayout(updated)
      if (replace) { setBays([]); setSelected(null); setDraft([]); setActive(false) }
      setMessage('Reference frame saved. Draw the individual bay boundaries on this frame.')
    } catch (reason) { setError(errorMessage(reason)) }
    finally { setBusy(false) }
  }

  async function saveLayout() {
    if (!layout) return
    setBusy(true); setError(''); setMessage('')
    try {
      const updated = await cameraApi.saveLayout(cameraId, {
        reference_width: layout.reference_width, reference_height: layout.reference_height,
        active, bays: bays.map(({ bay_id, polygon }) => ({ bay_id, polygon })),
      })
      setLayout(updated); setBays(updated.bays); setActive(updated.active)
      setMessage('Camera parking layout saved.')
    } catch (reason) { setError(errorMessage(reason)) }
    finally { setBusy(false) }
  }

  async function deleteBay() {
    if (!selectedBay) return
    setBusy(true); setError(''); setMessage('')
    try {
      const isPersisted = layout?.bays.some(item => item.bay_id === selectedBay.bay_id) ?? false
      if (isPersisted) await cameraApi.deleteLayoutBay(cameraId, selectedBay.bay_id)
      setBays(items => items.filter(item => item.bay_id !== selectedBay.bay_id))
      setSelected(null); setDraft([]); setEditing(false)
      if (isPersisted) {
        const updated = await cameraApi.layout(cameraId)
        setLayout(updated); setActive(updated?.active ?? false)
      }
      setMessage(isPersisted ? 'Parking bay deleted.' : 'Unsaved bay removed from the editor.')
    } catch (reason) { setError(errorMessage(reason)) }
    finally { setBusy(false) }
  }

  async function toggleActive() {
    if (!layout) return
    setBusy(true); setError(''); setMessage('')
    try {
      const updated = await cameraApi.setLayoutActive(cameraId, !active)
      setLayout(updated); setBays(updated.bays); setActive(updated.active)
      setMessage(updated.active ? 'Camera layout activated for future inference integration.' : 'Camera layout deactivated.')
    } catch (reason) { setError(errorMessage(reason)) }
    finally { setBusy(false) }
  }

  async function persistEditedBay() {
    if (!selectedBay || draft.length < 3) return
    setBusy(true); setError(''); setMessage('')
    try {
      const updated = await cameraApi.updateLayoutBay(cameraId, selectedBay.bay_id, draft)
      setLayout(updated); setBays(updated.bays); setDraft([]); setEditing(false)
      setMessage('Parking bay polygon updated.')
    } catch (reason) { setError(errorMessage(reason)) }
    finally { setBusy(false) }
  }

  if (loading) return <p className="help-text" role="status">Loading camera layout…</p>
  return <>
    <div className="page-heading">
      <Link className="text-button" to="/cctv-cameras"><ArrowLeft size={16} /> Cameras</Link>
      <div className="eyebrow section-eyebrow">FIXED CAMERA CONFIGURATION</div>
      <h1>Parking bay layout</h1>
      <p>{camera ? `${camera.name} · Camera #${camera.id}` : `Camera #${cameraId}`}</p>
    </div>
    {error && <div className="notice error" role="alert">{error}</div>}
    {message && <div className="notice success" role="status">{message}</div>}
    {!camera && <div className="notice error">Camera not found.</div>}
    {camera && <section className="panel camera-layout-panel">
      <div className="panel-heading"><div><h2><MapPinned size={20} /> Configure stable bay geometry</h2>
        <p>Choose one clear frame from this fixed camera. Draw each bay once; saved polygons persist across runs.</p></div>
        <span className={`layout-state ${active ? 'is-active' : ''}`}>{active ? 'Active' : 'Inactive'}</span></div>
      {!imageUrl && <div className="layout-reference-upload">
        <label className="secondary-button"><ImagePlus size={16} /> Choose reference frame
          <input type="file" accept="image/jpeg,image/png,image/webp" disabled={busy}
            onChange={event => void uploadReference(event.target.files?.[0])} /></label>
        <p className="help-text">Upload a clean still from this camera. JPEG, PNG and WebP up to 8 MiB. The saved frame is kept with this camera’s layout.</p>
      </div>}
      {imageUrl && layout && <>
        <div className="layout-meta">Reference frame: {layout.reference_width} × {layout.reference_height} · {bays.length} bays</div>
        <div className="layout-canvas-wrap" style={{ aspectRatio: `${layout.reference_width} / ${layout.reference_height}`,
          maxWidth: `min(100%, ${72 * layout.reference_width / layout.reference_height}vh)` }}>
          <img className="layout-reference-image" src={imageUrl} alt="Camera parking layout reference frame" />
          <svg ref={svgRef} className="layout-drawing-layer" viewBox={`0 0 ${layout.reference_width} ${layout.reference_height}`}
            preserveAspectRatio="none" onClick={addPoint} aria-label="Parking bay polygon editor">
            {bays.map((bay, index) => {
              const shown = selected === bay.bay_id && editing && draft.length ? draft : bay.polygon
              return <g key={bay.bay_id}>
              <polygon className={selected === bay.bay_id ? 'layout-bay selected' : 'layout-bay'}
                points={shown.map(([x, y]) => `${x * layout.reference_width},${y * layout.reference_height}`).join(' ')}
                onClick={event => { event.stopPropagation(); setSelected(bay.bay_id); setDraft([]); setEditing(false) }} />
              <text className="layout-bay-label" x={bay.polygon[0][0] * layout.reference_width}
                y={bay.polygon[0][1] * layout.reference_height}>{index + 1}</text>
              {selected === bay.bay_id && shown.map(([x, y], vertex) => <circle key={vertex}
                className="layout-vertex" cx={x * layout.reference_width} cy={y * layout.reference_height} r={8}
                onPointerDown={event => { event.stopPropagation(); setDragging(vertex); event.currentTarget.setPointerCapture(event.pointerId) }}
                onPointerMove={event => { if (dragging === vertex) setDraft(points => {
                  const next = points.length ? [...points] : [...bay.polygon]
                  next[vertex] = pointFromEvent(event); return next
                }) }} onPointerUp={() => setDragging(null)} />)}
            </g>})}
            {draft.length > 0 && <>
              <polyline className="layout-draft" points={draft.map(([x, y]) => `${x * layout.reference_width},${y * layout.reference_height}`).join(' ')} />
              {draft.map(([x, y], index) => <circle key={index} className="layout-draft-point"
                cx={x * layout.reference_width} cy={y * layout.reference_height} r={6} />)}
            </>}
          </svg>
        </div>
        <div className="layout-editor-actions">
          <button className="secondary-button" disabled={busy} onClick={() => { setDraft([]); setEditing(false) }}><RotateCcw size={15} /> Clear drawing</button>
          {selectedBay && !editing && <button className="secondary-button" disabled={busy} onClick={() => {
            setDraft([...selectedBay.polygon]); setEditing(true)
          }}>Edit selected bay</button>}
          {draft.length > 0 && <button className="primary-button" disabled={busy} onClick={editing && selected ? persistEditedBay : finishBay}>
            <Check size={15} /> {editing && selected ? 'Save bay edit' : `Finish bay (${draft.length} points)`}
          </button>}
          {selectedBay && <button className="secondary-button danger-button" disabled={busy} onClick={() => void deleteBay()}><Trash2 size={15} /> Delete selected</button>}
          <label className="layout-active-toggle"><input type="checkbox" checked={active} disabled={busy || bays.length === 0}
            onChange={() => setActive(value => !value)} /> Active layout</label>
          <button className="primary-button" disabled={busy || bays.length === 0} onClick={() => void saveLayout()}><Save size={15} /> Save layout</button>
          <button className="secondary-button" disabled={busy || !layout} onClick={() => void toggleActive()}>
            {active ? 'Deactivate layout' : 'Activate saved layout'}
          </button>
        </div>
        <p className="help-text">Click the frame to add polygon points, then finish the bay. Select a bay and drag its white vertices to edit. Bay IDs stay stable when polygons are edited. Layout activation saves separately from production AI detections; this editor does not change current inference.</p>
        <details className="layout-bay-list"><summary>Saved and draft bay IDs</summary>
          {bays.map((bay, index) => <button key={bay.bay_id} className={selected === bay.bay_id ? 'selected' : ''}
            onClick={() => { setSelected(bay.bay_id); setDraft([]); setEditing(false) }}>Bay {index + 1} · {bay.bay_id}</button>)}</details>
        <label className="layout-replace-frame">Replace reference frame
          <input type="file" accept="image/jpeg,image/png,image/webp" disabled={busy}
            onChange={event => {
              const file = event.target.files?.[0]
              if (file && window.confirm('Replace this reference frame and reset all saved bay polygons? Continue only if the camera view changed.')) void uploadReference(file, true)
              event.currentTarget.value = ''
            }} />
        </label>
      </>}
    </section>}
  </>
}
