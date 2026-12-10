// Page POLLUTION : module Pollution
// API : GET /sim/topology , POST /sim/init , /sim/step , /sim/plan , /sim/run-auto
import { useState } from 'react'
import { call } from '../api.js'
import PetriGraph from '../components/PetriGraph.jsx'
import Player from '../components/Player.jsx'
import { useReplay } from '../components/useReplay.js'
import { Card, ErrorBox, JsonView, Page, Stat, useApi } from '../components/ui.jsx'

const BAD = ['wastewater', 'direct_discharge']          // destinations pénalisées
const GOOD = ['animal_feed', 'land_applied', 'industrial_fat']
const STOP = {
  no_available_transitions: 'plus aucune transition possible',
  simplex_no_beneficial_transition: "plus aucune action rentable pour le simplexe",
  max_steps_reached: "nombre d'étapes max atteint",
}

export default function Pollution() {
  const [topology, setTopology] = useState(null)
  const [sim, setSim] = useState(null) // { tokens, capacities, available_transitions }
  const [plan, setPlan] = useState(null)
  const [auto, setAuto] = useState(null)
  const [last, setLast] = useState(null)
  const { loading, error, run } = useApi()
  const replay = useReplay()

  const init = () => run(async () => {
    replay.reset()
    const [topo, r] = await Promise.all([
      call('pollution', '/sim/topology'),
      call('pollution', '/sim/init', { method: 'POST', body: {} }),
    ])
    setTopology(topo); setSim(r); setPlan(null); setAuto(null); setLast(null)
  })
  const fire = (transition_id) => run(async () => {
    const r = await call('pollution', '/sim/step', { method: 'POST', body: { tokens: sim.tokens, transition_id } })
    setSim({ ...sim, ...r }); setPlan(null); setAuto(null)
    setLast({ id: transition_id, source: 'USER', energy: r.energy_cost })
  })
  const computePlan = () => run(async () => {
    setPlan(await call('pollution', '/sim/plan', { method: 'POST', body: { tokens: sim.tokens } }))
  })
  const runAuto = () => run(async () => {
    const r = await call('pollution', '/sim/run-auto', { method: 'POST', body: { tokens: sim.tokens, mode: 'simplex', max_steps: 50 } })
    setAuto(r); setPlan(null)
    setSim({ ...sim, tokens: r.tokens, capacities: r.capacities, available_transitions: r.available_transitions })
    replay.play(r.history.map((h) => ({ tokens: h.tokens, label: `étape ${h.step}`, highlight: { id: h.transition_id, source: 'SIMPLEX' } })))
  })

  const busy = loading || replay.playing
  const shownTokens = replay.playing && replay.frame ? replay.frame.tokens : sim?.tokens
  const highlight = replay.frame?.highlight || (last ? { id: last.id, source: last.source } : null)
  const badges = plan ? Object.fromEntries(Object.entries(plan.optimal_plan || {}).map(([k, v]) => [k, `×${v}`])) : {}
  const sum = (ids) => ids.reduce((s, id) => s + (shownTokens?.[id] || 0), 0)

  return (
    <Page title="Pollution : lait gâché" subtitle="Si du lait se gâte malgré tout, où l'envoyer ? Réseau de Petri + MILP : alimentation animale, épandage ou récupération de matière grasse plutôt que les eaux usées ou le rejet direct.">
      <Card
        title="Simulation"
        actions={<>
          <button className="primary" onClick={init} disabled={busy}>{sim ? 'Réinitialiser' : 'Initialiser'}</button>
          {sim && <button className="ai" onClick={computePlan} disabled={busy}>✦ Plan optimal (MILP)</button>}
          {sim && <button onClick={runAuto} disabled={busy}>▶▶ Pilote automatique</button>}
        </>}
      >
        <ErrorBox error={error} />
        {!sim && <p className="muted">Cliquer sur « Initialiser » pour charger la configuration par défaut.</p>}
        {sim && topology && (
          <>
            <div className="stats" style={{ marginBottom: 14 }}>
              <Stat label="Lait gâché restant" value={shownTokens?.wasted_milk ?? 0} />
              <Stat label="Énergie restante" value={shownTokens?.energy_reserve ?? 0} />
              <Stat label="Valorisé" value={sum(GOOD)} hint="aliment, épandage, graisse" />
              <Stat label="Rejeté" value={sum(BAD)} hint="eaux usées, rejet direct" />
            </div>
            <PetriGraph
              topology={topology}
              tokens={shownTokens}
              resources={['energy_reserve']}
              enabled={busy ? [] : sim.available_transitions}
              highlight={highlight}
              badges={badges}
              danger={BAD}
              onFire={busy ? undefined : fire}
            />
            <div style={{ marginTop: 10 }}><Player replay={replay} /></div>
          </>
        )}
      </Card>

      {sim && (
        <Card title="Transitions disponibles">
          <div className="row">
            {sim.available_transitions.length === 0 && <span className="muted">Aucune transition possible.</span>}
            {sim.available_transitions.map((t) => (
              <button key={t} onClick={() => fire(t)} disabled={busy}
                style={plan?.recommended_transition === t ? { borderColor: '#7b3fe4', color: '#7b3fe4', fontWeight: 600 } : {}}>
                {t}{plan?.optimal_plan?.[t] ? ` ×${plan.optimal_plan[t]}` : ''}
              </button>
            ))}
          </div>
          {last?.energy != null && <p className="muted" style={{ marginTop: 10 }}>Dernier tir ({last.id}) : {last.energy} unités d'énergie</p>}
          {plan && (
            <p className="muted" style={{ marginTop: 10 }}>
              Plan du solveur : {Object.entries(plan.optimal_plan || {}).map(([k, v]) => `${k} ×${v}`).join(', ') || 'rien de rentable'}.
              {' '}Prochaine action recommandée : <strong>{plan.recommended_transition || '—'}</strong>
            </p>
          )}
          {auto && !replay.playing && (
            <p className="muted" style={{ marginTop: 10 }}>
              Pilote automatique : {auto.steps_executed} étapes, arrêt car {STOP[auto.stop_reason] || auto.stop_reason}.
            </p>
          )}
        </Card>
      )}
      <JsonView data={auto || plan || sim} />
    </Page>
  )
}
