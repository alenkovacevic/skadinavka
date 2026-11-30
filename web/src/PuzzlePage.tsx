import { useEffect, useState } from 'react'
import { createPuzzle, getPuzzle } from './api'
import { Player } from './player/Player'
import { rememberClues } from './seenClues'
import { navigate } from './router'
import type { Puzzle } from './types'

export function PuzzlePage({ code }: { code: string }) {
  const [puzzle, setPuzzle] = useState<Puzzle | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)

  useEffect(() => {
    setPuzzle(null)
    setError(null)
    getPuzzle(code)
      .then((p) => { setPuzzle(p); rememberClues(p); document.title = `${p.title} · Skandinavka` })
      .catch(() => setError('Ova skandinavka ne postoji ili je link pogrešan.'))
  }, [code])

  const onNew = async () => {
    if (!puzzle) return
    setCreating(true)
    try {
      const o = puzzle.options
      const next = await createPuzzle({ topic: o.topic, size: o.size, difficulty: o.difficulty, solution: o.solution })
      navigate(`/p/${next}`)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setCreating(false)
    }
  }

  if (error) {
    return (
      <div className="empty">
        <p>{error}</p>
        <button className="btn btn-primary" onClick={() => navigate('/')}>Na početnu</button>
      </div>
    )
  }
  if (!puzzle) return <div className="empty"><p>Učitavam…</p></div>
  return <Player key={puzzle.code} puzzle={puzzle} onNew={onNew} creating={creating} />
}
