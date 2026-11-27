import { useEffect, useState } from 'react'
import { createPuzzle, getTopics } from './api'
import { navigate } from './router'
import type { Difficulty, Size, Topic } from './types'

const SIZES: { id: Size; label: string; dims: string }[] = [
  { id: 'small', label: 'Mala', dims: '10 × 9' },
  { id: 'medium', label: 'Srednja', dims: '13 × 10' },
  { id: 'large', label: 'Velika', dims: '16 × 12' },
]
const DIFFS: { id: Difficulty; label: string }[] = [
  { id: 'easy', label: 'Lako' },
  { id: 'medium', label: 'Srednje' },
  { id: 'hard', label: 'Teško' },
]

const PREF_KEY = 'skandi:prefs'

function loadPrefs() {
  try { return JSON.parse(localStorage.getItem(PREF_KEY) || '{}') } catch { return {} }
}

export function Home() {
  const prefs = loadPrefs()
  const [topics, setTopics] = useState<Topic[]>([])
  const [topic, setTopic] = useState<string | null>(prefs.topic ?? null)
  const [size, setSize] = useState<Size>(prefs.size ?? 'medium')
  const [difficulty, setDifficulty] = useState<Difficulty>(prefs.difficulty ?? 'medium')
  const [solution, setSolution] = useState<boolean>(prefs.solution ?? true)
  const [busy, setBusy] = useState(false)
  const [wait, setWait] = useState(0)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getTopics().then((r) => setTopics(r.topics)).catch((e) => setError(e.message))
  }, [])

  const start = async () => {
    setBusy(true)
    setError(null)
    setWait(0)
    try {
      localStorage.setItem(PREF_KEY, JSON.stringify({ topic, size, difficulty, solution }))
    } catch { /* ignore */ }
    try {
      const code = await createPuzzle({ topic, size, difficulty, solution }, setWait)
      navigate(`/p/${code}`)
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <div className="home">
      <section className="hero">
        <h1>Izaberite temu.<br />Skandinavka je spremna za par sekundi.</h1>
        <p>Rješavajte na mobitelu ili računaru, ili je odštampajte s rješenjem na drugoj strani. Svaka mreža je nova.</p>
      </section>

      <section aria-labelledby="t-topics">
        <h2 id="t-topics" className="section-title">Tema</h2>
        <div className="topics">
          <button className={`topic${topic === null ? ' is-on' : ''}`} onClick={() => setTopic(null)} aria-pressed={topic === null}>
            <span className="topic-name">Opća</span>
            <span className="topic-desc">Mješavina svih oblasti, bez posebne teme.</span>
          </button>
          {topics.map((t) => (
            <button key={t.slug} className={`topic${topic === t.slug ? ' is-on' : ''}`}
                    onClick={() => setTopic(t.slug)} aria-pressed={topic === t.slug}>
              <span className="topic-name">{t.name}</span>
              <span className="topic-desc">{t.description}</span>
            </button>
          ))}
        </div>
      </section>

      <section className="options" aria-label="Postavke">
        <div className="opt">
          <h2 className="section-title">Veličina</h2>
          <div className="seg" role="radiogroup" aria-label="Veličina">
            {SIZES.map((s) => (
              <button key={s.id} role="radio" aria-checked={size === s.id}
                      className={size === s.id ? 'is-on' : ''} onClick={() => setSize(s.id)}>
                {s.label}<small>{s.dims}</small>
              </button>
            ))}
          </div>
        </div>
        <div className="opt">
          <h2 className="section-title">Težina</h2>
          <div className="seg" role="radiogroup" aria-label="Težina">
            {DIFFS.map((d) => (
              <button key={d.id} role="radio" aria-checked={difficulty === d.id}
                      className={difficulty === d.id ? 'is-on' : ''} onClick={() => setDifficulty(d.id)}>
                {d.label}
              </button>
            ))}
          </div>
        </div>
        <div className="opt">
          <h2 className="section-title">Skriveno rješenje</h2>
          <label className="switch">
            <input type="checkbox" checked={solution} onChange={(e) => setSolution(e.target.checked)} />
            <span>{solution ? 'Uključeno' : 'Isključeno'}</span>
          </label>
        </div>
      </section>

      <div className="cta">
        <button className="btn btn-accent btn-big" onClick={start} disabled={busy}>
          {busy ? (wait >= 3 ? `Slažemo mrežu… ${wait}s` : 'Slažemo mrežu…') : 'Napravi skandinavku'}
        </button>
        {busy && wait >= 8 && <p className="hint">Velike mreže ponekad traže koju sekundu više.</p>}
        {error && <p className="error" role="alert">{error}</p>}
      </div>
    </div>
  )
}
