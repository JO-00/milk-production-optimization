// Page COLLECTE : module « optimisation du collecte du lait »
// API : POST /resoudre  (voir son README)
import { useState } from 'react'
import { call } from '../api.js'
import { Card, ErrorBox, JsonView, Page, Stat, Table, useApi } from '../components/ui.jsx'

const COLORS = ['var(--s1)', 'var(--s2)', 'var(--s3)', 'var(--s4)', 'var(--s5)', 'var(--s6)']

// Exemple de requête : celui de exemple.json du module
const EXAMPLE = {
  Q: 10000,
  K: 3,
  usine: { x: 0, y: 0 },
  fermes: [
    { id: 1, quantite: 3000, x: 4, y: 8 },
    { id: 2, quantite: 2500, x: -6, y: 5 },
    { id: 3, quantite: 4000, x: 9, y: -2 },
    { id: 4, quantite: 3500, x: -3, y: -7 },
    { id: 5, quantite: 2000, x: 7, y: 6 },
    { id: 6, quantite: 3000, x: -8, y: -3 },
    { id: 7, quantite: 4500, x: 2, y: -9 },
    { id: 8, quantite: 1500, x: -1, y: 10 },
  ],
  limite_temps: 30,
}

function RouteMap({ input, result }) {
  const pts = { 0: input.usine || { x: 0, y: 0 } }
  input.fermes.forEach((f) => (pts[f.id] = f))
  const xs = Object.values(pts).map((p) => p.x)
  const ys = Object.values(pts).map((p) => p.y)
  const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
  const W = 520, H = 380, pad = 30
  const sx = (x) => pad + ((x - minX) / (maxX - minX || 1)) * (W - 2 * pad)
  const sy = (y) => H - pad - ((y - minY) / (maxY - minY || 1)) * (H - 2 * pad)

  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', maxHeight: 420 }}>
      {result?.tournees?.map((t, i) => (
        <polyline
          key={t.camion}
          points={t.trajet.map((id) => `${sx(pts[id].x)},${sy(pts[id].y)}`).join(' ')}
          fill="none" stroke={COLORS[i % COLORS.length]} strokeWidth="2.5" strokeLinejoin="round"
        />
      ))}
      {input.fermes.map((f) => (
        <g key={f.id}>
          <circle cx={sx(f.x)} cy={sy(f.y)} r="9" fill="#fff" stroke="#1f2328" strokeWidth="1.5" />
          <text x={sx(f.x)} y={sy(f.y) + 4} textAnchor="middle" fontSize="10">{f.id}</text>
        </g>
      ))}
      <rect x={sx(pts[0].x) - 10} y={sy(pts[0].y) - 10} width="20" height="20" rx="4" fill="#1f2328" />
      <text x={sx(pts[0].x)} y={sy(pts[0].y) + 24} textAnchor="middle" fontSize="11" fill="#6b7280">Usine</text>
    </svg>
  )
}

export default function Collecte() {
  const [input, setInput] = useState(EXAMPLE)
  const setTop = (k) => (e) => { setInput({ ...input, [k]: Number(e.target.value) }); setResult(null) }
  const setFarm = (i, k) => (e) => {
    setInput({ ...input, fermes: input.fermes.map((f, j) => (j === i ? { ...f, [k]: Number(e.target.value) } : f)) })
    setResult(null)
  }
  const addFarm = () => {
    const id = Math.max(0, ...input.fermes.map((f) => f.id)) + 1
    setInput({ ...input, fermes: [...input.fermes, { id, quantite: 2000, x: Math.round(Math.random() * 20 - 10), y: Math.round(Math.random() * 20 - 10) }] })
    setResult(null)
  }
  const removeFarm = (i) => {
    // les id doivent rester 1..n (0 = usine)
    setInput({ ...input, fermes: input.fermes.filter((_, j) => j !== i).map((f, j) => ({ ...f, id: j + 1 })) })
    setResult(null)
  }
  const num = { width: 80, minWidth: 0 }
  const [result, setResult] = useState(null)
  const { loading, error, run } = useApi()

  const solve = () => run(async () => setResult(await call('collecte', '/resoudre', { method: 'POST', body: input })))

  return (
    <Page title="Collecte du lait" subtitle="Tournées optimales des camions dans les fermes : problème de tournées de véhicules avec capacité (CVRP, formulation MTZ), résolu par Gurobi.">
      <Card
        title={`${input.fermes.length} fermes · ${input.K} camions de ${input.Q.toLocaleString('fr')} L`}
        actions={<button className="primary" onClick={solve} disabled={loading}>{loading ? 'Calcul…' : 'Calculer les tournées'}</button>}
      >
        <ErrorBox error={error} />
        <div className="grid grid-2">
          <RouteMap input={input} result={result} />
          <div>
            <div className="row" style={{ marginBottom: 10 }}>
              <label className="field">Capacité Q (L)<input type="number" value={input.Q} onChange={setTop('Q')} /></label>
              <label className="field">Camions K<input type="number" value={input.K} onChange={setTop('K')} /></label>
              <button onClick={addFarm} style={{ alignSelf: 'flex-end' }}>+ Ferme</button>
            </div>
            <Table
              columns={[
                { key: 'id', label: 'Ferme' },
                { key: 'quantite', label: 'Lait (L)', num: true, render: (f) => <input type="number" style={num} value={f.quantite} onChange={setFarm(input.fermes.indexOf(f), 'quantite')} /> },
                { key: 'x', label: 'x', num: true, render: (f) => <input type="number" style={{ ...num, width: 60 }} value={f.x} onChange={setFarm(input.fermes.indexOf(f), 'x')} /> },
                { key: 'y', label: 'y', num: true, render: (f) => <input type="number" style={{ ...num, width: 60 }} value={f.y} onChange={setFarm(input.fermes.indexOf(f), 'y')} /> },
                { key: 'del', label: '', render: (f) => <button className="link" onClick={() => removeFarm(input.fermes.indexOf(f))}>✕</button> },
              ]}
              rows={input.fermes}
            />
          </div>
        </div>
      </Card>

      {result && (
        <>
          <div className="stats">
            <Stat label="Distance totale (Z)" value={result.Z} />
            <Stat label="Camions utilisés" value={`${result.nb_camions_utilises} / ${input.K}`} />
            <Stat label="Optimal" value={result.optimal ? 'Oui' : 'Non'} />
            <Stat label="Temps de calcul" value={`${result.temps_calcul_s} s`} />
          </div>
          <Card title="Tournées">
            <Table
              columns={[
                { key: 'camion', label: 'Camion', render: (r) => <span className="row"><span className="dot" style={{ background: COLORS[(r.camion - 1) % COLORS.length] }} />{r.camion}</span> },
                { key: 'trajet', label: 'Trajet', render: (r) => r.trajet.map((x) => (x === 0 ? 'Usine' : `F${x}`)).join(' → ') },
                { key: 'charge', label: 'Charge (L)', num: true, render: (r) => r.charge.toLocaleString('fr') },
                { key: 'distance', label: 'Distance', num: true },
              ]}
              rows={result.tournees}
            />
          </Card>
        </>
      )}
      <JsonView data={result} />
    </Page>
  )
}
