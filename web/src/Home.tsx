import { useEffect, useMemo, useState } from 'react'
import { createPuzzle, getTopics } from './api'
import { Grid } from './player/Grid'
import { buildModel } from './player/model'
import { navigate } from './router'
import { SAMPLE_PUZZLE } from './samplePuzzle'
import type { Difficulty, Size, Topic } from './types'

const SIZES: { id: Size; label: string; dims: string }[] = [
  { id: 'small', label: 'Mala', dims: '9×10' },
  { id: 'medium', label: 'Srednja', dims: '10×13' },
  { id: 'large', label: 'Velika', dims: '12×16' },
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

/** "1 pojam", "3 pojma", "12 pojmova" */
function pojmova(n: number) {
  const d = n % 10
  const dd = n % 100
  const word = d === 1 && dd !== 11 ? 'pojam' : d >= 2 && d <= 4 && (dd < 12 || dd > 14) ? 'pojma' : 'pojmova'
  return `${n.toLocaleString('bs')} ${word}`
}

/** The example grid: half the words filled in, one word in progress. */
function SamplePreview() {
  const sample = useMemo(() => {
    const m = buildModel(SAMPLE_PUZZLE)
    const entries = Array(m.W * m.H).fill('') as string[]
    m.wordCells.forEach((cells, k) => { if (k % 4 < 2) cells.forEach((i) => { entries[i] = m.answers[i] }) })
    const word = Math.min(6, m.wordCells.length - 1)
    const cells = m.wordCells[word]
    cells.forEach((i, j) => { entries[i] = j < 2 ? m.answers[i] : '' })
    return { m, entries, word, sel: cells[Math.min(2, cells.length - 1)] }
  }, [])
  const none = useMemo(() => new Set<number>(), [])
  const revealed = useMemo(() => Array(sample.m.W * sample.m.H).fill(false) as boolean[], [sample])
  return (
    <div className="panel preview" aria-label="Primjer mreže">
      <div className="preview-head">
        <strong>Primjer mreže</strong>
        <span>Mala · {sample.m.W} × {sample.m.H} · u toku</span>
      </div>
      <div aria-hidden="true">
        <Grid m={sample.m} entries={sample.entries} revealed={revealed} wrong={none} sel={sample.sel}
              activeWord={sample.word} onCell={() => {}} />
      </div>
      <div className="legend">
        <span><i className="lg-clue" aria-hidden="true" />Polje s pojmom</span>
        <span><i className="lg-word" aria-hidden="true" />Odabrana riječ</span>
        <span><i className="lg-num" aria-hidden="true">1</i>Slovo rješenja</span>
      </div>
    </div>
  )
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
    document.title = 'Skandinavka'
    getTopics()
      .then((r) => {
        setTopics(r.topics)
        // a theme saved before the themes were regrouped no longer exists: fall back to Opća
        setTopic((t) => (t !== null && !r.topics.some((x) => x.slug === t) ? null : t))
      })
      .catch((e) => setError(e.message))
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

  const topicName = topic === null ? 'Opća' : topics.find((t) => t.slug === topic)?.name ?? ''
  const sizeRow = SIZES.find((s) => s.id === size)!
  const diffRow = DIFFS.find((d) => d.id === difficulty)!
  const summary = [topicName, `${sizeRow.label} ${sizeRow.dims}`, diffRow.label, solution && 's rješenjem']
    .filter(Boolean).join(' · ')

  return (
    <>
      <div className="home">
        <section className="home-main" aria-labelledby="h-home">
          <div className="hero">
            <h1 id="h-home">Skandinavka po vašem izboru, složena za nekoliko sekundi.</h1>
            <p>Izaberite temu, veličinu i težinu. Rješavajte u pregledniku ili odštampajte mrežu s rješenjem na drugoj strani.</p>
          </div>

          <div className="panel form">
            <fieldset className="field">
              <legend className="field-label">Tema</legend>
              <div className="topics">
                <button type="button" className={`topic${topic === null ? ' is-on' : ''}`}
                        onClick={() => setTopic(null)} aria-pressed={topic === null}>
                  <span className="topic-name">Opća</span>
                  <span className="topic-count">Sve oblasti</span>
                </button>
                {topics.map((t) => (
                  <button key={t.slug} type="button" className={`topic${topic === t.slug ? ' is-on' : ''}`}
                          onClick={() => setTopic(t.slug)} aria-pressed={topic === t.slug} title={t.description}>
                    <span className="topic-name">{t.name}</span>
                    <span className="topic-count">{pojmova(t.words)}</span>
                  </button>
                ))}
              </div>
            </fieldset>

            <div className="options">
              <div className="field">
                <span className="field-label" id="l-size">Veličina</span>
                <div className="seg" role="radiogroup" aria-labelledby="l-size">
                  {SIZES.map((s) => (
                    <button key={s.id} type="button" role="radio" aria-checked={size === s.id}
                            className={size === s.id ? 'is-on' : ''} onClick={() => setSize(s.id)}>
                      {s.label}<small>{s.dims}</small>
                    </button>
                  ))}
                </div>
              </div>
              <div className="field">
                <span className="field-label" id="l-diff">Težina</span>
                <div className="seg" role="radiogroup" aria-labelledby="l-diff">
                  {DIFFS.map((d) => (
                    <button key={d.id} type="button" role="radio" aria-checked={difficulty === d.id}
                            className={difficulty === d.id ? 'is-on' : ''} onClick={() => setDifficulty(d.id)}>
                      {d.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="field">
                <span className="field-label" id="l-sol">Skriveno rješenje</span>
                <button type="button" className="switch" role="switch" aria-checked={solution}
                        aria-labelledby="l-sol" onClick={() => setSolution((v) => !v)}>
                  <span className="switch-track" aria-hidden="true"><span className="switch-knob" /></span>
                  {solution ? 'Uključeno' : 'Isključeno'}
                </button>
              </div>
            </div>

            <div className="cta">
              <button type="button" className="btn btn-primary btn-lg" onClick={start} disabled={busy}>
                {busy ? (wait >= 3 ? `Slažemo mrežu… ${wait}s` : 'Slažemo mrežu…') : 'Napravi skandinavku'}
              </button>
              {!busy && !error && <span className="cta-note">{summary}</span>}
              {busy && wait >= 8 && <p className="hint">Velike mreže ponekad traže koju sekundu više.</p>}
              {error && <p className="error" role="alert">{error}</p>}
            </div>
          </div>
        </section>

        <aside className="home-aside">
          <SamplePreview />
        </aside>
      </div>

      <div className="facts">
        <div>
          <h2>Bez računa</h2>
          <p>Ne treba registracija. Napredak se čuva samo u vašem pregledniku.</p>
        </div>
        <div>
          <h2>Spremna za štampu</h2>
          <p>Mreža na prvoj strani A4, rješenje na drugoj.</p>
        </div>
        <div>
          <h2>Pisana za bosanski</h2>
          <p>LJ, NJ i DŽ zauzimaju jedno polje, kao u novinskim skandinavkama.</p>
        </div>
      </div>
    </>
  )
}
