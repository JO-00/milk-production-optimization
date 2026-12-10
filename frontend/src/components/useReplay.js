// Rejoue une liste d'étapes une par une (animation), avec vitesse réglable.
// frames : [{ tokens, highlight, label, time }]
import { useEffect, useRef, useState } from 'react'

export function useReplay() {
  const [frame, setFrame] = useState(null)       // étape affichée
  const [playing, setPlaying] = useState(false)
  const [progress, setProgress] = useState({ done: 0, total: 0 })
  const [speed, setSpeed] = useState(1)          // 1 = 450 ms par étape
  const queue = useRef([])
  const last = useRef(null)

  useEffect(() => {
    if (!playing) return
    const id = setInterval(() => {
      const next = queue.current.shift()
      if (!next) { setPlaying(false); return }
      last.current = next
      setFrame(next)
      setProgress((p) => ({ ...p, done: p.done + 1 }))
    }, 450 / speed)
    return () => clearInterval(id)
  }, [playing, speed])

  function play(frames) {
    if (!frames.length) return
    queue.current = [...frames]
    setProgress({ done: 0, total: frames.length })
    setPlaying(true)
  }

  function skip() {
    const end = queue.current[queue.current.length - 1]
    queue.current = []
    if (end) { last.current = end; setFrame(end) }
    setProgress((p) => ({ ...p, done: p.total }))
    setPlaying(false)
  }

  function reset() {
    queue.current = []
    setFrame(null)
    setPlaying(false)
    setProgress({ done: 0, total: 0 })
  }

  return { frame, playing, progress, speed, setSpeed, play, skip, reset }
}
