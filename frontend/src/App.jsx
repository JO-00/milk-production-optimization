import { NavLink, Route, Routes } from 'react-router-dom'
import Overview from './pages/Overview.jsx'
import Collecte from './pages/Collecte.jsx'
import CollecteFraicheur from './pages/CollecteFraicheur.jsx'
import Melange from './pages/Melange.jsx'
import Production from './pages/Production.jsx'
import Pollution from './pages/Pollution.jsx'
import Energie from './pages/Energie.jsx'
import Employes from './pages/Employes.jsx'

const NAV = [
  { to: '/', label: "Vue d'ensemble", icon: '◎' },
  { to: '/collecte', label: 'Collecte', icon: '🚚' },
  { to: '/collecte-fraicheur', label: 'Collecte fraîcheur', icon: '🥛' },
  { to: '/melange', label: 'Mélange', icon: '⚗' },
  { to: '/production', label: 'Production', icon: '🏭' },
  { to: '/pollution', label: 'Pollution', icon: '♻' },
  { to: '/energie', label: 'Énergie', icon: '⚡' },
  { to: '/employes', label: 'Employés', icon: '👥' },
]

export default function App() {
  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <strong>Dairy Micro-Hub</strong>
          <span className="muted">Zero-Waste · RO</span>
        </div>
        <nav>
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === '/'} className="nav-link">
              <span className="nav-icon">{n.icon}</span>
              {n.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="content">
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/collecte" element={<Collecte />} />
          <Route path="/collecte-fraicheur" element={<CollecteFraicheur />} />
          <Route path="/melange" element={<Melange />} />
          <Route path="/production" element={<Production />} />
          <Route path="/pollution" element={<Pollution />} />
          <Route path="/energie" element={<Energie />} />
          <Route path="/employes" element={<Employes />} />
        </Routes>
      </main>
    </div>
  )
}
