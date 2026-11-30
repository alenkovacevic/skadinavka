import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { reportClue } from '../api'
import type { Dir, Puzzle } from '../types'
import { LETTERS } from '../types'
import { Confetti } from './Confetti'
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

/** Bosnian plural after a number: 1 minutu, 2 minute, 5 minuta (11-14 take the last form). */
function plural(n: number, one: string, few: string, many: string) {
  const d = n % 10
  const h = n % 100
  if (d === 1 && h !== 11) return one
  if (d >= 2 && d <= 4 && (h < 12 || h > 14)) return few
  return many
}

/** "10 minuta i 20 sekundi", "1 sat, 2 minute i 5 sekundi". */
function fmtDuration(s: number) {
  const h = Math.floor(s / 3600)
  const min = Math.floor((s % 3600) / 60)
  const sec = s % 60
  const parts = [
    h ? `${h} ${plural(h, 'sat', 'sata', 'sati')}` : '',
    min ? `${min} ${plural(min, 'minutu', 'minute', 'minuta')}` : '',
    sec || (!h && !min) ? `${sec} ${plural(sec, 'sekundu', 'sekunde', 'sekundi')}` : '',
  ].filter(Boolean)
  return parts.length > 1 ? `${parts.slice(0, -1).join(', ')} i ${parts[parts.length - 1]}` : parts[0]
}

const REASONS =['Netačan trag', 'Nejasan trag', 'Pravopisna greška', 'Uvredljivo']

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
  // solved mostly by the player (not by "Otkrij sve"): confetti and congratulations
  const [solvedByPlayer, setSolvedByPlayer] = useState(false)
  const [confetti, setConfetti] = useState(false)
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
      const shown = m.letterCells.filter((i) => revealed[i]).length
      const byPlayer = shown * 2 < m.letterCells.length
      setFinished(true)
      setShowDone(true)
      setSolvedByPlayer(byPlayer)
      setConfetti(byPlayer)
    }
  }, [entries, revealed, finished, m])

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

  // Previous/next word that still needs work: an empty cell, or a letter a check marked
  // wrong. When every word is complete, plain previous/next.
  const jumpWord = useCallback((delta: number) => {
    const total = puzzle.clues.length
    if (!total) return
    const cur = entriesRef.current
    const open = (i: number) => !cur[i] || wrong.has(i)
    const from = word ?? (delta > 0 ? total - 1 : 0)
    let next = (from + delta + total) % total
    for (let k = 1; k <= total; k++) {
      const w = (((from + delta * k) % total) + total) % total
      if (m.wordCells[w].some(open)) { next = w; break }
    }
    const cells = m.wordCells[next]
    select(cells.find(open) ?? cells[0], puzzle.clues[next].dir)
  }, [puzzle, word, m, wrong, select])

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

  const sizeName = { small: 'Mala', medium: 'Srednja', large: 'Velika' }[puzzle.options.size]
  const diffName = { easy: 'Lako', medium: 'Srednje', hard: 'Teško' }[puzzle.options.difficulty]
  const filledCount = m.letterCells.filter((i) => entries[i]).length
  const total = m.letterCells.length
  const dirName = clue?.dir === 'down' ? 'Uspravno' : 'Vodoravno'
  const clueKicker = clue ? `${dirName} · ${clue.length} ${clue.length === 1 ? 'slovo' : 'slova'}` : ''

  return (
    <div className="player">
      <div className="player-head">
        <div>
          <h1 className="puzzle-title">{puzzle.title}</h1>
          <p className="puzzle-meta">
            {sizeName} · {m.W} × {m.H} · {diffName} · br. {puzzle.code.toUpperCase()}
          </p>
        </div>
        <div className="head-actions">
          <div className="timer-pill">
            <IconClock />
            <span className={`timer${timerHidden ? ' is-hidden' : ''}`} aria-live="off">
              {timerHidden ? '–:––' : fmtTime(elapsed)}
            </span>
            <button type="button" className="btn btn-icon" onClick={() => setTimerHidden((h) => !h)}
                    aria-label={timerHidden ? 'Prikaži vrijeme' : 'Sakrij vrijeme'} title={timerHidden ? 'Prikaži vrijeme' : 'Sakrij vrijeme'}>
              {timerHidden ? <IconEye /> : <IconEyeOff />}
            </button>
          </div>
          <button type="button" className="btn" onClick={share} aria-label="Podijeli">
            <IconShare /><span className="btn-label">Podijeli</span>
          </button>
          <button type="button" className="btn" onClick={() => window.print()} aria-label="Štampaj">
            <IconPrint /><span className="btn-label">Štampaj</span>
          </button>
          <button type="button" className="btn btn-primary" onClick={onNew} disabled={creating}>
            {creating ? 'Slažem…' : 'Nova skandinavka'}
          </button>
        </div>
      </div>

      <div className="player-body">
        <section className="panel board" aria-label="Mreža">
          <div className="grid-wrap">
            <div className="grid-scroll" ref={scrollRef}>
              <div className="grid-inner" style={zoom === 1
                ? { maxWidth: `calc((100vh - 200px) * ${m.W / m.H})` }
                : { width: `${zoom * 100}%` }}>
                <Grid m={m} entries={entries} revealed={revealed} wrong={wrong} sel={sel}
                      activeWord={word} onCell={onCell} />
              </div>
            </div>
            <div className="zoom">
              <button type="button" className="btn btn-icon" aria-label="Umanji" onClick={() => setZoom((z) => Math.max(1, z - 0.7))} disabled={zoom === 1}><IconMinus /></button>
              <button type="button" className="btn btn-icon" aria-label="Uvećaj" onClick={() => setZoom((z) => Math.min(2.4, z + 0.7))}><IconPlus /></button>
            </div>
          </div>
        </section>

        <aside className="side" aria-label="Pomoć pri rješavanju">
          <div className="panel card clue-card" aria-live="polite">
            <div className="clue-dir-label">
              {clue?.dir === 'down' ? <IconArrowDown /> : <IconArrowRight />}
              {clueKicker}
            </div>
            <p className="clue-big">{clue ? clue.text : '—'}</p>
            <div className="clue-nav">
              <button type="button" className="btn" onClick={() => jumpWord(-1)}><IconChevronLeft />Prethodni</button>
              <button type="button" className="btn" onClick={() => jumpWord(1)}>Sljedeći<IconChevronRight /></button>
            </div>
            {clue && <button type="button" className="link-btn" onClick={() => setReportOpen(true)}>Prijavi pogrešan trag</button>}
          </div>

          <div className="panel card" role="toolbar" aria-label="Provjeri i otkrij">
            <h2>Pomoć</h2>
            <div className="help-grid">
              <span className="label">Provjeri</span>
              <button type="button" className="btn btn-sm" onClick={() => check([sel])}>Slovo</button>
              <button type="button" className="btn btn-sm" onClick={() => check(wordList)}>Riječ</button>
              <button type="button" className="btn btn-sm" onClick={() => check(m.letterCells)}>Sve</button>
              <span className="label">Otkrij</span>
              <button type="button" className="btn btn-sm" onClick={() => reveal([sel])}>Slovo</button>
              <button type="button" className="btn btn-sm" onClick={() => reveal(wordList)}>Riječ</button>
              <button type="button" className="btn btn-sm" onClick={() => { if (confirm('Prikazati cijelo rješenje?')) reveal(m.letterCells) }}>Sve</button>
            </div>
          </div>

          {puzzle.solution && (
            <div className="panel card">
              <div className="card-row">
                <h2>Rješenje</h2>
                <span className="muted">{puzzle.solution.length} slova</span>
              </div>
              <div className="sol-boxes" aria-label={`Skriveno rješenje: ${solutionTyped.map((t) => t || 'prazno').join(', ')}`}>
                {solutionTyped.map((t, k) => (
                  <span className="sol-box" key={k}><small>{k + 1}</small>{t}</span>
                ))}
              </div>
              <p className="hint">Slova iz polja s brojem, poredana od 1 do {puzzle.solution.length}, daju rješenje.</p>
            </div>
          )}

          <div className="panel card">
            <div className="card-row">
              <h2>Popunjeno</h2>
              <span className="muted">{filledCount} od {total} polja</span>
            </div>
            <div className="progress" role="progressbar" aria-label="Popunjena polja"
                 aria-valuemin={0} aria-valuemax={total} aria-valuenow={filledCount}>
              <div style={{ width: `${total ? (filledCount / total) * 100 : 0}%` }} />
            </div>
          </div>
        </aside>
      </div>

      <div className="dock">
        <div className="clue-bar" aria-live="polite">
          <button type="button" className="btn btn-ghost btn-icon" aria-label="Prethodni pojam" onClick={() => jumpWord(-1)}><IconChevronLeft /></button>
          <button type="button" className="clue-bar-text" onClick={toggleDir} aria-label={clue ? `${clueKicker}: ${clue.text}. Promijeni smjer` : 'Promijeni smjer'}>
            <span className="clue-bar-kicker">{clueKicker}</span>
            <span className="clue-bar-clue">{clue ? clue.text : '—'}</span>
          </button>
          {clue && <button type="button" className="btn btn-ghost btn-icon" aria-label="Prijavi trag" title="Prijavi trag" onClick={() => setReportOpen(true)}><IconFlag /></button>}
          <button type="button" className="btn btn-ghost btn-icon" aria-label="Sljedeći pojam" onClick={() => jumpWord(1)}><IconChevronRight /></button>
        </div>
        {kbOpen && <Keyboard onLetter={typeLetter} onBackspace={backspace} onToggle={toggleDir} />}
        <button type="button" className="kb-toggle" onClick={() => setKbOpen((o) => !o)}>
          {kbOpen ? 'Sakrij tastaturu' : 'Prikaži tastaturu'}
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
              {REASONS.map((r) => <button type="button" key={r} className="btn" onClick={() => sendReport(r)}>{r}</button>)}
            </div>
            <button type="button" className="btn btn-ghost" onClick={() => setReportOpen(false)}>Odustani</button>
          </div>
        </div>
      )}

      {showDone && (
        <div className="modal-backdrop" onClick={() => setShowDone(false)}>
          <div className="modal modal-done" role="dialog" aria-modal="true" aria-label="Riješeno" onClick={(e) => e.stopPropagation()}>
            {solvedByPlayer ? (
              <>
                <p className="done-kicker">Riješeno</p>
                <h2 className="done-title">Čestitamo!</h2>
                <p className="done-time">Riješili ste skandinavku za <strong>{fmtDuration(elapsed)}</strong>.</p>
                {solutionWord && <p className="done-word">{solutionWord}</p>}
              </>
            ) : (
              <>
                <p className="done-kicker">Riješeno</p>
                {solutionWord && <p className="done-word">{solutionWord}</p>}
                <p className="done-time">Vrijeme: {fmtTime(elapsed)}</p>
              </>
            )}
            <div className="modal-list">
              <button type="button" className="btn btn-primary" onClick={() => { setShowDone(false); onNew() }}>Nova skandinavka na ovu temu</button>
              <button type="button" className="btn" onClick={() => window.print()}>Štampaj</button>
            </div>
          </div>
        </div>
      )}

      {confetti && <Confetti onDone={() => setConfetti(false)} />}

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

/* Stroke icons, 16 px, drawn in the current text colour. */
function Icon({ children, size = 16 }: { children: ReactNode; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{children}</svg>
  )
}
const IconClock = () => <Icon><circle cx="12" cy="13" r="8" /><path d="M12 9v4l2.5 2.5M9 2h6" /></Icon>
const IconEye = () => <Icon><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></Icon>
const IconEyeOff = () => <Icon><path d="M10.6 5.1A10 10 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-2.6 3.6M6.6 6.6C3.9 8.3 2 12 2 12s3.5 7 10 7c1.9 0 3.5-.6 4.9-1.4M3 3l18 18M9.9 9.9a3 3 0 0 0 4.2 4.2" /></Icon>
const IconShare = () => <Icon><circle cx="18" cy="5" r="2.5" /><circle cx="6" cy="12" r="2.5" /><circle cx="18" cy="19" r="2.5" /><path d="M8.2 10.8l7.6-4.4M8.2 13.2l7.6 4.4" /></Icon>
const IconPrint = () => <Icon><path d="M6 9V3h12v6M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2" /><path d="M6 14h12v7H6z" /></Icon>
const IconPlus = () => <Icon><path d="M12 5v14M5 12h14" /></Icon>
const IconMinus = () => <Icon><path d="M5 12h14" /></Icon>
const IconArrowRight = () => <Icon><path d="M5 12h14M13 6l6 6-6 6" /></Icon>
const IconArrowDown = () => <Icon><path d="M12 5v14M6 13l6 6 6-6" /></Icon>
const IconChevronLeft = () => <Icon><path d="M15 6l-6 6 6 6" /></Icon>
const IconChevronRight = () => <Icon><path d="M9 6l6 6-6 6" /></Icon>
const IconFlag = () => <Icon><path d="M5 21V4M5 4h11l-2 4 2 4H5" /></Icon>
