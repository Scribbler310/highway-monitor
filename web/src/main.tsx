import '@fontsource/overpass/400.css'
import '@fontsource/overpass/700.css'
import 'leaflet/dist/leaflet.css'
import './style.css'
import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { type Camera, type Drop, type Info, plus, useJson, useReplay } from './api'
import { Cameras } from './Cameras'
import { Map } from './Map'
import { Controls, Legend, Replay, Sign } from './Replay'

const NONE: Camera[] = []

function App() {
  const [mode, setMode] = useState<'cameras' | 'replay'>(location.hash === '#replay' ? 'replay' : 'cameras')
  const [camera, setCamera] = useState<string>()
  const [sensor, setSensor] = useState(-1)
  const [focus, setFocus] = useState<{ lat: number; lon: number; zoom: number }>()
  const cams = useJson<Camera[]>(mode === 'cameras' ? '/api/cameras' : null, 5000)
  const info = useJson<Info>(mode === 'replay' ? '/api/replay/info' : null)
  const { tick, connected, send } = useReplay(mode === 'replay' && !!info.data)

  useEffect(() => { history.replaceState(null, '', mode === 'replay' ? '#replay' : '#cameras') }, [mode])

  const chooseCamera = (c?: Camera) => { setCamera(c?.id); if (c) setFocus({ lat: c.lat, lon: c.lon, zoom: 12 }) }
  const goDrop = (d: Drop, seek: boolean) => {
    setSensor(-1)
    setFocus({ lat: d.lat, lon: d.lon, zoom: 11 })
    if (seek) send({ seek: plus(d.started, 30) })
  }
  return (
    <div className={`app ${mode}`}>
      <header>
        <h1>Highway monitor</h1>
        <nav>
          {(['cameras', 'replay'] as const).map(m =>
            <button key={m} aria-pressed={mode === m} onClick={() => setMode(m)}>{m === 'cameras' ? 'Live cameras' : 'Replay'}</button>)}
        </nav>
      </header>
      <main>
        <Map mode={mode} cameras={cams.data ?? NONE} info={info.data} tick={tick} sensor={sensor} camera={camera} focus={focus}
          onSensor={setSensor} onCamera={id => chooseCamera(cams.data?.find(c => c.id === id))} onDrop={d => goDrop(d, false)} />
        {mode === 'replay' && <><Sign tick={tick} connected={connected} /><Legend /></>}
      </main>
      <aside>
        {mode === 'cameras' ? <Cameras cameras={cams.data} error={cams.error} chosen={camera} choose={chooseCamera} />
          : info.error ? <p className="problem">{info.error}.</p>
          : info.data && tick ? <Replay info={info.data} tick={tick} sensor={sensor} pick={setSensor} go={goDrop} />
          : <p className="quiet">Loading a week of readings from 8,600 sensors</p>}
      </aside>
      {mode === 'replay' && info.data && <Controls info={info.data} tick={tick} send={send} />}
    </div>
  )
}

createRoot(document.getElementById('root')!).render(<App />)
