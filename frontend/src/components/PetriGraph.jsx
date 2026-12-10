// Dessin d'un réseau de Petri (production et pollution).
//
// Entrées :
//   topology  : { places:[{id,name,capacity}], transitions:[{id,name,control}], arcs:[{source,target,weight}] }
//   tokens    : { placeId: nombre }
//   resources : places "ressource" (ex. ENERGY) : pas d'arcs dessinés, coût affiché en ⚡ sur la transition
//   enabled   : ids des transitions tirables (en bleu, cliquables si onFire est donné)
//   highlight : { id, source } dernière transition tirée (couleur selon USER / SIMPLEX / AUTO)
//   badges    : { transitionId: texte } (ex. "×5" du plan optimal)
//   danger    : places qui doivent rester à 0 (rouge si > 0)
//
// Mise en page automatique en couches (gauche → droite) : couche = plus long chemin depuis
// une entrée, puis ordre dans chaque couche par barycentre des voisins (moins de croisements).
import { useMemo } from 'react'

const COL_W = 104
const ROW_H = 74
const PAD_X = 46
const PAD_Y = 34
const R = 19
const TW = 12
const TH = 38

const SOURCE_COLORS = {
  USER: '#257de0',
  SIMPLEX: '#7b3fe4',
  HYBRID_SIMPLEX: '#7b3fe4',
  AUTO: '#f2a600',
  SPOIL: '#c62828',
}

function shortLabel(id) {
  return id.replace(/^T_/, '').replace(/_/g, ' ').slice(0, 22)
}

function layout(topology, resources) {
  const res = new Set(resources)
  const nodes = [
    ...topology.places.filter((p) => !res.has(p.id)).map((p) => ({ ...p, kind: 'place' })),
    ...topology.transitions.map((t) => ({ ...t, kind: 'transition' })),
  ]
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]))
  const edges = topology.arcs.filter((a) => byId[a.source] && byId[a.target])
  const resourceUse = {}
  topology.arcs.forEach((a) => {
    if (res.has(a.source)) resourceUse[a.target] = (resourceUse[a.target] || 0) + a.weight
  })

  const succ = Object.fromEntries(nodes.map((n) => [n.id, []]))
  const pred = Object.fromEntries(nodes.map((n) => [n.id, []]))
  edges.forEach((e) => { succ[e.source].push(e.target); pred[e.target].push(e.source) })

  // Couches : plus long chemin (Kahn). Si un cycle reste, on place les nœuds restants à la suite.
  const indeg = Object.fromEntries(nodes.map((n) => [n.id, pred[n.id].length]))
  const layer = Object.fromEntries(nodes.map((n) => [n.id, 0]))
  const queue = nodes.filter((n) => indeg[n.id] === 0).map((n) => n.id)
  const seen = new Set()
  while (queue.length) {
    const id = queue.shift()
    seen.add(id)
    succ[id].forEach((s) => {
      layer[s] = Math.max(layer[s], layer[id] + 1)
      if (--indeg[s] === 0) queue.push(s)
    })
  }
  nodes.forEach((n) => { if (!seen.has(n.id)) layer[n.id] = Math.max(0, ...pred[n.id].map((p) => layer[p] + 1)) })

  const nLayers = Math.max(...nodes.map((n) => layer[n.id])) + 1
  const layers = Array.from({ length: nLayers }, () => [])
  nodes.forEach((n) => layers[layer[n.id]].push(n.id))

  // Ordre dans chaque couche : barycentre, quelques passes aller-retour
  const pos = {}
  const setPos = () => layers.forEach((L) => L.forEach((id, i) => (pos[id] = i - (L.length - 1) / 2)))
  setPos()
  const bary = (id, nbrs) => (nbrs.length ? nbrs.reduce((s, x) => s + pos[x], 0) / nbrs.length : pos[id])
  for (let pass = 0; pass < 6; pass++) {
    const down = pass % 2 === 0
    const order = down ? layers.slice(1) : layers.slice(0, -1).reverse()
    order.forEach((L) => {
      L.sort((a, b) => bary(a, down ? pred[a] : succ[a]) - bary(b, down ? pred[b] : succ[b]))
      L.forEach((id, i) => (pos[id] = i - (L.length - 1) / 2))
    })
  }

  const maxRows = Math.max(...layers.map((L) => L.length))
  const width = PAD_X * 2 + (nLayers - 1) * COL_W
  const height = PAD_Y * 2 + (maxRows - 1) * ROW_H + 24
  const xy = {}
  layers.forEach((L, li) => L.forEach((id) => {
    xy[id] = { x: PAD_X + li * COL_W, y: PAD_Y + ((maxRows - 1) / 2 + pos[id]) * ROW_H }
  }))
  return { nodes, edges, xy, width, height, resourceUse }
}

function edgePath(a, b, fromKind, toKind) {
  const x1 = a.x + (fromKind === 'place' ? R : TW / 2)
  const x2 = b.x - (toKind === 'place' ? R + 3 : TW / 2 + 3)
  const dx = Math.max(24, (x2 - x1) / 2)
  return `M${x1},${a.y} C${x1 + dx},${a.y} ${x2 - dx},${b.y} ${x2},${b.y}`
}

export default function PetriGraph({ topology, tokens = {}, resources = [], enabled = [], highlight, badges = {}, danger = [], onFire }) {
  const L = useMemo(() => layout(topology, resources), [topology, resources])
  const enabledSet = new Set(enabled)
  const hlColor = highlight
    ? SOURCE_COLORS[highlight.source] || (/spoil/i.test(highlight.name || '') ? SOURCE_COLORS.SPOIL : SOURCE_COLORS.AUTO)
    : null

  return (
    <div className="petri">
      <svg viewBox={`0 0 ${L.width} ${L.height}`} style={{ width: '100%', maxWidth: L.width * 1.25, minWidth: Math.min(L.width, 900), display: 'block', margin: '0 auto' }}>
        <defs>
          <marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">
            <path d="M0,0 L8,4 L0,8 z" fill="#9aa1ab" />
          </marker>
          <marker id="arrow-hl" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">
            <path d="M0,0 L8,4 L0,8 z" fill={hlColor || '#9aa1ab'} />
          </marker>
        </defs>

        {L.edges.map((e, i) => {
          const a = L.xy[e.source], b = L.xy[e.target]
          const kindA = topology.transitions.some((t) => t.id === e.source) ? 'transition' : 'place'
          const kindB = kindA === 'place' ? 'transition' : 'place'
          const hot = highlight && (e.source === highlight.id || e.target === highlight.id)
          return (
            <g key={i}>
              <path d={edgePath(a, b, kindA, kindB)} fill="none"
                stroke={hot ? hlColor : '#c3c8cf'} strokeWidth={hot ? 2.5 : 1.3}
                markerEnd={hot ? 'url(#arrow-hl)' : 'url(#arrow)'} />
              {e.weight > 1 && (
                <text x={(a.x + b.x) / 2} y={(a.y + b.y) / 2 - 5} textAnchor="middle" fontSize="10" fill="#6b7280">{e.weight}</text>
              )}
            </g>
          )
        })}

        {L.nodes.map((n) => {
          const { x, y } = L.xy[n.id]
          if (n.kind === 'place') {
            const v = tokens[n.id] ?? 0
            const bad = danger.includes(n.id) && v > 0
            const ratio = n.capacity ? Math.min(1, v / n.capacity) : 0
            return (
              <g key={n.id}>
                <title>{`${n.name || n.id}\n${v}${n.capacity ? ' / ' + n.capacity : ''}`}</title>
                <circle cx={x} cy={y} r={R} fill="#fff" stroke={bad ? '#c62828' : '#1f2328'} strokeWidth={bad ? 2.5 : 1.5} />
                {ratio > 0 && (
                  <circle cx={x} cy={y} r={R - 4} fill="none" stroke={bad ? '#c62828' : '#257de0'} strokeWidth="3"
                    strokeDasharray={`${ratio * 2 * Math.PI * (R - 4)} 999`} transform={`rotate(-90 ${x} ${y})`} opacity=".35" />
                )}
                <text x={x} y={y + 4} textAnchor="middle" fontSize="12" fontWeight="650" fill={bad ? '#c62828' : '#1f2328'}>{Math.round(v * 10) / 10}</text>
                <text x={x} y={y + R + 13} textAnchor="middle" fontSize="10" fill="#4b5563">{n.id}</text>
              </g>
            )
          }
          const auto = n.control === 'AUTONOMOUS'
          const isEnabled = enabledSet.has(n.id)
          const isHl = highlight?.id === n.id
          const clickable = isEnabled && onFire
          const fill = isHl ? hlColor : isEnabled ? '#257de0' : auto ? '#fff' : '#4b5563'
          return (
            <g key={n.id} onClick={clickable ? () => onFire(n.id) : undefined} style={{ cursor: clickable ? 'pointer' : 'default' }}>
              <title>{`${n.name || n.id}${isEnabled ? '\n(cliquer pour tirer)' : ''}`}</title>
              {isHl && <rect x={x - TW / 2 - 5} y={y - TH / 2 - 5} width={TW + 10} height={TH + 10} rx="5" fill={hlColor} opacity=".2" />}
              <rect x={x - TW / 2} y={y - TH / 2} width={TW} height={TH} rx="2" fill={fill}
                stroke={auto ? '#6b7280' : fill} strokeDasharray={auto ? '3 2' : undefined} strokeWidth="1.3" />
              {L.resourceUse[n.id] ? (
                <text x={x} y={y - TH / 2 - 5} textAnchor="middle" fontSize="9.5" fill="#b07800">⚡{L.resourceUse[n.id]}</text>
              ) : null}
              {badges[n.id] && (
                <g>
                  <rect x={x + 8} y={y - TH / 2 - 14} width={28} height={15} rx="7" fill="#7b3fe4" />
                  <text x={x + 22} y={y - TH / 2 - 3} textAnchor="middle" fontSize="9.5" fill="#fff" fontWeight="600">{badges[n.id]}</text>
                </g>
              )}
              <text x={x} y={y + TH / 2 + 12} textAnchor="middle" fontSize="9" fill="#6b7280">{shortLabel(n.id)}</text>
            </g>
          )
        })}
      </svg>
      <div className="petri-legend">
        <span><svg width="14" height="14"><circle cx="7" cy="7" r="6" fill="#fff" stroke="#1f2328" /></svg> place (jetons)</span>
        <span><svg width="10" height="14"><rect x="2" y="1" width="6" height="12" fill="#4b5563" /></svg> transition</span>
        <span><svg width="10" height="14"><rect x="2" y="1" width="6" height="12" fill="#fff" stroke="#6b7280" strokeDasharray="2 2" /></svg> automatique (horloge)</span>
        <span><svg width="10" height="14"><rect x="2" y="1" width="6" height="12" fill="#257de0" /></svg> tirable{onFire ? ' (cliquer)' : ''}</span>
        <span><svg width="10" height="14"><rect x="2" y="1" width="6" height="12" fill="#7b3fe4" /></svg> choisie par le simplexe</span>
        {resources.length > 0 && <span>⚡n = énergie consommée</span>}
      </div>
    </div>
  )
}
