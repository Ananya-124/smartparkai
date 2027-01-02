import { useEffect, useState } from 'react'
import { Download, ExternalLink } from 'lucide-react'
import { Link } from 'react-router-dom'
import { recordingApi, type RecordingAnalysis } from '../services/recordingApi'

export function RecordingInsights({ id, status, selectedFrame, onSelectFrame }: {
  id: string
  status?: string
  selectedFrame?: number
  onSelectFrame?: (frameNumber: number) => void
}) {
  const [data, setData] = useState<RecordingAnalysis | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let alive = true
    const load = () => recordingApi.analysis(id).then(result => {
      if (alive) { setData(result); setError('') }
    }).catch(reason => { if (alive) setError(reason instanceof Error ? reason.message : 'Analysis unavailable.') })
    void load()
    const timer = status === undefined || status === 'queued' || status === 'running'
      ? window.setInterval(load, 2500) : undefined
    return () => { alive = false; if (timer !== undefined) window.clearInterval(timer) }
  }, [id, status])

  if (error) return <section className="panel recording-insights"><h2>Recording analytics</h2>
    <p className="help-text">{error}</p></section>
  if (!data) return <section className="panel recording-insights"><h2>Recording analytics</h2>
    <p role="status">Loading frame analysis…</p></section>
  const average = data.averages_per_frame
  const selected = data.frames.find(frame => frame.frame_number === selectedFrame)
  return <section className="panel recording-insights" aria-label="Recording analytics and recommendations">
    <div className="panel-heading"><div><h2>Recording analytics · {data.source_label}</h2>
      <p>{data.scope_note}</p></div>
      {data.frame_count > 0 && <a className="secondary-button" href={recordingApi.analysisReport(id)} download>
        <Download size={16} /> Download CSV report</a>}</div>
    {data.frame_count === 0 ? <p className="help-text">{data.status === 'completed'
      ? 'No analyzed frames are available.' : 'Frame analytics will appear after processing saves sampled frames.'}</p> : <>
      <div className="recording-insight-kpis">
        <div><span>Frames analyzed</span><strong>{data.frame_count}</strong></div>
        <div><span>Avg. available / frame</span><strong>{average.available}</strong></div>
        <div><span>Avg. occupied / frame</span><strong>{average.occupied}</strong></div>
        <div><span>Avg. unknown / frame</span><strong>{average.unknown}</strong></div>
      </div>
      {selected && <p className="help-text selected-insight">Selected frame {selected.frame_number} · Available {selected.available} ·
        {' '}Occupied {selected.occupied} · Unknown {selected.unknown} · Source: {data.source_label}</p>}
      <div className="recording-chart-scroll"><div className="recording-chart" role="group" aria-label={`Per-frame occupancy chart from ${data.source_label}`}>
        {data.frames.map(frame => {
          const total = Math.max(1, frame.total_spaces)
          const content = <><div className="stacked-bar" aria-hidden="true">
            <span className="bar-available" style={{ height: `${100 * frame.available / total}%` }} />
            <span className="bar-occupied" style={{ height: `${100 * frame.occupied / total}%` }} />
            <span className="bar-unknown" style={{ height: `${100 * frame.unknown / total}%` }} />
          </div><span className="chart-frame-label">F{frame.frame_number}</span>
            <small>{frame.video_time_seconds.toFixed(1)}s</small></>
          return <div className={frame.frame_number === selectedFrame ? 'chart-column selected' : 'chart-column'}
            key={frame.frame_number} title={`Frame ${frame.frame_number}: ${frame.available} available, ${frame.occupied} occupied, ${frame.unknown} unknown`}>
            {onSelectFrame ? <button type="button" aria-label={`Select frame ${frame.frame_number}`} onClick={() => onSelectFrame(frame.frame_number)}>{content}</button>
              : <Link to={`/recordings?recording=${encodeURIComponent(id)}&frame=${frame.frame_number}`}>{content}</Link>}
          </div>
        })}
      </div></div>
      <div className="chart-legend"><span><i className="bar-available" /> Available</span>
        <span><i className="bar-occupied" /> Occupied</span><span><i className="bar-unknown" /> Unknown</span></div>
      <div className="recording-recommendation"><strong>Recommendation · {data.recommendation.status.replace(/_/g, ' ')}</strong>
        <p>{data.recommendation.message}</p>
        {data.recommendation.frame_number !== null && <Link className="text-button"
          to={`/recordings?recording=${encodeURIComponent(id)}&frame=${data.recommendation.frame_number}`}>
          <ExternalLink size={15} /> Open the highest-availability frame</Link>}
      </div>
      <div className="recording-insight-links">
        <Link className="secondary-button" to={`/analytics?recording=${encodeURIComponent(id)}`}>Open recording analytics</Link>
        <Link className="secondary-button" to={`/recommendations?recording=${encodeURIComponent(id)}`}>Open recording recommendations</Link>
      </div>
      <p className="help-text">Averages are per analyzed frame, not a live facility total. Unknown spaces remain separate. The report uses the same source and frame set as this chart.</p>
    </>}
  </section>
}
