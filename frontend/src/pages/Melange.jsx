// Page MÉLANGE : module blending
// API : GET /blending/sample , POST /blending/solve , POST /blending/scenarios , POST /blending/upload
import { useEffect, useState } from 'react'
import { call } from '../api.js'
import { Card, ErrorBox, JsonView, Page, Stat, Table, useApi } from '../components/ui.jsx'

const fmt = (n, d = 2) => (n == null ? '—' : Number(n).toLocaleString('fr', { maximumFractionDigits: d }))

export default function Melange() {
  const [input, setInput] = useState(null)
  const [result, setResult] = useState(null)
  const [scen, setScen] = useState(null)
  const { loading, error, run } = useApi()

  useEffect(() => { run(async () => setInput(await call('blending', '/blending/sample'))) }, [])

  const solve = () => run(async () => setResult(await call('blending', '/blending/solve', { method: 'POST', body: input })))
  const scenarios = () => run(async () => setScen(await call('blending', '/blending/scenarios', { method: 'POST', body: { input } })))

  // Import de fichiers (1 .json, 1 .xlsx ou 2 .csv) : multipart, donc pas via call()
  const upload = (e) => run(async () => {
    const fd = new FormData()
    Array.from(e.target.files).forEach((f) => fd.append('files', f))
    const r = await fetch('/api/blending/blending/upload', { method: 'POST', body: fd })
    const data = await r.json()
    if (!r.ok) throw new Error(data?.detail?.problems?.join(' · ') || data?.detail?.message || `HTTP ${r.status}`)
    setInput(data); setResult(null); setScen(null)
  })

  const setSrc = (i, k) => (e) => {
    const sources = input.sources.map((s, j) => (j === i ? { ...s, [k]: Number(e.target.value) } : s))
    setInput({ ...input, sources })
  }
  const setDem = (i) => (e) => {
    const products = input.products.map((p, j) => (j === i ? { ...p, demand_l: Number(e.target.value) } : p))
    setInput({ ...input, products })
  }
  const num = { width: 90, minWidth: 0 }

  return (
    <Page title="Mélange du lait" subtitle="Quelles sources de lait affecter à quels produits, au moindre coût, en respectant les normes de gras, de protéines et de fraîcheur (programmation linéaire).">
      <Card
        title="Données"
        actions={<>
          <label className="field" style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
            Importer <input type="file" multiple accept=".json,.xlsx,.csv" onChange={upload} style={{ minWidth: 0, width: 190 }} />
          </label>
          <button className="primary" onClick={solve} disabled={!input || loading}>Optimiser le mélange</button>
          <button onClick={scenarios} disabled={!input || loading}>Comparer les scénarios</button>
        </>}
      >
        <ErrorBox error={error} />
        {input && (
          <div className="grid grid-2">
            <Table
              columns={[
                { key: 'id', label: 'Source' },
                { key: 'available_l', label: 'Volume (L)', num: true, render: (r) => <input type="number" style={num} value={r.available_l} onChange={setSrc(input.sources.indexOf(r), 'available_l')} /> },
                { key: 'cost', label: 'Coût (D/L)', num: true, render: (r) => <input type="number" step="0.05" style={num} value={r.cost} onChange={setSrc(input.sources.indexOf(r), 'cost')} /> },
                { key: 'fat', label: 'Gras %', num: true },
                { key: 'protein', label: 'Prot. %', num: true },
                { key: 'age_class', label: 'Âge' },
              ]}
              rows={input.sources}
            />
            <Table
              columns={[
                { key: 'id', label: 'Produit' },
                { key: 'demand_l', label: 'Demande (L)', num: true, render: (r) => <input type="number" style={num} value={r.demand_l} onChange={setDem(input.products.indexOf(r))} /> },
                { key: 'fat', label: 'Gras %', num: true, render: (r) => (r.fat_max == null || r.fat_max >= 100 ? `≥ ${r.fat_min ?? 0}` : `${r.fat_min ?? 0} à ${r.fat_max}`) },
                { key: 'allowed_age', label: 'Âges', render: (r) => (r.allowed_age || []).join(', ') },
              ]}
              rows={input.products}
            />
          </div>
        )}
      </Card>

      {result && (
        <>
          <div className="stats">
            <Stat label="Statut" value={result.status} />
            <Stat label="Coût total" value={`${fmt(result.total_cost)} D`} />
            <Stat label="Demande non servie" value={`${fmt(Object.values(result.shortage || {}).reduce((a, b) => a + b, 0), 0)} L`} />
          </div>
          <div className="grid grid-2">
            <Card title="Affectation (litres)">
              <Table
                columns={[
                  { key: 'source', label: 'Source' },
                  { key: 'product', label: 'Produit' },
                  { key: 'liters', label: 'Litres', num: true, render: (r) => fmt(r.liters, 0) },
                ]}
                rows={result.allocation || []}
              />
            </Card>
            <Card title="Qualité du mélange et manque">
              <Table
                columns={[
                  { key: 'p', label: 'Produit' },
                  { key: 'fat', label: 'Gras %', num: true },
                  { key: 'protein', label: 'Protéines %', num: true },
                  { key: 'short', label: 'Manque (L)', num: true },
                ]}
                rows={Object.entries(result.blend_quality || {}).map(([p, q]) => ({ p, fat: fmt(q.fat), protein: fmt(q.protein), short: fmt(result.shortage?.[p], 0) }))}
              />
            </Card>
          </div>
          <Card title="Prix duaux des sources">
            <p className="muted" style={{ marginBottom: 8 }}>Variation du coût total pour 1 litre de plus de cette source (négatif = la source fait économiser, elle est limitante).</p>
            <Table
              columns={[
                { key: 's', label: 'Source' },
                { key: 'v', label: 'Prix dual (D/L)', num: true },
              ]}
              rows={Object.entries(result.shadow_prices || {}).map(([s, v]) => ({ s, v: fmt(v, 3) }))}
            />
          </Card>
        </>
      )}

      {scen && (
        <Card title="Scénarios">
          <Table
            columns={[
              { key: 'name', label: 'Scénario' },
              { key: 'status', label: 'Statut' },
              { key: 'total_cost', label: 'Coût (D)', num: true, render: (r) => fmt(r.total_cost) },
              { key: 'delta_cost_pct', label: 'Δ coût', num: true, render: (r) => (r.delta_cost_pct == null ? '—' : `${r.delta_cost_pct > 0 ? '+' : ''}${fmt(r.delta_cost_pct, 1)} %`) },
              { key: 'service_rate', label: 'Taux de service', num: true, render: (r) => `${fmt(r.service_rate, 1)} %` },
              { key: 'shortage_l', label: 'Manque (L)', num: true, render: (r) => fmt(r.shortage_l, 0) },
            ]}
            rows={scen.results || []}
          />
        </Card>
      )}
      <JsonView data={result} />
    </Page>
  )
}
