import { useMemo, useState } from 'react'
import { type Control, type Day, dayOf, type Drop, type Info, minutesBetween, n, plus, type Tick, timeOf, useJson } from './api'
import { LEVELS } from './Map'
import { roadName, Shield } from './Shield'

const path = (v: (number | null)[], top: number, w: number, h: number) => {
  let pen = 'M'
  return v.map((y, i) => {
    if (y === null) { pen = 'M'; return '' }
    const s = `${pen}${((i / (v.length - 1)) * w).toFixed(1)} ${(h - (y / top) * h).toFixed(1)}`
    pen = 'L'
    return s
  }).join('')
}
const AREAS: Record<string, string> = {
  3: 'the Sacramento area', 4: 'the San Francisco Bay Area', 5: 'the Central Coast', 6: 'the Fresno area', 7: 'Los Angeles and Ventura',
  8: 'the Inland Empire', 10: 'the Stockton area', 11: 'San Diego and Imperial', 12: 'Orange County',
}
const long = (m: number) => (m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}`)

export function Sign({ tick, connected }: { tick?: Tick; connected: boolean }) {
  return (
    <div className="sign" role="status" aria-live="off">
      <span>Replay of 2019 sensor data</span>
      <strong>{tick ? `${dayOf(tick.time)}, ${tick.time.slice(0, 4)}  ${timeOf(tick.time)}` : 'Loading the week'}</strong>
      {!connected && tick && <span>Connection lost, reconnecting</span>}
    </div>
  )
}

export function Legend() {
  return (
    <div className="legend"><b>Vehicles compared with usual for this time</b>
      <ul>{LEVELS.map(l => <li key={l.label}><i style={{ background: l.colour }} />{l.label}</li>)}</ul>
    </div>
  )
}

const SPEEDS = [[1, 'Real time'], [60, '1 min per second'], [300, '5 min per second'], [1200, '20 min per second'], [3000, '50 min per second']] as const

export function Controls({ info, tick, send }: { info: Info; tick?: Tick; send: (c: Control) => void }) {
  const [paused, setPaused] = useState(false)
  const at = tick ? minutesBetween(info.start, tick.time) / 5 : 0
  const last = info.total.length - 1
  const top = useMemo(() => Math.max(...info.total, ...info.usual) * 1.05, [info])
  const lines = useMemo(() => [path(info.usual, top, 1000, 60), path(info.total, top, 1000, 60)], [info, top])
  return (
    <div className="controls">
      <button className="go" onClick={() => { send({ paused: !paused }); setPaused(!paused) }}>{paused ? 'Play' : 'Pause'}</button>
      <label className="speed">Speed
        <select defaultValue={300} onChange={e => send({ speed: +e.target.value })}>
          {SPEEDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </label>
      <div className="week">
        <div className="weekkey"><span><i className="now" />All sensors added up</span><span><i />Usual</span></div>
        <svg viewBox="0 0 1000 60" preserveAspectRatio="none" aria-hidden="true">
          <path className="usual" d={lines[0]} /><path className="now" d={lines[1]} />
          <line x1={(at / last) * 1000} x2={(at / last) * 1000} y1="0" y2="60" />
        </svg>
        <input type="range" min={0} max={last} value={at} aria-label="Moment in the week"
          aria-valuetext={tick && `${dayOf(tick.time)} ${timeOf(tick.time)}`}
          onChange={e => send({ seek: plus(info.start, +e.target.value * 5) })} />
        <div className="days" aria-hidden="true">{Array.from({ length: 7 }, (_, d) => <span key={d}>{dayOf(plus(info.start, d * 1440)).split(',')[0]}</span>)}</div>
      </div>
    </div>
  )
}

function Sensor({ info, tick, index, close }: { info: Info; tick: Tick; index: number; close: () => void }) {
  const id = info.sensors.id[index], road = info.sensors.road[index]
  const { data, error } = useJson<Day>(`/api/replay/sensors/${id}/day?on=${tick.time.slice(0, 10)}`)
  const [over, setOver] = useState<number>()
  const now = minutesBetween(tick.time.slice(0, 10) + 'T00:00:00', tick.time) / 5
  const i = over ?? now
  const top = data ? Math.max(10, ...data.flow.map(v => v ?? 0), ...data.usual.map(v => v ?? 0)) * 1.05 : 1
  // Nothing after the replay's clock is drawn: the viewer should not see ahead.
  const flow = data?.flow.map((v, k) => (k <= now ? v : null))
  return (
    <section>
      <button className="plain back" onClick={close}>All drops</button>
      <div className="title"><Shield road={road} /><div><h2>{roadName(road)}</h2><p>Road sensor {id}</p></div></div>
      {error && <p className="problem">{error}.</p>}
      {data && flow && <>
        <h3>Vehicles every 5 minutes, {dayOf(tick.time)}</h3>
        <svg className="day" viewBox="0 0 340 130" role="img" aria-label="Vehicles through the day compared with usual"
          onPointerMove={e => { const b = e.currentTarget.getBoundingClientRect(); setOver(Math.max(0, Math.min(287, Math.round(((e.clientX - b.left) / b.width) * 287)))) }}
          onPointerLeave={() => setOver(undefined)}>
          {[0.5, 1].map(k => <g key={k}><line className="grid" x1="0" x2="340" y1={130 - (k * 130) / 1.05} y2={130 - (k * 130) / 1.05} />
            <text x="0" y={142 - (k * 130) / 1.05}>{Math.round((k * top) / 1.05)}</text></g>)}
          <path className="usual" d={path(data.usual, top, 340, 130)} /><path className="now" d={path(flow, top, 340, 130)} />
          <line x1={(i / 287) * 340} x2={(i / 287) * 340} y1="0" y2="130" />
        </svg>
        <div className="hoursaxis"><span>12 AM</span><span>6 AM</span><span>12 PM</span><span>6 PM</span><span>12 AM</span></div>
        <p className="reading">{timeOf(plus(tick.time.slice(0, 10) + 'T00:00:00', i * 5))}: <i className="now" /><b>{flow[i] ?? 'no reading'}</b> counted, <i /><b>{data.usual[i] ?? 'unknown'}</b> usual</p>
      </>}
    </section>
  )
}

function DropRow({ d, when, go }: { d: Drop; when: string; go: () => void }) {
  return (
    <li><button onClick={go}><Shield road={d.road} />
      <span><b>{roadName(d.road)}</b><small>{when}</small></span>
      <em>{d.percent}%<small>at lowest</small></em></button></li>
  )
}

export function Replay({ info, tick, sensor, pick, go }: {
  info: Info; tick: Tick; sensor: number; pick: (i: number) => void; go: (d: Drop, seek: boolean) => void
}) {
  const widest = useJson<Drop[]>('/api/replay/drops?limit=8')
  if (sensor >= 0) return <Sensor info={info} tick={tick} index={sensor} close={() => pick(-1)} />
  return (
    <section>
      <dl>
        <div><dt>Traffic, of usual</dt><dd>{tick.traffic}%</dd></div>
        <div><dt>Sensors reporting</dt><dd>{n(tick.reporting)}</dd></div>
      </dl>
      {tick.failed.length > 0 && <p className="problem">Readings from {tick.failed.map(d => AREAS[d] ?? `district ${d}`).join(' and ')} look faulty: too many sensors fell at once. They are hidden until they recover.</p>}
      <h2>Traffic drops now</h2>
      {tick.alerts.length === 0
        ? <p className="quiet">None. A drop is listed when neighbouring sensors on the same road stay below half of usual for 15 minutes.</p>
        : <ul className="list now">{tick.alerts.slice(0, 30).map(d =>
            <DropRow key={d.id} d={d} go={() => go(d, false)} when={`Since ${timeOf(d.started)} (${long(minutesBetween(d.started, tick.time))}), ${d.sensors} sensors`} />)}</ul>}
      <h2>Widest drops of the week</h2>
      {widest.error && <p className="problem">{widest.error}.</p>}
      <ul className="list">{widest.data?.map(d =>
        <DropRow key={d.id} d={d} go={() => go(d, true)}
          when={`${dayOf(d.started)}, ${timeOf(d.started)}${d.ended ? ` for ${long(minutesBetween(d.started, d.ended))}` : ''}`} />)}</ul>
      <p className="quiet source">Counts from Caltrans road sensors, prepared by the LargeST project (CC BY-NC 4.0). Usual is the median of the six weeks before.</p>
    </section>
  )
}
