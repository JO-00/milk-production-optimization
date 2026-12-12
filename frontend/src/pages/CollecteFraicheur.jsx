// Page COLLECTE FRAÎCHEUR : module collecte_fraicheur
// API : /fraicheur/solve , /fraicheur/scenarios , /fraicheur/simulations (+ /step, /topology, /compare)
import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { call, SERVICES } from '../api.js'
import Player from '../components/Player.jsx'
import { useReplay } from '../components/useReplay.js'
import { Card, ErrorBox, JsonView, Page, Stat, Table, useApi } from '../components/ui.jsx'

const CLASS_COLOR = { P1: 'var(--s3)', P2: 'var(--s4)', P3: 'var(--s2)', P4: 'var(--danger)' }
const CLASS_LABEL = { P1: 'P1 (< 3 h)', P2: 'P2 (3-6 h)', P3: 'P3 (6-10 h)', P4: 'gâché' }
const TRUCK = ['var(--s1)', 'var(--s5)', 'var(--s6)', '#7b3fe4', 'var(--s2)', 'var(--s4)']
const truckColor = (id) => TRUCK[(id - 1) % TRUCK.length]

const pad = (n) => String(n).padStart(2, '0')
const hhmm = (h) => {
  if (h == null) return '–'
  const t = Math.round(h * 60)
  return `${pad(Math.floor(t / 60))}:${pad(t % 60)}`
}
const parseHour = (s) => {
  const [a, b = '0'] = String(s).replace('h', ':').split(':')
  return Number(a) + Number(b) / 60
}
const fmt = (n, d = 0) => Number(n ?? 0).toLocaleString('fr', { maximumFractionDigits: d })
const pct = (x) => `${Math.round(100 * (x ?? 0))} %`

// Le serveur ne renvoie pas d'avancement : la barre suit la durée du dernier calcul du même type.
const DEFAULT_S = { plan: 12, 'day-simplex': 30, compare: 40, scenarios: 40 }
const expected = (kind) => {
  try { return Number(localStorage.getItem(`fraicheur.${kind}`)) || DEFAULT_S[kind] || 5 } catch { return DEFAULT_S[kind] || 5 }
}
async function timed(kind, fn) {
  const t0 = Date.now()
  const r = await fn()
  try { localStorage.setItem(`fraicheur.${kind}`, String((Date.now() - t0) / 1000)) } catch { /* stockage indisponible */ }
  return r
}

function Progress({ kind, label }) {
  const [t, setT] = useState(0)
  useEffect(() => {
    const t0 = Date.now()
    const id = setInterval(() => setT((Date.now() - t0) / 1000), 250)
    return () => clearInterval(id)
  }, [])
  const T = expected(kind)
  // linéaire jusqu'à 90 % à la durée attendue, puis approche lente de 99 % si le calcul dure plus
  const p = t < T ? 0.9 * t / T : 0.9 + 0.09 * (1 - Math.exp(-(t - T) / T))
  const left = Math.ceil(T - t)
  return (
    <div style={{ margin: '12px 0' }} role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(100 * p)}>
      <div className="row" style={{ justifyContent: 'space-between', fontSize: 13 }}>
        <span>{label}…</span>
        <span className="muted">{Math.floor(t)} s · {left > 0 ? `encore ≈ ${left} s` : 'presque fini'}</span>
      </div>
      <div style={{ height: 8, borderRadius: 4, background: 'var(--border)', overflow: 'hidden', marginTop: 6 }}>
        <div style={{ width: `${100 * p}%`, height: '100%', background: 'var(--accent)', transition: 'width .25s linear' }} />
      </div>
    </div>
  )
}

function MapView({ nodes, edges = [], routes = [], farmStyle, trucks = [], plans = [] }) {
  if (!nodes?.length) return null
  const pts = Object.fromEntries(nodes.map((n) => [n.id, n]))
  const xs = nodes.map((n) => n.x), ys = nodes.map((n) => n.y)
  const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
  const W = 560, H = 420, pad = 34
  const sx = (x) => pad + ((x - minX) / (maxX - minX || 1)) * (W - 2 * pad)
  const sy = (y) => H - pad - ((y - minY) / (maxY - minY || 1)) * (H - 2 * pad)
  const line = (ids) => ids.filter((id) => pts[id]).map((id) => `${sx(pts[id].x)},${sy(pts[id].y)}`).join(' ')

  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', maxHeight: 460 }}>
      {edges.map((e) => (
        <line key={e.source + e.target} x1={sx(pts[e.source].x)} y1={sy(pts[e.source].y)}
          x2={sx(pts[e.target].x)} y2={sy(pts[e.target].y)} stroke="#e6e8ec" strokeWidth="1" />
      ))}
      {routes.map((r) => (
        <polyline key={r.key} points={line(r.path)} fill="none" stroke={r.color} strokeWidth="2.5"
          strokeLinejoin="round" opacity="0.9" />
      ))}
      {plans.map((r) => (
        <polyline key={r.key} fill="none" stroke={r.color} strokeWidth="1.8" strokeDasharray="5 4" opacity="0.8"
          points={[r.start, ...r.seq.map((id) => pts[id]).filter(Boolean)].map((p) => `${sx(p.x)},${sy(p.y)}`).join(' ')} />
      ))}
      {nodes.filter((n) => n.kind === 'farm').map((n) => {
        const st = farmStyle?.(n.id) || {}
        return (
          <g key={n.id}>
            <title>{st.title || n.id}</title>
            <circle cx={sx(n.x)} cy={sy(n.y)} r="11" fill={st.fill || '#fff'} stroke={st.stroke || '#1f2328'}
              strokeWidth={st.strokeWidth || 1.5} strokeDasharray={st.dash} />
            <text x={sx(n.x)} y={sy(n.y) + 3.5} textAnchor="middle" fontSize="9" fill={st.text || '#1f2328'}>
              {n.id.replace(/^F0?/, '')}
            </text>
          </g>
        )
      })}
      <rect x={sx(pts.HUB.x) - 11} y={sy(pts.HUB.y) - 11} width="22" height="22" rx="5" fill="#1f2328" />
      <text x={sx(pts.HUB.x)} y={sy(pts.HUB.y) + 26} textAnchor="middle" fontSize="11" fill="#6b7280">Hub</text>
      {trucks.map((t) => (
        <g key={t.id} transform={`translate(${sx(t.x)},${sy(t.y)})`}>
          <title>Camion {t.id}</title>
          <rect x="-9" y="-7" width="18" height="14" rx="3" fill={t.color} stroke="#fff" strokeWidth="1.5"
            opacity={t.broken ? 0.45 : 1} />
          <text y="4" textAnchor="middle" fontSize="9" fill="#fff" fontWeight="700">{t.id}</text>
        </g>
      ))}
    </svg>
  )
}

function Legend({ items }) {
  return (
    <div className="petri-legend">
      {items.map(([color, label, ring]) => (
        <span key={label}><span className="dot" style={{ background: ring ? '#fff' : color, border: `2px solid ${color}` }} />{label}</span>
      ))}
    </div>
  )
}

function InputEditor({ input, setInput }) {
  const set = (sec, key, conv = Number) => (e) =>
    setInput({ ...input, [sec]: { ...input[sec], [key]: e.target.value === '' ? null : conv(e.target.value) } })
  const setFarm = (i, key, conv = Number) => (e) =>
    setInput({ ...input, farms: input.farms.map((f, j) => (j === i ? { ...f, [key]: conv(e.target.value) } : f)) })
  const addFarm = () => {
    const n = input.farms.length + 1
    let id = `F${pad(n)}`
    while (input.farms.some((f) => f.id === id)) id += 'b'
    setInput({ ...input, farms: [...input.farms, { id, name: `Ferme ${pad(n)}`, x: Math.round(Math.random() * 40 - 20), y: Math.round(Math.random() * 40 - 20), litres: 2000, ready_time: 6, fat: 3.6, protein: 3.2 }] })
  }
  const num = { width: 76, minWidth: 0 }
  const F = (label, sec, key, props = {}) => (
    <label className="field">{label}
      <input type="number" step="any" style={{ minWidth: 0, width: 96 }} value={input[sec][key] ?? ''} onChange={set(sec, key)} {...props} />
    </label>
  )
  const T = (label, sec, key) => (
    <label className="field">{label}
      <input style={{ minWidth: 0, width: 80 }} defaultValue={hhmm(input[sec][key])} key={input[sec][key]}
        onBlur={set(sec, key, parseHour)} />
    </label>
  )

  return (
    <>
      <div className="row" style={{ alignItems: 'flex-end', marginBottom: 12 }}>
        {F('Camions', 'fleet', 'trucks', { min: 0 })}
        {F('Citerne (L)', 'fleet', 'capacity_l')}
        {F('Tournées / camion', 'fleet', 'max_trips', { min: 1, max: 2 })}
        {F('Vitesse (km/h)', 'fleet', 'speed_kmh')}
        {F('Gasoil (DT/L)', 'fleet', 'fuel_price')}
        {F('Coût fixe camion', 'fleet', 'fixed_cost')}
        {T('Départ', 'hub', 'open_time')}
        {T('Fermeture', 'hub', 'close_time')}
      </div>
      <div className="row" style={{ alignItems: 'flex-end', marginBottom: 12 }}>
        {F('Valeur P1 (DT/L)', 'prices', 'P1')}
        {F('Valeur P2', 'prices', 'P2')}
        {F('Valeur P3', 'prices', 'P3')}
        {F('Prix d\'achat', 'prices', 'purchase_price')}
        {F('Pénalité laissé', 'prices', 'uncollected_penalty')}
        {F('Voisins (graphe)', 'road', 'neighbours', { min: 2 })}
        {F('Marge fraîcheur (min)', 'freshness', 'safety_margin_min', { min: 0, max: 60 })}
        <label className="field">Objectif
          <select value={input.solver.objective} onChange={set('solver', 'objective', String)}>
            <option value="profit">Profit (fraîcheur)</option>
            <option value="distance">Distance (classique)</option>
          </select>
        </label>
        {F('Calcul max (s)', 'solver', 'time_limit')}
      </div>
      <details>
        <summary className="muted" style={{ cursor: 'pointer' }}>{input.farms.length} fermes · {fmt(input.farms.reduce((s, f) => s + f.litres, 0))} L (modifier)</summary>
        <div style={{ marginTop: 10 }}>
          <Table
            columns={[
              { key: 'id', label: 'Ferme' },
              { key: 'litres', label: 'Lait (L)', num: true, render: (f) => <input type="number" style={num} value={f.litres} onChange={setFarm(input.farms.indexOf(f), 'litres')} /> },
              { key: 'ready_time', label: 'Fin de traite', num: true, render: (f) => <input style={{ ...num, width: 64 }} defaultValue={hhmm(f.ready_time)} onBlur={setFarm(input.farms.indexOf(f), 'ready_time', parseHour)} /> },
              { key: 'x', label: 'x (km)', num: true, render: (f) => <input type="number" style={{ ...num, width: 60 }} value={f.x} onChange={setFarm(input.farms.indexOf(f), 'x')} /> },
              { key: 'y', label: 'y (km)', num: true, render: (f) => <input type="number" style={{ ...num, width: 60 }} value={f.y} onChange={setFarm(input.farms.indexOf(f), 'y')} /> },
              { key: 'del', label: '', render: (f) => <button className="link" onClick={() => setInput({ ...input, farms: input.farms.filter((g) => g !== f) })}>✕</button> },
            ]}
            rows={input.farms}
          />
          <button onClick={addFarm} style={{ marginTop: 8 }}>+ Ferme</button>
        </div>
      </details>
    </>
  )
}

function PlanTab({ input }) {
  const [out, setOut] = useState(null)
  const { loading, error, run } = useApi()
  const solve = () => run(() => timed('plan', async () => setOut(await call('fraicheur', '/fraicheur/solve', { method: 'POST', body: input }))))
  useEffect(() => setOut(null), [input])

  const nodes = [{ id: 'HUB', x: input.hub.x, y: input.hub.y, kind: 'hub' }, ...input.farms.map((f) => ({ ...f, kind: 'farm' }))]
  const byFarm = Object.fromEntries((out?.farms || []).map((f) => [f.farm, f]))
  const k = out?.kpis
  const costs = k ? [
    { name: 'Valeur du lait', v: k.milk_value, c: 'var(--s3)' },
    { name: 'Achat éleveurs', v: -k.purchase_cost, c: '#9ca3af' },
    { name: 'Carburant', v: -k.fuel_cost, c: 'var(--s2)' },
    { name: 'Entretien', v: -k.maintenance_cost, c: 'var(--s2)' },
    { name: 'Chauffeurs', v: -k.driver_cost, c: 'var(--s2)' },
    { name: 'Camions', v: -k.fixed_cost, c: 'var(--s2)' },
    { name: 'Lait laissé', v: -k.uncollected_penalty, c: 'var(--danger)' },
    { name: 'Profit', v: k.profit, c: 'var(--s1)' },
  ] : []

  return (
    <>
      <Card title="Plan optimal de la journée" actions={<button className="primary" onClick={solve} disabled={loading}>{loading ? 'Calcul…' : 'Calculer le plan'}</button>}>
        <ErrorBox error={error} />
        {loading && <Progress kind="plan" label="Recherche des meilleures tournées" />}
        {out && out.status !== 'optimal' && out.status !== 'feasible' && <div className="error">⚠ {out.message}</div>}
        <div className="grid grid-2">
          <div>
            <MapView
              nodes={nodes}
              routes={(out?.routes || []).map((r) => ({ key: r.truck, path: r.path, color: truckColor(r.truck) }))}
              farmStyle={(id) => {
                const f = byFarm[id]
                if (!f) return {}
                if (!f.collected) return { fill: '#f3f4f6', stroke: 'var(--danger)', dash: '3 2', title: `${id} : laissée` }
                return { fill: CLASS_COLOR[f.age_class], stroke: '#1f2328', text: '#fff', title: `${id} : ${f.litres} L, âge ${f.age_h} h (${f.age_class})` }
              }}
            />
            <Legend items={[[CLASS_COLOR.P1, CLASS_LABEL.P1], [CLASS_COLOR.P2, CLASS_LABEL.P2], [CLASS_COLOR.P3, CLASS_LABEL.P3], ['var(--danger)', 'laissée', true]]} />
          </div>
          {k ? (
            <div>
              <div className="stats" style={{ marginBottom: 12 }}>
                <Stat label="Profit" value={`${fmt(k.profit)} DT`} hint={out.optimal ? 'optimal' : `écart ≤ ${pct(out.gap)}`} />
                <Stat label="Lait collecté" value={`${fmt(k.litres_collected)} L`} hint={`sur ${fmt(k.litres_total)} L (${pct(k.collection_rate)})`} />
                <Stat label="Arrivé en P1" value={pct(k.fresh_share)} hint={`âge moyen ${k.avg_age_h ?? '–'} h`} />
                <Stat label="Kilomètres" value={fmt(k.total_km)} hint={`${k.trucks_used} camions · ${fmt(k.transport_cost_per_litre, 3)} DT/L`} />
              </div>
              <ResponsiveContainer width="100%" height={230}>
                <BarChart data={costs} layout="vertical" margin={{ left: 30 }}>
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                  <XAxis type="number" tickFormatter={(v) => fmt(v)} fontSize={11} />
                  <YAxis type="category" dataKey="name" width={100} fontSize={11} />
                  <Tooltip formatter={(v) => `${fmt(v)} DT`} />
                  <Bar dataKey="v" isAnimationActive={false}>{costs.map((c) => <Cell key={c.name} fill={c.c} />)}</Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <p className="muted">Chaque litre est valorisé selon son âge à l'arrivée au hub (P1/P2/P3), moins carburant, chauffeurs, camions et lait laissé.</p>}
        </div>
      </Card>

      {out?.routes?.length > 0 && (
        <Card title="Tournées">
          <Table
            columns={[
              { key: 'truck', label: 'Camion', render: (r) => <span className="row"><span className="dot" style={{ background: truckColor(r.truck) }} />{r.truck}</span> },
              { key: 'path', label: 'Trajet', render: (r) => r.path.slice(1, -1).map((id, i) => {
                const s = r.stops.find((x) => x.farm === id)
                return <span key={i}>{i ? ' → ' : ''}{id === 'HUB' ? <b>hub</b> : `${id} ${hhmm(s?.pickup)}`}</span>
              }) },
              { key: 'departure', label: 'Départ', render: (r) => hhmm(r.departure) },
              { key: 'returns', label: 'Arrivées au hub', render: (r) => r.hub_returns.map(hhmm).join(', ') },
              { key: 'litres', label: 'Litres', num: true, render: (r) => fmt(r.litres) },
              { key: 'km', label: 'Km', num: true },
              { key: 'cost', label: 'Coût (DT)', num: true, render: (r) => fmt(r.cost, 1) },
            ]}
            rows={out.routes}
          />
        </Card>
      )}

      {out?.integration && <IntegrationCard integ={out.integration} />}
      <JsonView data={out} />
    </>
  )
}

function IntegrationCard({ integ }) {
  const t = integ.production.tokens_by_class
  const [copied, setCopied] = useState(false)
  const copy = () => navigator.clipboard?.writeText(JSON.stringify(integ, null, 2)).then(() => setCopied(true))
  return (
    <Card title="Suggestion pour les autres modules" actions={<button onClick={copy}>{copied ? 'Copié' : 'Copier le JSON'}</button>}>
      <p className="muted" style={{ marginBottom: 12 }}>Rien n'est envoyé automatiquement : ces valeurs peuvent être reprises dans les pages Mélange, Production, Pollution et Énergie.</p>
      <div className="grid grid-2">
        <div>
          <strong>Mélange</strong>
          <p className="muted">{integ.blending_sources.length} sources (ferme × classe), coût = prix d'achat + transport par litre.</p>
          <Table
            columns={[
              { key: 'id', label: 'Source' },
              { key: 'available_l', label: 'Litres', num: true, render: (s) => fmt(s.available_l) },
              { key: 'cost', label: 'Coût (DT/L)', num: true },
              { key: 'age_class', label: 'Classe' },
            ]}
            rows={integ.blending_sources.slice(0, 8)}
          />
          {integ.blending_sources.length > 8 && <p className="muted">… et {integ.blending_sources.length - 8} autres (voir JSON).</p>}
        </div>
        <div className="stats" style={{ alignContent: 'start' }}>
          <Stat label="Production (jetons)" value={`${t.P1} / ${t.P2} / ${t.P3}`} hint={`P1 / P2 / P3 · 1 jeton = ${fmt(integ.litres_per_token)} L`} />
          <Stat label="Pollution (jetons)" value={integ.pollution.wasted_milk} hint={`${fmt(integ.pollution.litres)} L laissés ou gâtés`} />
          <Stat label="Énergie : froid" value={`${fmt(integ.energy.cooling_kwh_by_hour.reduce((s, h) => s + h.kwh, 0))} kWh`}
            hint={integ.energy.cooling_kwh_by_hour.map((h) => `${h.hour} h : ${fmt(h.kwh)}`).join(' · ')} />
        </div>
      </div>
    </Card>
  )
}

function eventText(e) {
  switch (e.type) {
    case 'CLOCK_JUMP': return `⏱ ${hhmm(e.from_time)} → ${hhmm(e.to_time)}`
    case 'AUTO_FIRED': return `⚙ ${hhmm(e.time)} · ${e.transition_name}`
    case 'ACTION_FIRED': return `${e.source === 'USER' ? '▶ vous' : e.source === 'AUTO' ? '⚙ auto' : '✦ solveur'} · ${hhmm(e.time)} : ${e.transition_name}`
    case 'REPLAN': {
      const head = `✦ ${hhmm(e.time)} · ré-optimisation${e.reason ? ` (${e.reason})` : ''} · ${e.status}, ${e.solve_time_s} s`
      if (e.accepted === undefined) return head
      const gain = Math.round(e.predicted_new - e.predicted_current)
      return e.accepted ? `${head} → nouveau plan adopté (${gain >= 0 ? '+' : ''}${gain} DT prévus)`
        : `${head} → plan actuel gardé (le nouveau ferait ${gain} DT)`
    }
    case 'WAIT': return `… ${hhmm(e.time)} · attente`
    case 'DECISION_REQUIRED': return `? ${hhmm(e.time)} · décision requise`
    case 'TIME_REACHED': return `■ ${hhmm(e.time)} · fermeture de la réception`
    default: return e.type
  }
}

const toFrames = (events) => events
  .filter((e) => e.snapshot && ['ACTION_FIRED', 'AUTO_FIRED', 'TIME_REACHED'].includes(e.type))
  .map((e) => ({ snap: e.snapshot, time: e.time, label: eventText(e) }))

function DayTab({ input }) {
  const [form, setForm] = useState({ mode: 'simplex', policy: 'reoptimisation', noise: 0.1, seed: 7 })
  const [catalog, setCatalog] = useState([])
  const [chosen, setChosen] = useState([])
  const [sim, setSim] = useState(null)
  const [topo, setTopo] = useState(null)
  const [log, setLog] = useState([])
  const [cmp, setCmp] = useState(null)
  const { loading, error, run } = useApi()
  const [task, setTask] = useState(null)
  const track = (kind, label, fn) => { setTask({ kind, label }); return run(() => timed(kind, fn)) }
  const replay = useReplay()

  useEffect(() => {
    call('fraicheur', '/fraicheur/disruptions/sample').then((d) => { setCatalog(d); setChosen(d.map((_, i) => i)) }).catch(() => {})
  }, [])

  const disruptions = catalog.filter((_, i) => chosen.includes(i))
  const describe = (d) => d.type === 'breakdown' ? `Panne du camion ${d.truck ?? 'le plus chargé'} à ${hhmm(d.time)}`
    : d.type === 'late_milking' ? `Traite en retard à ${d.farm} (+${d.delay_h} h)`
      : `Accident ${hhmm(d.time)}–${hhmm(d.end)} (trajets ×${d.factor})`

  const receive = (r, append) => {
    setSim(r)
    setLog((l) => (append ? [...l, ...r.events] : r.events))
    replay.play(toFrames(r.events))
  }
  const start = () => track(`day-${form.mode}`, form.mode === 'simplex' ? 'Journée simulée : plan du matin puis ré-optimisations' : 'Préparation de la journée', async () => {
    replay.reset()
    setCmp(null)
    const r = await call('fraicheur', '/fraicheur/simulations', { method: 'POST', body: { ...form, input, disruptions } })
    setTopo(await call('fraicheur', `/fraicheur/simulations/${r.session_id}/topology`))
    receive(r, false)
  })
  const step = (action) => track('step', 'Calcul de la décision', async () => receive(await call('fraicheur', `/fraicheur/simulations/${sim.session_id}/step`, { method: 'POST', body: { action } }), true))
  const compare = () => track('compare', 'Trois journées simulées : classique, plan fixe, ré-optimisation', async () => setCmp(await call('fraicheur', '/fraicheur/simulations/compare', { method: 'POST', body: { input, disruptions, noise: form.noise, seed: form.seed } })))

  const st = sim?.state
  const shown = replay.playing && replay.frame ? replay.frame : (st ? { snap: st, time: st.global_time } : null)
  const snap = shown?.snap
  const busy = loading || replay.playing
  const canDecide = st?.awaiting_user && !st.is_finished && !busy
  const pos = Object.fromEntries((topo?.nodes || []).map((n) => [n.id, n]))

  const trucks = (snap?.trucks || []).map((t) => {
    let p = pos[t.node] || pos.HUB
    if (t.status === 'travelling' && t.dest && pos[t.dest] && shown.time > t.depart) {
      const a = Math.min(1, Math.max(0, (shown.time - t.depart) / Math.max(1e-6, t.arrive - t.depart)))
      p = { x: p.x + (pos[t.dest].x - p.x) * a, y: p.y + (pos[t.dest].y - p.y) * a }
    }
    return { id: t.id, x: p.x, y: p.y, color: truckColor(t.id), broken: t.broken, plan: t.plan, dest: t.dest }
  })
  const farms = Object.fromEntries((snap?.farms || []).map((f) => [f.id, f]))

  return (
    <>
      <Card title="Journée simulée (horizon glissant)" actions={
        <div className="row">
          <button onClick={compare} disabled={busy}>Comparer les 3 pilotages</button>
          <button className="primary" onClick={start} disabled={busy}>Démarrer la journée</button>
        </div>}>
        <div className="row" style={{ alignItems: 'flex-end' }}>
          <label className="field">Mode
            <select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value })}>
              <option value="simplex">Solveur (tout automatique)</option>
              <option value="simulation">Manuel</option>
              <option value="hybrid">Hybride (manuel + solveur)</option>
            </select>
          </label>
          <label className="field">Pilotage du solveur
            <select value={form.policy} onChange={(e) => setForm({ ...form, policy: e.target.value })}>
              <option value="reoptimisation">Ré-optimiser à chaque écart</option>
              <option value="plan_fixe">Garder le plan du matin</option>
            </select>
          </label>
          <label className="field">Bruit trajets<input type="number" step="0.05" style={{ minWidth: 0, width: 80 }} value={form.noise} onChange={(e) => setForm({ ...form, noise: Number(e.target.value) })} /></label>
          <label className="field">Graine<input type="number" style={{ minWidth: 0, width: 70 }} value={form.seed} onChange={(e) => setForm({ ...form, seed: Number(e.target.value) })} /></label>
        </div>
        <div className="row" style={{ marginTop: 10 }}>
          <span className="muted">Imprévus :</span>
          {catalog.map((d, i) => (
            <label key={i} className="badge" style={{ cursor: 'pointer' }}>
              <input type="checkbox" style={{ minWidth: 0 }} checked={chosen.includes(i)}
                onChange={(e) => setChosen(e.target.checked ? [...chosen, i] : chosen.filter((j) => j !== i))} />
              {describe(d)}
            </label>
          ))}
        </div>
        <ErrorBox error={error} />
        {loading && task && <Progress {...task} />}
      </Card>

      {cmp && (
        <Card title="Même journée, trois pilotages">
          <div className="grid grid-2">
            <Table
              columns={[
                { key: 'description', label: 'Pilotage' },
                { key: 'profit', label: 'Profit (DT)', num: true, render: (r) => fmt(r.profit) },
                { key: 'delta_profit', label: 'Δ vs classique', num: true, render: (r) => (r.delta_profit == null ? '–' : `${r.delta_profit > 0 ? '+' : ''}${fmt(r.delta_profit)}`) },
                { key: 'litres_collected', label: 'Collecté (L)', num: true, render: (r) => fmt(r.litres_collected) },
                { key: 'fresh_share', label: 'P1', num: true, render: (r) => pct(r.fresh_share) },
                { key: 'km', label: 'Km', num: true, render: (r) => fmt(r.km) },
                { key: 'replans', label: 'Calculs', num: true },
              ]}
              rows={cmp.comparison}
            />
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={cmp.comparison.map((r) => ({ name: r.name.replace(/_/g, ' '), profit: r.profit }))}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="name" fontSize={11} />
                <YAxis tickFormatter={(v) => fmt(v)} fontSize={11} />
                <Tooltip formatter={(v) => `${fmt(v)} DT`} />
                <Bar dataKey="profit" isAnimationActive={false}>{cmp.comparison.map((_, i) => <Cell key={i} fill={['#9ca3af', 'var(--s1)', '#7b3fe4'][i]} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      {st && topo && snap && (
        <>
          <div className="stats">
            <Stat label="Heure" value={hhmm(shown.time)} hint={`trafic ×${snap.traffic_factor}`} />
            <Stat label="Livré P1 / P2 / P3" value={`${fmt(snap.delivered_by_class.P1 / 1000, 1)} / ${fmt(snap.delivered_by_class.P2 / 1000, 1)} / ${fmt(snap.delivered_by_class.P3 / 1000, 1)}`} hint="milliers de litres" />
            <Stat label="Kilomètres" value={fmt(snap.km)} />
            <Stat label="Ré-optimisations" value={snap.replans} hint={form.policy === 'plan_fixe' ? 'plan du matin seulement' : 'à chaque écart'} />
          </div>

          <Card title="Le graphe au fil du temps" actions={<Player replay={replay} />}>
            <MapView
              nodes={topo.nodes}
              edges={topo.edges}
              trucks={trucks}
              plans={trucks.filter((t) => t.dest || t.plan?.length).map((t) => ({
                key: t.id, color: t.color, start: { x: t.x, y: t.y }, seq: [t.dest, ...(t.plan || [])].filter(Boolean),
              }))}
              farmStyle={(id) => {
                const f = farms[id]
                if (!f) return {}
                const title = `${id} : ${fmt(f.litres)} L · ${f.status}${f.age_h != null ? ` · âge ${f.age_h} h` : ''}`
                if (f.status === 'collected') return { fill: '#e7f6ec', stroke: 'var(--ok)', title }
                if (f.status === 'spoiled') return { fill: 'var(--danger)', stroke: 'var(--danger)', text: '#fff', title }
                if (f.status === 'collecting') return { fill: '#fff', stroke: truckColor(f.truck), strokeWidth: 3, title }
                if (f.status === 'waiting') return { fill: '#fff', stroke: '#9ca3af', dash: '3 2', title: `${title} · traite à ${hhmm(f.ready)}` }
                return { fill: CLASS_COLOR[f.age_class] || '#fff', stroke: f.truck ? truckColor(f.truck) : '#1f2328', strokeWidth: f.truck ? 3 : 1.5, text: '#fff', title }
              }}
            />
            <Legend items={[['#9ca3af', 'traite pas finie', true], [CLASS_COLOR.P1, 'prête, < 3 h'], [CLASS_COLOR.P2, 'prête, 3-6 h'], [CLASS_COLOR.P3, 'prête, 6-10 h'], ['var(--ok)', 'collectée', true], ['var(--danger)', 'gâtée']]} />
            {shown.label && <p className="muted" style={{ marginTop: 6 }}>{shown.label}</p>}
          </Card>

          {canDecide && (
            <Card title="Votre décision">
              <div className="row">
                {(st.available_decisions || []).map((d) => (
                  <button key={d.id} onClick={() => step(d.id)} style={{ borderLeft: `4px solid ${truckColor(Number(d.id.slice(1, d.id.indexOf('>'))))}` }}>{d.name}</button>
                ))}
                <button onClick={() => step('WAIT')}>⏭ Attendre le prochain événement</button>
                {form.mode === 'hybrid' && <button className="ai" onClick={() => step('SIMPLEX')}>✦ Laisser le solveur décider</button>}
              </div>
            </Card>
          )}

          {st.is_finished && st.result && !replay.playing && (
            <Card title="Fin de journée">
              <div className="stats">
                <Stat label="Profit" value={`${fmt(st.result.kpis.profit)} DT`} />
                <Stat label="Collecté" value={`${fmt(st.result.kpis.litres_collected)} L`} hint={`laissé ou gâté : ${fmt(st.result.kpis.litres_left)} L`} />
                <Stat label="Arrivé en P1" value={pct(st.result.kpis.fresh_share)} hint={Object.entries(st.result.kpis.litres_by_class).map(([c, l]) => `${c} ${fmt(l)}`).join(' · ')} />
                <Stat label="Calculs du solveur" value={st.result.replans} hint={`${st.result.solve_time_s} s au total`} />
              </div>
            </Card>
          )}

          <Card title="Journal des événements">
            <div className="log">{log.filter((e) => e.type !== 'CLOCK_JUMP' && (e.type !== 'DECISION_REQUIRED' || e === log[log.length - 1])).map((e, i) => <div key={i}>{eventText(e)}</div>)}</div>
          </Card>
        </>
      )}
      <JsonView data={st} title="État brut (JSON)" />
    </>
  )
}

function ScenariosTab({ input }) {
  const [res, setRes] = useState(null)
  const { loading, error, run } = useApi()
  const go = () => run(() => timed('scenarios', async () => setRes(await call('fraicheur', '/fraicheur/scenarios', { method: 'POST', body: { base: input, time_limit: 5 } }))))
  const rows = res?.comparison || []
  return (
    <Card title="Scénarios" actions={<button className="primary" onClick={go} disabled={loading}>{loading ? 'Calcul…' : 'Comparer les scénarios'}</button>}>
      <ErrorBox error={error} />
      {loading && <Progress kind="scenarios" label="Cas de base, puis les scénarios en parallèle" />}
      <p className="muted">Chaque scénario modifie les données et relance le solveur avec la même limite de calcul, en partant du plan de base.</p>
      {rows.length > 0 && (
        <div className="grid grid-2" style={{ marginTop: 12 }}>
          <Table
            columns={[
              { key: 'description', label: 'Scénario' },
              { key: 'profit', label: 'Profit (DT)', num: true, render: (r) => (r.profit == null ? r.status : fmt(r.profit)) },
              { key: 'delta_profit', label: 'Δ profit', num: true, render: (r) => (r.delta_profit == null ? '–' : `${r.delta_profit > 0 ? '+' : ''}${fmt(r.delta_profit)}`) },
              { key: 'litres_left', label: 'Laissé (L)', num: true, render: (r) => fmt(r.litres_left) },
              { key: 'fresh_share', label: 'P1', num: true, render: (r) => pct(r.fresh_share) },
              { key: 'km', label: 'Km', num: true, render: (r) => fmt(r.km) },
            ]}
            rows={rows}
          />
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={rows.filter((r) => r.delta_profit != null).map((r) => ({ name: r.name.replace(/_/g, ' '), d: r.delta_profit }))} layout="vertical" margin={{ left: 40 }}>
              <CartesianGrid strokeDasharray="3 3" horizontal={false} />
              <XAxis type="number" tickFormatter={(v) => fmt(v)} fontSize={11} />
              <YAxis type="category" dataKey="name" width={110} fontSize={11} />
              <Tooltip formatter={(v) => `${fmt(v)} DT`} />
              <Bar dataKey="d" isAnimationActive={false}>{rows.filter((r) => r.delta_profit != null).map((r, i) => <Cell key={i} fill={r.delta_profit >= 0 ? 'var(--s3)' : 'var(--danger)'} />)}</Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
      <JsonView data={res} />
    </Card>
  )
}

export default function CollecteFraicheur() {
  const [input, setInput] = useState(null)
  const [tab, setTab] = useState('plan')
  const { loading, error, run } = useApi()

  const loadSample = () => run(async () => setInput(await call('fraicheur', '/fraicheur/sample')))
  useEffect(() => { loadSample() }, [])

  const upload = (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    run(async () => {
      const fd = new FormData()
      fd.append('file', file)
      const res = await fetch(`${SERVICES.fraicheur.base}/fraicheur/upload`, { method: 'POST', body: fd })
      const data = await res.json().catch(() => null)
      if (!res.ok) throw new Error(data?.detail?.problems?.join(' · ') || data?.detail?.message || `HTTP ${res.status}`)
      setInput(data)
    })
    e.target.value = ''
  }

  return (
    <Page title="Collecte fraîcheur" subtitle="Autre approche de la collecte : les tournées maximisent la valeur du lait à son arrivée au hub (classes P1/P2/P3 de la production) moins les coûts de transport. La journée simulée relance le solveur après chaque imprévu.">
      <Card title="Données" actions={
        <div className="row">
          <button onClick={loadSample} disabled={loading}>Exemple (20 fermes)</button>
          <label className="badge" style={{ cursor: 'pointer', padding: '7px 12px' }}>
            Importer CSV / Excel / JSON
            <input type="file" accept=".csv,.xlsx,.xls,.json" onChange={upload} style={{ display: 'none' }} />
          </label>
        </div>}>
        <ErrorBox error={error} />
        {input ? <InputEditor input={input} setInput={setInput} /> : <p className="muted">Chargement…</p>}
      </Card>

      <div className="row">
        {[['plan', 'Plan optimal'], ['jour', 'Journée simulée'], ['scenarios', 'Scénarios']].map(([id, label]) => (
          <button key={id} className={tab === id ? 'primary' : ''} onClick={() => setTab(id)}>{label}</button>
        ))}
      </div>

      {input && tab === 'plan' && <PlanTab input={input} />}
      {input && tab === 'jour' && <DayTab input={input} />}
      {input && tab === 'scenarios' && <ScenariosTab input={input} />}
    </Page>
  )
}
