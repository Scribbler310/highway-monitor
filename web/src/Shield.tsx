/** Route marker in the shape drivers know: interstate shield, US shield, California's spade. */
const TOWARDS: Record<string, string> = { N: 'north', S: 'south', E: 'east', W: 'west' }
const parse = (road: string) => {
  const m = road.match(/^(I|US|SR|CA)[- ]?(\d+)(?:-([NSEW]))?/i)
  return m ? { kind: m[1].toUpperCase(), number: m[2], towards: m[3] ? TOWARDS[m[3].toUpperCase()] : '' } : null
}
export function roadName(road: string) {
  const r = parse(road)
  if (!r) return road
  const kind = r.kind === 'I' ? 'I-' : r.kind === 'US' ? 'US ' : 'State Route '
  return `${kind}${r.number}${r.towards ? ` ${r.towards}bound` : ''}`
}
export function Shield({ road }: { road: string }) {
  const r = parse(road)
  if (!r) return null
  const size = r.number.length > 2 ? 11.5 : 14
  return (
    <svg className="shield" viewBox="0 0 34 34" aria-hidden="true">
      {r.kind === 'I' ? (
        <>
          <path d="M5 3c4 2 8 2 12 0 4 2 8 2 12 0 5 11 4 22-12 29C1 25 0 14 5 3z" fill="#1d4f9f" />
          <path d="M4.3 5h25.4l1 4H3.3z" fill="#c22f36" />
        </>
      ) : r.kind === 'US' ? (
        <path d="M5 3c4 2 8 2 12 0 4 2 8 2 12 0l3 6c-4 9 2 16-15 23C0 25 6 18 2 9z" fill="#fff" stroke="#1b1d1c" strokeWidth="1.5" />
      ) : (
        <path d="M17 2c3 6 14 11 14 20 0 7-7 9-11 7l1 3h-8l1-3c-4 2-11 0-11-7C3 13 14 8 17 2z" fill="#00704f" />
      )}
      <text x="17" y="22.5" textAnchor="middle" fontSize={size} fontWeight="700" fill={r.kind === 'US' ? '#1b1d1c' : '#fff'}>{r.number}</text>
    </svg>
  )
}
