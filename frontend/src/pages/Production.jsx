// Page PRODUCTION : module MilkProduction
// API : POST /simulations , POST /simulations/{id}/step , GET /simulations/{id}/topology
import { useState } from 'react'
import { call } from '../api.js'
import PetriGraph from '../components/PetriGraph.jsx'
import Player from '../components/Player.jsx'
import { useReplay } from '../components/useReplay.js'
import { Card, ErrorBox, JsonView, Page, Stat, useApi } from '../components/ui.jsx'

const CLIENTS = ['CAFES', 'GROCERS', 'RESTAURANTS', 'BAKERIES']
const CLIENT_LABEL = { CAFES: 'Cafés', GROCERS: 'Épiceries', RESTAURANTS: 'Restaurants', BAKERIES: 'Boulangeries' }

function eventText(e) {
  switch (e.type) {
    case 'CLOCK_JUMP': return `⏱ ${e.from_time} h → ${e.to_time} h`
    case 'AUTO_FIRED': return `⚙ ${e.time} h · auto : ${e.transition_name}`
    case 'ACTION_FIRED': return `${e.source === 'USER' ? '▶ vous' : '✦ simplexe'} · ${e.time} h : ${e.transition_name}`
    case 'WAIT': return `… ${e.time} h · attente`
    case 'DECISION_REQUIRED': return `? ${e.time} h · décision requise`
    case 'TIME_REACHED': return `■ ${e.time} h · fin de la simulation`
    default: return e.type
  }
}

// Une étape d'animation par transition tirée (les événements portent un snapshot de l'état)
function toFrames(events) {
  return events
    .filter((e) => e.snapshot && (e.type === 'ACTION_FIRED' || e.type === 'AUTO_FIRED'))
    .map((e) => ({
      tokens: e.snapshot.tokens,
      time: e.snapshot.global_time,
      highlight: { id: e.transition_id, name: e.transition_name, source: e.type === 'AUTO_FIRED' ? 'AUTO' : e.source },
    }))
}

export default function Production() {
  const [form, setForm] = useState({ mode: 'hybrid', initial_milk: 50, initial_energy: 120, end_time: 15 })
  const [sim, setSim] = useState(null)
  const [topology, setTopology] = useState(null)
  const [log, setLog] = useState([])
  const { loading, error, run } = useApi()
  const replay = useReplay()

  const receive = (r, append) => {
    setSim(r)
    setLog((l) => (append ? [...l, ...r.events] : r.events))
    replay.play(toFrames(r.events))
  }

  const start = () => run(async () => {
    replay.reset()
    const r = await call('production', '/simulations', { method: 'POST', body: form })
    setTopology(await call('production', `/simulations/${r.session_id}/topology`))
    receive(r, false)
  })

  const step = (action) => run(async () => {
    receive(await call('production', `/simulations/${sim.session_id}/step`, { method: 'POST', body: { action } }), true)
  })

  const st = sim?.state
  const busy = loading || replay.playing
  // Pendant l'animation on affiche l'étape en cours, sinon l'état final renvoyé par l'API
  const shown = replay.playing && replay.frame ? replay.frame : { tokens: st?.tokens, time: st?.global_time, highlight: replay.frame?.highlight }
  const canDecide = st?.awaiting_user && !st?.is_finished && !busy
  const enabled = canDecide ? (st.available_decisions || []).map((d) => d.id) : []
  const set = (k) => (e) => setForm({ ...form, [k]: k === 'mode' ? e.target.value : Number(e.target.value) })

  return (
    <Page title="Production" subtitle="Réseau de Petri temporisé : le lait vieillit tout seul (P1 → P2 → P3 → P4 gâché). À chaque décision, le simplexe choisit quoi fabriquer pour maximiser le profit avec zéro gaspillage.">
      <Card title="Paramètres" actions={<button className="primary" onClick={start} disabled={busy}>Démarrer</button>}>
        <div className="row">
          <label className="field">Mode
            <select value={form.mode} onChange={set('mode')}>
              <option value="simplex">Simplexe (tout automatique)</option>
              <option value="simulation">Manuel</option>
              <option value="hybrid">Hybride (manuel + simplexe)</option>
            </select>
          </label>
          <label className="field">Lait initial<input type="number" value={form.initial_milk} onChange={set('initial_milk')} /></label>
          <label className="field">Énergie initiale<input type="number" value={form.initial_energy} onChange={set('initial_energy')} /></label>
          <label className="field">Durée (h)<input type="number" value={form.end_time} onChange={set('end_time')} /></label>
        </div>
      </Card>
      <ErrorBox error={error} />

      {st && topology && (
        <>
          <div className="stats">
            <Stat label="Heure" value={`${shown.time ?? 0} h`} hint={`sur ${form.end_time} h`} />
            <Stat label="Lait gâché (P4)" value={shown.tokens?.P4 ?? 0} hint="doit rester à 0" />
            <Stat label="Énergie restante" value={shown.tokens?.ENERGY ?? 0} hint="unités de 0,1 kWh" />
            <Stat label="Livraisons" value={CLIENTS.reduce((s, c) => s + (shown.tokens?.[c] || 0), 0)}
              hint={CLIENTS.map((c) => `${CLIENT_LABEL[c]} ${shown.tokens?.[c] || 0}`).join(' · ')} />
          </div>

          <Card title="Réseau de Petri" actions={<Player replay={replay} />}>
            <PetriGraph
              topology={topology}
              tokens={shown.tokens}
              resources={['ENERGY']}
              enabled={enabled}
              highlight={shown.highlight}
              danger={['P4']}
              onFire={canDecide ? step : undefined}
            />
          </Card>

          {canDecide && (
            <Card title="Votre décision">
              <div className="row">
                {(st.available_decisions || []).map((d) => (
                  <button key={d.id} onClick={() => step(d.id)}>{d.name}</button>
                ))}
                <button onClick={() => step('WAIT')}>⏭ Attendre (avancer l'horloge)</button>
                {form.mode === 'hybrid' && <button className="ai" onClick={() => step('SIMPLEX')}>✦ Laisser le simplexe décider</button>}
              </div>
            </Card>
          )}
          {st.is_finished && !replay.playing && (
            <Card title="Simulation terminée">
              <p className="muted">
                {(st.tokens?.P4 || 0) === 0 ? '✓ Zéro lait gâché.' : `⚠ ${st.tokens.P4} unités de lait gâché.`}{' '}
                Livraisons : {CLIENTS.map((c) => `${CLIENT_LABEL[c]} ${st.tokens?.[c] || 0}`).join(', ')}.
              </p>
            </Card>
          )}

          <Card title="Journal des événements">
            <div className="log">{log.filter((e) => e.type !== 'DECISION_REQUIRED' || e === log[log.length - 1]).map((e, i) => <div key={i}>{eventText(e)}</div>)}</div>
          </Card>
        </>
      )}
      <JsonView data={st} title="État brut (JSON)" />
    </Page>
  )
}
