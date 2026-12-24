import { useEffect, useRef, useState } from 'react'

export type Camera = {
  id: string; name: string; lat: number; lon: number; route: string; direction: string; place: string; county: string
  state: string; note: string; updated: string; vehicles_24h: number; trucks_24h: number; hours_covered_24h: number
}
export type Hour = {
  hour: string; minutes_covered: number; totals: Record<string, number>; directions: Record<string, number>
  per_hour: number | null
}
export type Drop = {
  id: number; road: string; lat: number; lon: number; percent: number; started: string; ended: string | null
  sensors: number
}
export type Info = {
  start: string; end: string; total: number[]; usual: number[]
  sensors: { id: string[]; lat: number[]; lon: number[]; road: string[] }
}
export type Tick = { time: string; percent: Uint8Array; reporting: number; traffic: number; alerts: Drop[]; failed: string[] }
export type Day = { flow: (number | null)[]; usual: (number | null)[] }
// Opens shortly before the week's clearest closure (I-80, a fuel tank fire).
const OPEN_AT = '2019-10-15T14:30:00'
export type Control = { seek?: string; speed?: number; paused?: boolean }

/** Loads JSON, again every `every` ms if given. Keeps the last good answer while an error is shown. */
export function useJson<T>(url: string | null, every?: number) {
  const [state, set] = useState<{ url: string | null; data?: T; error?: string }>({ url })
  useEffect(() => {
    if (!url) return
    const stop = new AbortController()
    let timer: number | undefined
    const load = async () => {
      try {
        const r = await fetch(url, { signal: stop.signal })
        const body = await r.json().catch(() => ({}))
        if (!r.ok) throw new Error(body.detail ?? `The server answered ${r.status}`)
        set({ url, data: body })
      } catch (e) {
        if (stop.signal.aborted) return
        const error = e instanceof TypeError ? 'The server cannot be reached' : (e as Error).message
        set(s => ({ url, data: s.url === url ? s.data : undefined, error }))
      }
      if (every && !stop.signal.aborted) timer = window.setTimeout(load, every)
    }
    load()
    return () => { stop.abort(); clearTimeout(timer) }
  }, [url, every])
  return state.url === url ? state : { url }
}

/** The replay connection. It reconnects by itself and carries on from the last moment shown. */
export function useReplay(on: boolean) {
  const [tick, setTick] = useState<Tick>()
  const [connected, setConnected] = useState(false)
  const ws = useRef<WebSocket>(undefined)
  const want = useRef<Control>({ speed: 300, paused: false, seek: OPEN_AT })
  useEffect(() => {
    if (!on) return
    let closed = false, timer: number | undefined
    const connect = () => {
      const s = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/replay/live`)
      ws.current = s
      let moved = false
      s.onopen = () => { setConnected(true); s.send(JSON.stringify(want.current)) }
      s.onmessage = m => {
        const d = JSON.parse(m.data)
        if (!d.time) return
        // The first message is always the start of the week; skip it when carrying on from somewhere else.
        if (want.current.seek && !moved && want.current.seek > d.time) return
        moved = true
        want.current.seek = d.time
        setTick({ ...d, percent: Uint8Array.from(atob(d.percent), c => c.charCodeAt(0)) })
      }
      s.onclose = () => { setConnected(false); if (!closed) timer = window.setTimeout(connect, 2000) }
    }
    connect()
    return () => { closed = true; clearTimeout(timer); ws.current?.close() }
  }, [on])
  const send = (c: Control) => {
    Object.assign(want.current, c)
    if (ws.current?.readyState === WebSocket.OPEN) ws.current.send(JSON.stringify(c))
  }
  return { tick, connected, send }
}

// Replay times are California local times without a zone. Reading and printing them as UTC keeps them unchanged.
const utc = (iso: string) => new Date(iso + 'Z')
const f = (o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', ...o })
const DAY = f({ weekday: 'short', month: 'short', day: 'numeric' })
const TIME = f({ hour: 'numeric', minute: '2-digit' })
export const dayOf = (iso: string) => DAY.format(utc(iso))
export const timeOf = (iso: string) => TIME.format(utc(iso))
export const plus = (iso: string, minutes: number) => new Date(+utc(iso) + minutes * 60e3).toISOString().slice(0, 19)
export const minutesBetween = (a: string, b: string) => (+utc(b) - +utc(a)) / 60e3
export const n = (x: number) => x.toLocaleString('en-US')
