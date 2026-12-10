import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { isUp } from '../api.js'
import { Card, Page } from '../components/ui.jsx'

// La chaîne du lait, de la ferme jusqu'au déchet. Énergie et employés sont transverses.
const CHAIN = [
  { to: '/collecte', service: 'collecte', title: 'Collecte', what: 'Tournées des camions dans les fermes', model: 'CVRP (MTZ)' },
  { to: '/melange', service: 'blending', title: 'Mélange', what: 'Quel lait pour quel produit', model: 'PL continue' },
  { to: '/production', service: 'production', title: 'Production', what: 'Transformation au fil du temps', model: 'Petri temporisé + simplexe' },
  { to: '/pollution', service: 'pollution', title: 'Pollution', what: 'Valoriser le lait gâché', model: 'Petri + MILP' },
]
const SUPPORT = [
  { to: '/energie', service: 'energy', title: 'Énergie', what: 'Solaire, réseau ou batterie, heure par heure', model: 'PL multi-période' },
  { to: '/employes', service: 'workforce', title: 'Employés', what: 'Effectifs et rotations 24/7', model: 'MILP' },
]

async function workforceUp() {
  try {
    return (await fetch('/workforce/_stcore/health')).ok
  } catch {
    return false
  }
}

function Status({ up }) {
  const color = up == null ? '#9ca3af' : up ? 'var(--ok)' : 'var(--danger)'
  const text = up == null ? '…' : up ? 'en ligne' : 'hors ligne'
  return <span className="badge"><span className="dot" style={{ background: color }} />{text}</span>
}

function Step({ s, up }) {
  return (
    <Link to={s.to} className="chain-step">
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <strong>{s.title}</strong>
        <Status up={up} />
      </div>
      <span className="muted">{s.what}</span>
      <span style={{ fontSize: 12, color: 'var(--accent)' }}>{s.model}</span>
    </Link>
  )
}

export default function Overview() {
  const [status, setStatus] = useState({})

  useEffect(() => {
    let alive = true
    const check = async () => {
      const names = ['collecte', 'blending', 'production', 'pollution', 'energy']
      const res = await Promise.all(names.map(isUp))
      const wf = await workforceUp()
      if (alive) setStatus({ ...Object.fromEntries(names.map((n, i) => [n, res[i]])), workforce: wf })
    }
    check()
    const id = setInterval(check, 10000)
    return () => { alive = false; clearInterval(id) }
  }, [])

  return (
    <Page
      title="Zero-Waste B2B Dairy Micro-Hub"
      subtitle="Un micro-hub laitier qui maximise son profit sans jamais jeter de lait ni de petit-lait. Chaque étape est un problème de recherche opérationnelle."
    >
      <Card title="La chaîne du lait">
        <div className="chain">
          {CHAIN.map((s, i) => (
            <div key={s.to} style={{ display: 'contents' }}>
              <Step s={s} up={status[s.service]} />
              {i < CHAIN.length - 1 && <span className="chain-arrow">→</span>}
            </div>
          ))}
        </div>
      </Card>

      <Card title="Modules transverses">
        <div className="chain">
          {SUPPORT.map((s) => <Step key={s.to} s={s} up={status[s.service]} />)}
        </div>
      </Card>

      {/* TODO (pipeline) : bouton "Lancer une journée complète" qui appelle /api/pipeline/run
          et affiche le résultat de chaque étape. À ajouter si le temps le permet. */}
    </Page>
  )
}
