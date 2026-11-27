import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { reportClue } from '../api'
import type { Dir, Puzzle } from '../types'
import { LETTERS } from '../types'
import { Grid } from './Grid'
import { Keyboard } from './Keyboard'
import { buildModel, describeClue, dirOfWord, wordAt } from './model'

interface Saved {
  entries: string[]
  revealed: boolean[]
  elapsed: number
  finished: boolean
}

const storeKey = (code: string) => `skandi:v1:${code}`

function load(code: string, n: number): Saved {
  try {
    const raw = localStorage.getItem(storeKey(code))
    if (raw) {
      const s = JSON.parse(raw) as Saved
      if (s.entries?.length === n) return s
    }
  } catch { /* storage unavailable */ }
  return { entries: Array(n).fill(''), revealed: Array(n).fill(false), elapsed: 0, finished: false }
}

function fmtTime(s: number) {
  const m = Math.floor(s / 60)
  return `${m}:${String(s % 60).padStart(2, '0')}`
}

const REASONS = ['Netačan trag', 'Nejasan trag', 'Pravopisna greška', 'Uvredljivo']

interface Props {
  puzzle: Puzzle
  onNew: () => void
  creating: boolean
}

export function Player({ puzzle, onNew, creating }: Props) {
  const m = useMemo(() => buildModel(puzzle), [puzzle])
  const n = m.W * m.H
  const initial = useMemo(() => load(puzzle.code, n), [puzzle.code, n])
  const [entries, setEntries] = useState<string[]>(initial.entries)
  const [revealed, setRevealed] = useState<boolean[]>(initial.revealed)
  const [elapsed, setElapsed] = useState(initial.elapsed)
  const [finished, setFinished] = useState(initial.finished)
  const [showDone, setShowDone] = useState(false)
  const [wrong, setWrong] = useState<Set<number>>(new Set())
  const [sel, setSel] = useState<number>(() => {
    const first = puzzle.clues[0]
    return first ? first.row * m.W + first.col : m.letterCells[0]
  })
  const [dir, setDir] = useState<Dir>(puzzle.clues[0]?.dir ?? 'right')
  const [timerHidden, setTimerHidden] = useState(false)
  const [kbOpen, setKbOpen] = useState(() => window.matchMedia('(pointer: coarse)').matches)
  const [zoom, setZoom] = useState(1)
  const [reportOpen, setReportOpen] = useState(false)
  const [toast, setToast] = useState<string | null>(null)
  const lastTyped = useRef<number | null>(null)
  // Latest values for keyboard handlers, so fast typing never sees stale state.
  const entriesRef = useRef(entries)
  entriesRef.current = entries
  const selRef = useRef(sel)
  selRef.current = sel
  const scrollRef = useRef<HTMLDivElement>(null)

  const word = wordAt(m, sel, dir)
  const clue = word !== undefined ? puzzle.clues[word] : undefined

  // persist progress
  useEffect(() => {
    try {
      localStorage.setItem(storeKey(puzzle.code), JSON.stringify({ entries, revealed, elapsed, finished }))
    } catch { /* storage unavailable */ }
  }, [puzzle.code, entries, revealed, elapsed, finished])

  // timer: runs while the page is visible and the puzzle is not finished
  useEffect(() => {
    if (finished) return
    const t = setInterval(() => {
      if (document.visibilityState === 'visible') setElapsed((e) => e + 1)
    }, 1000)
    return () => clearInterval(t)
  }, [finished])

  // finished?
  useEffect(() => {
    if (finished) return
    if (m.letterCells.every((i) => entries[i] === m.answers[i])) {
      setFinished(true)
      setShowDone(true)
    }
  }, [entries, finished, m])

  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(null), 2600)
    return () => clearTimeout(t)
  }, [toast])

  // keep the selected cell visible when zoomed in
  useEffect(() => {
    if (zoom === 1 || !scrollRef.current) return
    const el = scrollRef.current
    const r = Math.floor(sel / m.W)
    const c = sel % m.W
    const cw = el.scrollWidth / m.W
    const ch = el.scrollHeight / m.H
    el.scrollTo({ left: c * cw - el.clientWidth / 2 + cw / 2, top: r * ch - el.clientHeight / 2 + ch / 2, behavior: 'smooth' })
  }, [sel, zoom, m.W, m.H])

  const select = useCallback((i: number, d: Dir) => {
    setSel(i)
    setDir(d)
    lastTyped.current = null
  }, [])

  const onCell = useCallback((i: number) => {
    const kind = puzzle.cells[i]
    if (kind === 'C') {
      const cc = m.clueCells.get(i)
      if (!cc) return
      const options = [cc.right, cc.down].filter((x): x is number => x !== undefined)
      const current = options.indexOf(word ?? -1)
      const next = options[(current + 1) % options.length]
      const c = puzzle.clues[next]
      select(c.row * m.W + c.col, c.dir)
      return
    }
    if (kind !== 'L') return
    const words = m.cellWords[i]
    if (i === sel) {
      const other: Dir = dir === 'right' ? 'down' : 'right'
      if (words[other] !== undefined) select(i, other)
      return
    }
    select(i, words[dir] !== undefined ? dir : dir === 'right' ? 'down' : 'right')
  }, [puzzle, m, sel, dir, word, select])

  const moveInWord = useCallback((delta: number) => {
    const cur = selRef.current
    const w = wordAt(m, cur, dir)
    if (w === undefined) return
    const cells = m.wordCells[w]
    const k = cells.indexOf(cur)
    const next = cells[Math.min(cells.length - 1, Math.max(0, k + delta))]
    selRef.current = next
    setSel(next)
  }, [m, dir])

  const typeLetter = useCallback((t: string) => {
    if (finished) return
    // Physical keyboard: L+J, N+J, D+Ž become one digraph cell when the answer cell is one.
    const prev = lastTyped.current
    const cur = entriesRef.current
    if (prev !== null && cur[prev] && m.answers[prev] === cur[prev] + t && m.answers[prev].length === 2) {
      const next = cur.slice(); next[prev] = m.answers[prev]
      entriesRef.current = next
      setEntries(next)
      lastTyped.current = null
      return
    }
    const at = selRef.current
    if (!revealed[at]) {
      const next = cur.slice(); next[at] = t
      entriesRef.current = next
      setEntries(next)
      setWrong((w) => { if (!w.has(at)) return w; const c = new Set(w); c.delete(at); return c })
    }
    lastTyped.current = at
    moveInWord(1)
  }, [finished, m, revealed, moveInWord])

  const backspace = useCallback(() => {
    lastTyped.current = null
    if (finished) return
    if (entries[sel] && !revealed[sel]) {
      setEntries((e) => { const c = e.slice(); c[sel] = ''; return c })
      return
    }
    if (word === undefined) return
    const cells = m.wordCells[word]
    const k = cells.indexOf(sel)
    if (k > 0) {
      const p = cells[k - 1]
      setSel(p)
      if (!revealed[p]) setEntries((e) => { const c = e.slice(); c[p] = ''; return c })
    }
  }, [finished, entries, sel, revealed, word, m])

  const toggleDir = useCallback(() => {
    const other: Dir = dir === 'right' ? 'down' : 'right'
    if (m.cellWords[sel][other] !== undefined) setDir(other)
  }, [dir, m, sel])

  const jumpWord = useCallback((delta: number) => {
    const total = puzzle.clues.length
    const next = ((word ?? 0) + delta + total) % total
    const c = puzzle.clues[next]
    select(c.row * m.W + c.col, c.dir)
  }, [puzzle, word, m, select])

  const arrow = useCallback((dr: number, dc: number) => {
    let r = Math.floor(sel / m.W)
    let c = sel % m.W
    for (;;) {
      r += dr
      c += dc
      if (r < 0 || c < 0 || r >= m.H || c >= m.W) return
      const i = r * m.W + c
      if (puzzle.cells[i] === 'L') {
        const d: Dir = dc !== 0 ? 'right' : 'down'
        select(i, m.cellWords[i][d] !== undefined ? d : d === 'right' ? 'down' : 'right')
        return
      }
    }
  }, [sel, m, puzzle, select])

  // physical keyboard
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return
      const target = e.target instanceof Element ? e.target : null
      if (target?.closest('input, textarea, select, [role="dialog"]')) return
      const k = e.key
      if (target?.closest('button') && (k === ' ' || k === 'Enter')) return
      if (k === 'Backspace' || k === 'Delete') { e.preventDefault(); backspace(); return }
      if (k === ' ') { e.preventDefault(); toggleDir(); return }
      if (k === 'Tab') { e.preventDefault(); jumpWord(e.shiftKey ? -1 : 1); return }
      if (k === 'ArrowLeft') { e.preventDefault(); arrow(0, -1); return }
      if (k === 'ArrowRight') { e.preventDefault(); arrow(0, 1); return }
      if (k === 'ArrowUp') { e.preventDefault(); arrow(-1, 0); return }
      if (k === 'ArrowDown') { e.preventDefault(); arrow(1, 0); return }
      if (k.length === 1) {
        const up = k.toLocaleUpperCase('bs')
        if (LETTERS.includes(up)) { e.preventDefault(); typeLetter(up) }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [backspace, toggleDir, jumpWord, arrow, typeLetter])

  // help actions
  const check = (cells: number[]) => {
    const bad = cells.filter((i) => entries[i] && entries[i] !== m.answers[i])
    setWrong(new Set([...wrong, ...bad]))
    setToast(bad.length ? `Pogrešnih slova: ${bad.length}` : 'Sve upisano je tačno.')
  }
  const reveal = (cells: number[]) => {
    setEntries((e) => { const c = e.slice(); cells.forEach((i) => { c[i] = m.answers[i] }); return c })
    setRevealed((rv) => { const c = rv.slice(); cells.forEach((i) => { if (entries[i] !== m.answers[i]) c[i] = true }); return c })
    setWrong((w) => { const c = new Set(w); cells.forEach((i) => c.delete(i)); return c })
  }
  const wordList = word !== undefined ? m.wordCells[word] : []

  const solutionWord = puzzle.solution?.cells.map(([r, c]) => m.answers[r * m.W + c]).join('') ?? ''
  const solutionTyped = puzzle.solution?.cells.map(([r, c]) => entries[r * m.W + c] || '') ?? []

  const share = async () => {
    const url = `${location.origin}/p/${puzzle.code}`
    try {
      if (navigator.share) await navigator.share({ title: `Skandinavka: ${puzzle.title}`, url })
      else { await navigator.clipboard.writeText(url); setToast('Link je kopiran.') }
    } catch { /* cancelled */ }
  }

  const sendReport = async (reason: string) => {
    setReportOpen(false)
    if (!clue) return
    try {
      await reportClue(puzzle.code, clue.id, clue.clueKey, reason)
      setToast('Hvala! Trag ćemo provjeriti.')
    } catch {
      setToast('Prijava nije poslana.')
    }
  }

  const sizeName = { small: 'mala', medium: 'srednja', large: 'velika' }[puzzle.options.size]
  const diffName = { easy: 'lako', medium: 'srednje', hard: 'teško' }[puzzle.options.difficulty]

  return (
    <div className="player">
      <div className="player-head">
        <div>
          <h1 className="puzzle-title">{puzzle.title}</h1>
          <p className="puzzle-meta">
            {sizeName} · {diffName} · br. {puzzle.code.toUpperCase()}
          </p>
        </div>
        <div className="head-actions">
          <span className={`timer${timerHidden ? ' is-hidden' : ''}`} aria-live="off">
            {timerHidden ? '–:––' : fmtTime(elapsed)}
          </span>
          <button className="btn btn-quiet" onClick={() => setTimerHidden((h) => !h)}>
            {timerHidden ? 'Prikaži vrijeme' : 'Sakrij vrijeme'}
          </button>
        </div>
      </div>

      <div className="toolbar" role="toolbar" aria-label="Pomoć">
        <div className="tool-group">
          <span className="tool-label">Provjeri</span>
          <button className="btn" onClick={() => check([sel])}>slovo</button>
          <button className="btn" onClick={() => check(wordList)}>riječ</button>
          <button className="btn" onClick={() => check(m.letterCells)}>sve</button>
        </div>
        <div className="tool-group">
          <span className="tool-label">Otkrij</span>
          <button className="btn" onClick={() => reveal([sel])}>slovo</button>
          <button className="btn" onClick={() => reveal(wordList)}>riječ</button>
          <button className="btn" onClick={() => { if (confirm('Prikazati cijelo rješenje?')) reveal(m.letterCells) }}>rješenje</button>
        </div>
        <div className="tool-group tool-right">
          <button className="btn" onClick={share}>Podijeli</button>
          <button className="btn" onClick={() => window.print()}>Štampaj</button>
          <button className="btn btn-accent" onClick={onNew} disabled={creating}>{creating ? 'Slažem…' : 'Nova skandinavka'}</button>
        </div>
      </div>

      <div className="grid-wrap">
        <div className="grid-scroll" ref={scrollRef}>
          <div className="grid-inner" style={zoom === 1
            ? { maxWidth: `calc((100vh - 230px) * ${m.W / m.H})`, margin: '0 auto' }
            : { width: `${zoom * 100}%` }}>
            <Grid m={m} entries={entries} revealed={revealed} wrong={wrong} sel={sel}
                  activeWord={word} onCell={onCell} />
          </div>
        </div>
        <div className="zoom">
          <button className="btn btn-icon" aria-label="Uvećaj" onClick={() => setZoom((z) => Math.min(2.4, z + 0.7))}>+</button>
          <button className="btn btn-icon" aria-label="Umanji" onClick={() => setZoom((z) => Math.max(1, z - 0.7))} disabled={zoom === 1}>−</button>
        </div>
      </div>

      {puzzle.solution && (
        <div className="solution-strip" aria-label="Skriveno rješenje">
          <span className="tool-label">Rješenje</span>
          <div className="sol-boxes">
            {solutionTyped.map((t, k) => (
              <span className="sol-box" key={k}><small>{k + 1}</small>{t}</span>
            ))}
          </div>
        </div>
      )}

      <div className="dock">
        <div className="clue-bar" aria-live="polite">
          <button className="btn btn-icon" aria-label="Prethodni pojam" onClick={() => jumpWord(-1)}>‹</button>
          <div className="clue-bar-text" onClick={toggleDir}>
            {clue ? (
              <>
                <span className="clue-dir">{clue.dir === 'right' ? '→' : '↓'}</span>
                <span>{clue.text}</span>
                <span className="clue-len">({clue.length})</span>
              </>
            ) : '—'}
          </div>
          <button className="btn btn-icon" aria-label="Prijavi trag" title="Prijavi trag" onClick={() => setReportOpen(true)}>⚑</button>
          <button className="btn btn-icon" aria-label="Sljedeći pojam" onClick={() => jumpWord(1)}>›</button>
        </div>
        {kbOpen && <Keyboard onLetter={typeLetter} onBackspace={backspace} onToggle={toggleDir} />}
        <button className="kb-toggle" onClick={() => setKbOpen((o) => !o)}>
          {kbOpen ? 'Sakrij tipkovnicu' : 'Prikaži tipkovnicu'}
        </button>
      </div>

      <ol className="sr-only" aria-label="Popis pojmova">
        {puzzle.clues.map((c, k) => (
          <li key={c.id}>
            <button onClick={() => select(c.row * m.W + c.col, dirOfWord(m, k))}>{describeClue(c)}</button>
          </li>
        ))}
      </ol>

      {reportOpen && clue && (
        <div className="modal-backdrop" onClick={() => setReportOpen(false)}>
          <div className="modal" role="dialog" aria-modal="true" aria-label="Prijavi trag" onClick={(e) => e.stopPropagation()}>
            <h2>Prijavi trag</h2>
            <p className="modal-clue">„{clue.text}”</p>
            <div className="modal-list">
              {REASONS.map((r) => <button key={r} className="btn" onClick={() => sendReport(r)}>{r}</button>)}
            </div>
            <button className="btn btn-quiet" onClick={() => setReportOpen(false)}>Odustani</button>
          </div>
        </div>
      )}

      {showDone && (
        <div className="modal-backdrop" onClick={() => setShowDone(false)}>
          <div className="modal modal-done" role="dialog" aria-modal="true" aria-label="Riješeno" onClick={(e) => e.stopPropagation()}>
            <p className="done-kicker">Riješeno!</p>
            {solutionWord && <p className="done-word">{solutionWord}</p>}
            <p className="done-time">Vrijeme: {fmtTime(elapsed)}</p>
            <div className="modal-list">
              <button className="btn btn-accent" onClick={() => { setShowDone(false); onNew() }}>Nova skandinavka na ovu temu</button>
              <button className="btn" onClick={() => window.print()}>Štampaj</button>
            </div>
          </div>
        </div>
      )}

      {toast && <div className="toast" role="status">{toast}</div>}

      <div className="print-only print-pages">
        <section className="print-page">
          <Grid m={m} entries={entries} revealed={revealed} wrong={new Set()} sel={-1}
                activeWord={undefined} onCell={() => {}} printMode="puzzle" />
          {puzzle.solution && (
            <div className="sol-boxes print-sol">
              {solutionTyped.map((_, k) => <span className="sol-box" key={k}><small>{k + 1}</small></span>)}
            </div>
          )}
          <p className="print-foot">skandinavka · br. {puzzle.code.toUpperCase()} · {location.host}/p/{puzzle.code}</p>
        </section>
        <section className="print-page print-key">
          <h2>Rješenje · br. {puzzle.code.toUpperCase()}</h2>
          <Grid m={m} entries={entries} revealed={revealed} wrong={new Set()} sel={-1}
                activeWord={undefined} onCell={() => {}} printMode="key" />
          {solutionWord && <p className="print-foot">Skriveno rješenje: {solutionWord}</p>}
        </section>
      </div>
    </div>
  )
}
