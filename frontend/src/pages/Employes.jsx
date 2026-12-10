// Page EMPLOYÉS : l'application Streamlit est intégrée telle quelle (iframe via Nginx /workforce/).
import { useEffect, useState } from 'react'
import { Card, Page } from '../components/ui.jsx'

export default function Employes() {
  const [up, setUp] = useState(null)

  useEffect(() => {
    fetch('/workforce/_stcore/health').then((r) => setUp(r.ok)).catch(() => setUp(false))
  }, [])

  return (
    <Page title="Employés : effectifs et rotations 24/7" subtitle="Nombre minimal d'employés, meilleure rotation de 7 jours, heures supplémentaires ou embauches (MILP).">
      {up === false && (
        <Card title="Module non démarré">
          <p className="muted">L'application Streamlit des employés ne répond pas. Vérifier que le service <code>workforce</code> est activé dans <code>docker-compose.yml</code> (dossier et fichier Streamlit).</p>
        </Card>
      )}
      {up && <iframe className="iframe" src="/workforce/" title="Planification des employés" />}
    </Page>
  )
}
