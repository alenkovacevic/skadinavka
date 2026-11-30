import { memo, useMemo } from 'react'
import { REPO_URL } from '../About'
import { LogoMark, SITE_HOST } from '../Logo'
import { qrEncode } from '../qr'
import { Grid } from './Grid'
import type { Model } from './model'
import { solutionWords } from '../types'

const DIFF_NAME = { easy: 'Lako', medium: 'Srednje teško', hard: 'Teško' } as const
const NO_ENTRIES: string[] = []
const NO_WRONG = new Set<number>()
const noop = () => {}

function QrCode({ text }: { text: string }) {
  const path = useMemo(() => {
    const m = qrEncode(text)
    let d = ''
    m.forEach((row, y) => row.forEach((dark, x) => { if (dark) d += `M${x} ${y}h1v1h-1z` }))
    return { d, n: m.length }
  }, [text])
  const q = 2 // quiet zone, in modules
  return (
    <svg className="print-qr" viewBox={`${-q} ${-q} ${path.n + 2 * q} ${path.n + 2 * q}`}
         shapeRendering="crispEdges" role="img" aria-label={text}>
      <rect x={-q} y={-q} width={path.n + 2 * q} height={path.n + 2 * q} fill="#fff" />
      <path d={path.d} fill="#16181d" />
    </svg>
  )
}

function Band() {
  return (
    <header className="print-band">
      <span className="print-brand"><LogoMark size={30} />Skandinavka</span>
      <span className="print-tagline">Bosanska skandinavka<br />nova mreža svaki put</span>
    </header>
  )
}

function ProjectNote() {
  return (
    <p className="print-note">
      Skandinavka je projekat otvorenog koda: svaka mreža je nova, složena iz bosanskog spiska riječi
      s ručno provjerenim pojmovima.<br />
      {SITE_HOST} · {REPO_URL.replace(/^https:\/\//, '')} · Kod GPL-2.0 · Riječi i pojmovi CC BY-SA 4.0
    </p>
  )
}

/** The two printed A4 pages: the puzzle, then the answer key. Shown only when printing. */
function PrintPagesImpl({ m, solutionWord }: { m: Model; solutionWord: string }) {
  const { puzzle, W, H } = m
  const code = puzzle.code.toUpperCase()
  const link = `https://${SITE_HOST}/p/${puzzle.code}`
  const solLen = puzzle.solution?.length ?? 0
  const solWords = solutionWords(puzzle.solution)
  return (
    <div className="print-only print-pages">
      <section className="print-page">
        <Band />
        <div className="print-tags">
          {puzzle.edition && <span className="print-tag is-topic">{puzzle.edition.kicker}</span>}
          {puzzle.edition && <span className="print-tag">{puzzle.edition.subtitle}</span>}
          <span className="print-tag is-topic">{puzzle.title}</span>
          <span className="print-tag">{W} × {H}</span>
          <span className="print-tag">{DIFF_NAME[puzzle.options.difficulty]}</span>
          <span className="print-tag">Br. {code}</span>
        </div>
        <div className="print-grid">
          <Grid m={m} entries={NO_ENTRIES} revealed={[]} wrong={NO_WRONG} sel={-1}
                activeWord={undefined} onCell={noop} printMode="puzzle" />
        </div>
        <div className="print-bottom">
          <div className="print-bottom-main">
            {solLen > 0 && (
              <div className="print-sol">
                <span className="print-label">Skriveno rješenje</span>
                <span className="print-sol-boxes">
                  {solWords.map((w, j) => (
                    <span className="print-sol-word" key={j}>
                      {w.map((k) => <span className="print-sol-box" key={k}><small>{k + 1}</small></span>)}
                    </span>
                  ))}
                </span>
              </div>
            )}
            <div className="print-howto">
              <b>Kako se rješava</b>
              Pojmovi su u sivim poljima, a strelica pokazuje smjer odgovora. LJ, NJ i DŽ pišu se u jedno polje.
              {solLen > 0 && ' Slova iz polja s brojevima, poredana od 1 naviše, daju skriveno rješenje.'}
            </div>
          </div>
          <div className="print-qr-box">
            <QrCode text={link} />
            <span>Riješi online<br />{SITE_HOST}/p/{puzzle.code}</span>
          </div>
        </div>
        <ProjectNote />
      </section>

      <section className="print-page print-key">
        <Band />
        <div className="print-key-head">
          <h2>Rješenje</h2>
          <span>{puzzle.title} · Br. {code}</span>
        </div>
        <div className="print-grid">
          <Grid m={m} entries={NO_ENTRIES} revealed={[]} wrong={NO_WRONG} sel={-1}
                activeWord={undefined} onCell={noop} printMode="key" />
        </div>
        {solutionWord && (
          <p className="print-sol-word"><span className="print-label">Skriveno rješenje:</span> <b>{solutionWord}</b></p>
        )}
        <ProjectNote />
      </section>
    </div>
  )
}

export const PrintPages = memo(PrintPagesImpl)
