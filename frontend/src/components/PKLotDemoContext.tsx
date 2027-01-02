import { useEffect, useState } from 'react'
import { getPKLotDemoSummary, type PKLotDemoSummary } from '../services/demoReferenceApi'

export function PKLotDemoContext({ mode }: { mode: 'analytics' | 'recommendations' }) {
  const [data, setData] = useState<PKLotDemoSummary | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    getPKLotDemoSummary(controller.signal).then(result => {
      if (!result || !Array.isArray(result.frames) || !result.latest_reference) {
        throw new Error('Invalid PKLot demo response.')
      }
      setData(result)
    })
      .catch(() => { if (!controller.signal.aborted) setError('Verified PKLot demo context is unavailable.') })
    return () => controller.abort()
  }, [])

  if (error) return <div className="notice neutral">{error}</div>
  if (!data) return <p className="help-text" role="status">Loading verified PKLot demo context…</p>

  if (mode === 'recommendations') {
    const frame = data.latest_reference
    return <section className="panel register-panel" aria-label="Historical PKLot recommendation context">
      <div className="heading-row"><div><h2>Demo recommendation context</h2>
        <p className="help-text">Historical PKLot labels · {data.source_site} · {frame.source_capture_time}</p></div>
        <span className="recommendation-badge">Reference only</span></div>
      <div className="analytics-kpis">
        <div className="panel"><span>Known spaces</span><strong>{frame.known_spaces}</strong></div>
        <div className="panel"><span>Available in reference</span><strong>{frame.available}</strong></div>
        <div className="panel"><span>Occupied in reference</span><strong>{frame.occupied}</strong></div>
        <div className="panel"><span>Unknown in reference</span><strong>{frame.unknown}</strong></div>
      </div>
      <p className="help-text">{data.recommendation_note}</p>
    </section>
  }

  return <section className="panel register-panel" aria-label="Historical PKLot analytics context">
    <div className="heading-row"><div><h2>Demo analytics · verified PKLot reference</h2>
      <p className="help-text">Actual per-frame annotations · {data.source_site} · {data.weather} · {data.capture_date}</p></div>
      <span className="recommendation-badge">Reference data</span></div>
    <div className="analytics-kpis">
      <div className="panel"><span>Matched frames</span><strong>{data.frame_count}</strong></div>
      <div className="panel"><span>Avg. available / frame</span><strong>{data.average_available_per_frame}</strong></div>
      <div className="panel"><span>Avg. occupied / frame</span><strong>{data.average_occupied_per_frame}</strong></div>
      <div className="panel"><span>Avg. unknown / frame</span><strong>{data.average_unknown_per_frame}</strong></div>
    </div>
    <p className="help-text">This summary uses verified PKLot labels and is separate from live database analytics.</p>
    <div className="recording-list">{data.frames.map(frame => <div className="recording-row" key={frame.frame_number}>
      <span>Frame {frame.frame_number} · {frame.source_capture_time}</span>
      <span>Available {frame.available} · Occupied {frame.occupied} · Unknown {frame.unknown}</span>
    </div>)}</div>
  </section>
}
