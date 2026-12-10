// Barre de lecture commune (production et pollution).
export default function Player({ replay }) {
  const { playing, progress, speed, setSpeed, skip } = replay
  if (!progress.total) return null
  return (
    <div className="player">
      <span>{playing ? '▶ Lecture' : '■ Terminé'} · étape {progress.done} / {progress.total}</span>
      <div className="progress"><div style={{ width: `${(100 * progress.done) / progress.total}%` }} /></div>
      <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
        <option value={0.5}>×0,5</option>
        <option value={1}>×1</option>
        <option value={2}>×2</option>
        <option value={5}>×5</option>
      </select>
      {playing && <button onClick={skip}>Aller à la fin</button>}
    </div>
  )
}
