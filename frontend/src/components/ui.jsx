// Petits composants partagés par toutes les pages.
import { useState } from 'react'

export function Page({ title, subtitle, children }) {
  return (
    <div className="page">
      <header className="page-head">
        <h1>{title}</h1>
        {subtitle && <p className="muted">{subtitle}</p>}
      </header>
      {children}
    </div>
  )
}

export function Card({ title, children, actions }) {
  return (
    <section className="card">
      {(title || actions) && (
        <div className="card-head">
          {title && <h2>{title}</h2>}
          {actions && <div className="row">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  )
}

export function Stat({ label, value, hint }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {hint && <div className="stat-hint">{hint}</div>}
    </div>
  )
}

export function ErrorBox({ error }) {
  if (!error) return null
  return <div className="error">⚠ {String(error.message || error)}</div>
}

// Affiche la réponse brute : pratique tant que la page n'est pas finie.
export function JsonView({ data, title = 'Réponse brute (JSON)' }) {
  const [open, setOpen] = useState(false)
  if (data == null) return null
  return (
    <div className="json">
      <button className="link" onClick={() => setOpen(!open)}>{open ? '▾' : '▸'} {title}</button>
      {open && <pre>{JSON.stringify(data, null, 2)}</pre>}
    </div>
  )
}

// Hook pour un appel API avec état de chargement et d'erreur.
export function useApi() {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  async function run(fn) {
    setLoading(true)
    setError(null)
    try {
      return await fn()
    } catch (e) {
      setError(e)
    } finally {
      setLoading(false)
    }
  }
  return { loading, error, run }
}

export function Table({ columns, rows }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>{columns.map((c) => <th key={c.key} className={c.num ? 'num' : ''}>{c.label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {columns.map((c) => (
                <td key={c.key} className={c.num ? 'num' : ''}>{c.render ? c.render(r) : r[c.key]}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
