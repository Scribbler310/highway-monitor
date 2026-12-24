import { useEffect, useState } from 'react'
import { type Camera, type Hour, n, useJson } from './api'
import { roadName, Shield } from './Shield'

export const stale = (c: Camera) => Date.now() - +new Date(c.updated) > 3 * 60e3
/** Caltrans prefixes names with equipment codes: 'TV302 -- US-101 : 17th Street'. */
export const tidy = (s: string) => s.replace(/^(\(\w+\)|TV\w+ --|\d+ -)\s*/, '').replace(/ : /g, ': ').replace(/\(\d+\) /, '')
const status = (c: Camera) =>
  stale(c) || c.state === 'stopped' ? 'Not running'
  : c.state === 'offline' ? 'No video, reconnecting'
  : c.state === 'counting' ? 'Counting'
  : c.state === 'learning' ? 'Finding the road'
  : c.state === 'not sure' ? 'Not sure, no count kept' : 'Starting'
const ago = (iso: string) => {
  const m = Math.round((Date.now() - +new Date(iso)) / 60e3)
  return m < 1 ? 'just now' : m < 60 ? `${m} min ago` : m < 2880 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`
}
const hourName = (iso: string) =>
  new Date(iso).toLocaleTimeString('en-US', { hour: 'numeric', timeZone: 'America/Los_Angeles' })

function Picture({ camera }: { camera: Camera }) {
  const [src, set] = useState<string>()
  useEffect(() => {
    let on = true, timer: number, old = ''
    const load = async () => {
      try {
        const r = await fetch(`/live/${camera.id}.jpg`)
        const next = r.ok ? URL.createObjectURL(await r.blob()) : undefined
        if (on) set(next)
        if (old) URL.revokeObjectURL(old)
        old = next ?? ''
      } catch { if (on) set(undefined) }
      if (on) timer = window.setTimeout(load, old ? 500 : 5000)
    }
    load()
    return () => { on = false; clearTimeout(timer); if (old) URL.revokeObjectURL(old) }
  }, [camera.id])
  return src
    ? <img className="picture" src={src} alt={`Live view of ${tidy(camera.name)}, with a box around each vehicle and the counting line`} />
    : <p className="picture none">No live picture. Start the monitor with scripts/monitor.py to see this camera.</p>
}

function Hours({ hours }: { hours: Hour[] }) {
  const [table, setTable] = useState(false)
  const [over, setOver] = useState<number>()
  const total = (h: Hour) => Object.values(h.totals).reduce((a, b) => a + b, 0)
  if (!hours.length) return <p className="quiet">No counts in the last 24 hours.</p>
  const top = Math.max(10, ...hours.map(h => h.per_hour ?? 0))
  const shown = over === undefined ? undefined : hours[over]
  return (
    <>
      <div className="row">
        <h3>Vehicles per hour</h3>
        <button className="plain" onClick={() => setTable(!table)}>{table ? 'Show chart' : 'Show table'}</button>
      </div>
      {table ? (
        <div className="scroll"><table>
          <thead><tr><th>Hour</th><th>Watched</th><th>Car</th><th>Truck</th><th>Bus</th><th>Motorcycle</th></tr></thead>
          <tbody>{hours.map(h => (
            <tr key={h.hour}><td>{hourName(h.hour)}</td><td>{Math.round(h.minutes_covered)} min</td>
              {['car', 'truck', 'bus', 'motorcycle'].map(v => <td key={v}>{n(h.totals[v] ?? 0)}</td>)}</tr>))}
          </tbody></table></div>
      ) : (
        <div className="bars" onPointerLeave={() => setOver(undefined)}>
          {hours.map((h, i) => (
            <div key={h.hour} className="bar" tabIndex={0} onPointerEnter={() => setOver(i)} onFocus={() => setOver(i)}
              aria-label={`${hourName(h.hour)}: ${h.per_hour === null ? 'watched too briefly to compare' : `${h.per_hour} vehicles per hour`}`}>
              <i className={h.per_hour === null ? 'thin' : ''} style={{ height: `${h.per_hour === null ? 6 : Math.max(2, (100 * h.per_hour) / top)}%` }} />
              {(i % Math.max(2, Math.ceil(hours.length / 6)) === 0) && <span>{hourName(h.hour)}</span>}
            </div>))}
        </div>
      )}
      {!table && <p className="quiet">{shown
        ? `${hourName(shown.hour)}: ${n(total(shown))} counted in ${Math.round(shown.minutes_covered)} min${shown.per_hour === null ? ', too short to compare' : `, ${n(shown.per_hour)} per hour`}`
        : 'California time. Striped hours were watched for under 30 minutes.'}</p>}
    </>
  )
}

export function Cameras({ cameras, error, chosen, choose }: {
  cameras?: Camera[]; error?: string; chosen?: string; choose: (c?: Camera) => void
}) {
  const c = cameras?.find(x => x.id === chosen)
  const hours = useJson<Hour[]>(c ? `/api/cameras/${encodeURIComponent(c.id)}/hours?last=24` : null, 30000)
  if (c)
    return (
      <section>
        <button className="plain back" onClick={() => choose()}>All cameras</button>
        <div className="title"><Shield road={c.route} /><div><h2>{tidy(c.name)}</h2><p>{c.place}, {c.county} County</p></div></div>
        <Picture camera={c} />
        <p className={`state ${stale(c) ? 'off' : ''}`}>{status(c)}{stale(c) ? `, last seen ${ago(c.updated)}` : ''}</p>
        <dl>
          <div><dt>Vehicles, 24 h</dt><dd>{n(c.vehicles_24h)}</dd></div>
          <div><dt>Trucks</dt><dd>{n(c.trucks_24h)}</dd></div>
          <div><dt>Time watched</dt><dd>{c.hours_covered_24h < 1 ? `${Math.round(c.hours_covered_24h * 60)} min` : `${c.hours_covered_24h.toFixed(1)} h`}</dd></div>
        </dl>
        {hours.error ? <p className="problem">{hours.error}.</p> : hours.data ? <Hours hours={hours.data} /> : <p className="quiet">Loading counts</p>}
      </section>
    )
  return (
    <section>
      <h2>Live cameras</h2>
      <p className="quiet">Each camera finds its own road, then counts what passes. Only totals are kept.</p>
      {error && <p className="problem">{error}. Trying again every 5 seconds.</p>}
      {cameras?.length === 0 && <p className="quiet">No cameras yet. Run scripts/monitor.py to choose some and start counting.</p>}
      <ul className="list">
        {cameras?.map(x => (
          <li key={x.id}><button onClick={() => choose(x)}>
            <Shield road={x.route} />
            <span><b>{tidy(x.name)}</b><small className={stale(x) ? 'off' : ''}>{roadName(x.route)}, {x.county} County. {status(x)}</small></span>
            <em>{n(x.vehicles_24h)}<small>in 24 h</small></em>
          </button></li>))}
      </ul>
    </section>
  )
}
