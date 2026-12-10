// Client API commun. Règle : call('energy', '/energy/solve') → /api/energy/energy/solve
// → Nginx (ou Vite en dev) enlève "/api/energy" → http://energy:8000/energy/solve
//
// Le chemin est donc EXACTEMENT celui de la doc Swagger du service.

export const SERVICES = {
  collecte:   { label: 'Collecte',   base: '/api/collecte' },
  fraicheur:  { label: 'Collecte fraîcheur', base: '/api/fraicheur' },
  blending:   { label: 'Mélange',    base: '/api/blending' },
  production: { label: 'Production', base: '/api/production' },
  pollution:  { label: 'Pollution',  base: '/api/pollution' },
  energy:     { label: 'Énergie',    base: '/api/energy' },
}

export async function call(service, path, { method = 'GET', body } = {}) {
  const res = await fetch(SERVICES[service].base + path, {
    method,
    headers: body !== undefined ? { 'Content-Type': 'application/json' } : {},
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const d = data?.detail
    const msg = !d ? `HTTP ${res.status}` : typeof d === 'string' ? d : JSON.stringify(d)
    throw new Error(`${SERVICES[service].label} : ${msg}`)
  }
  return data
}

// Un service FastAPI expose toujours /openapi.json : on s'en sert comme test "en ligne ?"
export async function isUp(service) {
  try {
    const r = await fetch(SERVICES[service].base + '/openapi.json')
    return r.ok
  } catch {
    return false
  }
}
