import L from 'leaflet'
import { useEffect, useRef } from 'react'
import type { Camera, Drop, Info, Tick } from './api'
import { stale, tidy } from './Cameras'

export const LEVELS = [
  { upTo: 25, colour: '#b3262b', label: 'Under 25%' },
  { upTo: 50, colour: '#ec6a5c', label: '25 to 50%' },
  { upTo: 80, colour: '#eab0a6', label: '50 to 80%' },
  { upTo: 125, colour: '#a9adaa', label: '80 to 125%' },
  { upTo: 251, colour: '#257de0', label: 'Over 125%' },
]
// Furthest from normal is drawn last, so it is never hidden.
const ORDER = [3, 2, 4, 1, 0]
// Zero on a road that is never empty is nearly always a dead sensor, so it is not painted as a closure.
const levelOf = (p: number) => (p === 255 || p === 0 ? -1 : LEVELS.findIndex(l => p < l.upTo))

class SensorLayer extends L.Layer {
  canvas = L.DomUtil.create('canvas', 'sensors')
  points: L.Point[] = []
  percent?: Uint8Array
  chosen = -1
  constructor(private at: Info['sensors']) { super() }
  onAdd(map: L.Map) {
    map.getPane('overlayPane')!.append(this.canvas)
    map.on('moveend zoomend resize', this.place, this)
    this.place()
    return this
  }
  onRemove(map: L.Map) { map.off('moveend zoomend resize', this.place, this); this.canvas.remove(); return this }
  place() {
    const map = this._map, size = map.getSize(), k = devicePixelRatio
    L.DomUtil.setPosition(this.canvas, map.containerPointToLayerPoint([0, 0]))
    this.canvas.width = size.x * k; this.canvas.height = size.y * k
    this.canvas.style.width = `${size.x}px`; this.canvas.style.height = `${size.y}px`
    this.points = this.at.lat.map((lat, i) => map.latLngToContainerPoint([lat, this.at.lon[i]]))
    this.draw()
  }
  draw() {
    const g = this.canvas.getContext('2d')!, k = devicePixelRatio, zoom = this._map.getZoom()
    const r = zoom < 8 ? 2.2 : zoom < 11 ? 3.5 : 6
    g.setTransform(k, 0, 0, k, 0, 0)
    g.clearRect(0, 0, this.canvas.width, this.canvas.height)
    const groups: number[][] = LEVELS.map(() => [])
    this.percent?.forEach((p, i) => { const l = levelOf(p); if (l >= 0) groups[l].push(i) })
    for (const l of ORDER) {
      g.beginPath()
      const size = l === 3 ? r : r * 1.25
      for (const i of groups[l]) { const p = this.points[i]; g.moveTo(p.x + size, p.y); g.arc(p.x, p.y, size, 0, 7) }
      g.fillStyle = LEVELS[l].colour
      g.fill()
    }
    const c = this.points[this.chosen]
    if (c) { g.beginPath(); g.arc(c.x, c.y, r + 5, 0, 7); g.strokeStyle = '#1b1d1c'; g.lineWidth = 2.5; g.stroke() }
  }
  nearest(p: L.Point) {
    let best = -1, d = 14
    this.points.forEach((q, i) => { const e = p.distanceTo(q); if (e < d) { d = e; best = i } })
    return best
  }
}

type Props = {
  mode: 'cameras' | 'replay'; cameras: Camera[]; info?: Info; tick?: Tick; sensor: number; camera?: string
  focus?: { lat: number; lon: number; zoom: number }
  onSensor: (i: number) => void; onCamera: (id: string) => void; onDrop: (d: Drop) => void
}

export function Map(p: Props) {
  const box = useRef<HTMLDivElement>(null)
  const map = useRef<L.Map>(undefined)
  const layer = useRef<SensorLayer>(undefined)
  const marks = useRef<L.LayerGroup>(undefined)
  const latest = useRef(p)
  latest.current = p

  useEffect(() => {
    const m = L.map(box.current!, { preferCanvas: true, minZoom: 5, zoomControl: false }).fitBounds([[32.4, -123.4], [39.4, -115.6]])
    L.control.zoom({ position: 'topright' }).addTo(m)
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(m)
    marks.current = L.layerGroup().addTo(m)
    m.on('click', e => {
      const i = layer.current?.nearest(e.containerPoint) ?? -1
      if (latest.current.mode === 'replay') latest.current.onSensor(i)
    })
    const seen = new ResizeObserver(() => m.invalidateSize({ pan: false }))
    seen.observe(box.current!)
    map.current = m
    return () => { seen.disconnect(); m.remove() }
  }, [])

  useEffect(() => {
    if (p.mode !== 'replay' || !p.info) return
    const s = new SensorLayer(p.info.sensors)
    s.percent = latest.current.tick?.percent
    layer.current = s
    s.addTo(map.current!)
    return () => { s.remove(); layer.current = undefined }
  }, [p.mode, p.info])

  useEffect(() => {
    if (!layer.current) return
    layer.current.percent = p.tick?.percent
    layer.current.chosen = p.sensor
    layer.current.draw()
  }, [p.tick, p.sensor, p.info])

  useEffect(() => {
    const g = marks.current!
    g.clearLayers()
    if (p.mode === 'cameras')
      for (const c of p.cameras)
        L.marker([c.lat, c.lon], {
          title: tidy(c.name), alt: tidy(c.name),
          icon: L.divIcon({ className: `pin ${stale(c) ? 'off' : ''} ${c.id === p.camera ? 'chosen' : ''}`, iconSize: [28, 28],
            html: '<svg viewBox="0 0 28 28"><circle cx="14" cy="14" r="12"/><path d="M7 11h10v7H7zM17 13.5l4-2v6l-4-2z"/></svg>' }),
        }).on('click', () => latest.current.onCamera(c.id)).addTo(g)
    else
      for (const d of p.tick?.alerts ?? [])
        L.marker([d.lat, d.lon], {
          title: `${d.road}: down to ${d.percent}% of usual`, alt: `Traffic drop on ${d.road}`,
          icon: L.divIcon({ className: 'drop', iconSize: [26, 24], html: '<svg viewBox="0 0 26 24"><path d="M13 2 25 22H1z"/><path d="M13 9v6m0 2.5v1.5"/></svg>' }),
        }).on('click', () => latest.current.onDrop(d)).addTo(g)
  }, [p.mode, p.cameras, p.camera, p.tick?.alerts])

  useEffect(() => {
    if (!p.focus) return
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches
    map.current!.flyTo([p.focus.lat, p.focus.lon], p.focus.zoom, { animate: !still, duration: 0.8 })
  }, [p.focus])

  return <div ref={box} className="map" role="region" aria-label="Map of California" />
}
