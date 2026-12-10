// Page ÉNERGIE : module de Youssef (modules/energy)
// API : GET /energy/sample , POST /energy/solve , POST /energy/scenarios
import { useEffect, useState } from 'react'
import {
  Bar, CartesianGrid, ComposedChart, Legend, Line, LineChart, ReferenceArea, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { call } from '../api.js'
import { Card, ErrorBox, JsonView, Page, Stat, Table, useApi } from '../components/ui.jsx'

const C = { grid: '#257de0', solar: '#f47230', battery: '#00b894', text: '#1f2328', rule: '#eef0f3', muted: '#6b7280' }
const fmt = (n, d = 1) => Number(n).toLocaleString('fr', { maximumFractionDigits: d })

export default function Energie() {
  const [input, setInput] = useState(null)
  const [result, setResult] = useState(null)
  const [scen, setScen] = useState(null)
  const { loading, error, run } = useApi()

  useEffect(() => { run(async () => setInput(await call('energy', '/energy/sample'))) }, [])

  const solve = () => run(async () => setResult(await call('energy', '/energy/solve', { method: 'POST', body: input })))
  const scenarios = () => run(async () => setScen(await call('energy', '/energy/scenarios', { method: 'POST', body: { base: input } })))

  const setBat = (k) => (e) => setInput({ ...input, battery: { ...input.battery, [k]: Number(e.target.value) } })

  const peakPrice = input ? Math.max(...input.hours.map((h) => h.grid_price)) : null
  const peakHours = input ? input.hours.filter((h) => h.grid_price === peakPrice).map((h) => h.hour) : []

  return (
    <Page title="Énergie" subtitle="Heure par heure, d'où vient l'électricité de l'usine (solaire, réseau ou batterie) pour couvrir le besoin au moindre coût. Programmation linéaire multi-période.">
      <Card
        title="Batterie"
        actions={<>
          <button className="primary" onClick={solve} disabled={!input || loading}>Optimiser la journée</button>
          <button onClick={scenarios} disabled={!input || loading}>Comparer les scénarios</button>
        </>}
      >
        <ErrorBox error={error} />
        {input && (
          <div className="row">
            <label className="field">Capacité (kWh)<input type="number" value={input.battery.capacity_kwh} onChange={setBat('capacity_kwh')} /></label>
            <label className="field">Vitesse max (kWh/h)<input type="number" value={input.battery.max_rate_kwh} onChange={setBat('max_rate_kwh')} /></label>
            <label className="field">Rendement η<input type="number" step="0.01" value={input.battery.efficiency} onChange={setBat('efficiency')} /></label>
            <label className="field">Niveau initial (kWh)<input type="number" value={input.battery.initial_kwh} onChange={setBat('initial_kwh')} /></label>
          </div>
        )}
      </Card>

      {result?.status === 'optimal' && (
        <>
          <div className="stats">
            <Stat label="Coût de la journée" value={`${fmt(result.total_cost, 2)} DT`} />
            <Stat label="Couvert sans réseau" value={`${fmt(result.kpis.solar_share * 100, 0)} %`} />
            <Stat label="Acheté au réseau" value={`${fmt(result.kpis.total_grid_kwh)} kWh`} hint={`pic ${fmt(result.kpis.peak_grid_kwh)} kWh/h`} />
            <Stat label="+1 kWh de batterie" value={`${fmt(result.shadow_prices.battery_capacity, 3)} DT/j`} hint="prix dual de la capacité" />
          </div>

          <Card title="D'où vient l'énergie, heure par heure (kWh)">
            <p className="muted" style={{ marginBottom: 8 }}>Au-dessus de la ligne du besoin : énergie mise en batterie. Zone grise : heures de pointe ({peakPrice} DT/kWh).</p>
            <ResponsiveContainer width="100%" height={320}>
              <ComposedChart data={result.schedule} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barCategoryGap="18%">
                <CartesianGrid stroke={C.rule} vertical={false} />
                {peakHours.length > 0 && <ReferenceArea x1={peakHours[0]} x2={peakHours[peakHours.length - 1]} fill="#f3f3f3" />}
                <XAxis dataKey="hour" tickLine={false} axisLine={{ stroke: C.rule }} tick={{ fill: C.muted, fontSize: 12 }} />
                <YAxis tickLine={false} axisLine={false} tick={{ fill: C.muted, fontSize: 12 }} />
                <Tooltip formatter={(v) => `${fmt(v)} kWh`} labelFormatter={(h) => `${h} h`} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="solar_used" name="Solaire" stackId="e" fill={C.solar} stroke="#fff" strokeWidth={1} />
                <Bar dataKey="discharge" name="Batterie" stackId="e" fill={C.battery} stroke="#fff" strokeWidth={1} />
                <Bar dataKey="grid" name="Réseau" stackId="e" fill={C.grid} stroke="#fff" strokeWidth={1} radius={[3, 3, 0, 0]} />
                <Line dataKey="demand" name="Besoin" type="stepAfter" stroke={C.text} strokeWidth={2} dot={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </Card>

          <div className="grid grid-2">
            <Card title="Niveau de la batterie (kWh)">
              <ResponsiveContainer width="100%" height={220}>
                <LineChart data={result.schedule} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke={C.rule} vertical={false} />
                  <XAxis dataKey="hour" tickLine={false} axisLine={{ stroke: C.rule }} tick={{ fill: C.muted, fontSize: 12 }} />
                  <YAxis tickLine={false} axisLine={false} tick={{ fill: C.muted, fontSize: 12 }} />
                  <ReferenceLine y={input.battery.capacity_kwh} stroke={C.muted} strokeDasharray="4 4" label={{ value: 'capacité', fill: C.muted, fontSize: 11, position: 'insideTopLeft' }} />
                  <Tooltip formatter={(v) => `${fmt(v)} kWh`} labelFormatter={(h) => `${h} h`} />
                  <Line dataKey="battery_level" name="Batterie" stroke={C.battery} strokeWidth={2} dot={{ r: 3 }} />
                </LineChart>
              </ResponsiveContainer>
            </Card>
            <Card title="Coût marginal de l'énergie (DT/kWh)">
              <p className="muted" style={{ marginBottom: 8 }}>Prix dual de la contrainte de besoin : ce que coûte 1 kWh de plus à cette heure. À 0 : énergie gratuite, le bon moment pour produire.</p>
              <ResponsiveContainer width="100%" height={190}>
                <ComposedChart data={result.schedule} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke={C.rule} vertical={false} />
                  <XAxis dataKey="hour" tickLine={false} axisLine={{ stroke: C.rule }} tick={{ fill: C.muted, fontSize: 12 }} />
                  <YAxis tickLine={false} axisLine={false} tick={{ fill: C.muted, fontSize: 12 }} />
                  <Tooltip formatter={(v) => `${v} DT/kWh`} labelFormatter={(h) => `${h} h`} />
                  <Bar dataKey="marginal_cost" name="Coût marginal" fill={C.grid} radius={[3, 3, 0, 0]} />
                </ComposedChart>
              </ResponsiveContainer>
            </Card>
          </div>
        </>
      )}

      {scen && (
        <Card title="Scénarios">
          <Table
            columns={[
              { key: 'description', label: 'Scénario' },
              { key: 'total_cost', label: 'Coût (DT)', num: true, render: (r) => fmt(r.total_cost, 2) },
              { key: 'delta_cost', label: 'Δ vs base', num: true, render: (r) => (r.delta_cost == null ? '—' : `${r.delta_cost > 0 ? '+' : ''}${fmt(r.delta_cost, 2)}`) },
              { key: 'grid_kwh', label: 'Réseau (kWh)', num: true, render: (r) => fmt(r.grid_kwh) },
              { key: 'solar_share', label: 'Sans réseau', num: true, render: (r) => `${fmt(r.solar_share * 100, 0)} %` },
              { key: 'shortage_kwh', label: 'Manque (kWh)', num: true, render: (r) => fmt(r.shortage_kwh) },
            ]}
            rows={scen.comparison.filter((r) => r.status === 'optimal')}
          />
        </Card>
      )}
      <JsonView data={result} />
    </Page>
  )
}
