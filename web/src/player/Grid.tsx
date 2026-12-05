import { memo, type ReactElement } from 'react'
import { layoutClue } from '../clueText'
import type { Model } from './model'

const S = 60 // cell size in SVG units
const SIZE_NAME = { small: 'Mala', medium: 'Srednja', large: 'Velika' } as const

interface Props {
  m: Model
  entries: string[]
  revealed: boolean[]
  wrong: Set<number>
  sel: number
  activeWord: number | undefined
  onCell: (i: number) => void
  printMode?: 'puzzle' | 'key'
}

// On paper, short clues may grow past the screen cap (about 8 pt instead of 7 pt on a large grid).
// Text that big fills the cell up to the width estimate, so that layout keeps a wider side margin;
// a clue keeps the screen layout whenever that one is bigger, so long clues never print smaller.
const PRINT_CLUE_MAX = 14
const PRINT_CLUE_PAD = 12

function fitClue(text: string, w: number, h: number, print: boolean) {
  const base = layoutClue(text, w - 6, h - 4)
  if (!print) return base
  const big = layoutClue(text, w - PRINT_CLUE_PAD, h - 4, PRINT_CLUE_MAX)
  return big.size > base.size ? big : base
}

function ClueText({ text, x, y, w, h, print }: { text: string; x: number; y: number; w: number; h: number; print: boolean }) {
  const { lines, size } = fitClue(text, w, h, print)
  const lh = size * 1.08
  const top = y + (h - lines.length * lh) / 2 + size * 0.8
  return (
    <text className="clue-text" fontSize={size} textAnchor="middle">
      {lines.map((l, k) => (
        <tspan key={k} x={x + w / 2} y={top + k * lh}>{l}</tspan>
      ))}
    </text>
  )
}

function GridImpl({ m, entries, revealed, wrong, sel, activeWord, onCell, printMode }: Props) {
  const { W, H, puzzle } = m
  const active = new Set(activeWord !== undefined ? m.wordCells[activeWord] : [])
  const activeClueCell = activeWord !== undefined && !printMode
    ? puzzle.clues[activeWord].clueRow * W + puzzle.clues[activeWord].clueCol
    : -1
  const items: ReactElement[] = []
  const arrows: ReactElement[] = []

  for (let i = 0; i < W * H; i++) {
    const r = Math.floor(i / W)
    const c = i % W
    const x = c * S
    const y = r * S
    const kind = puzzle.cells[i]
    if (kind === 'F') continue
    if (kind === 'B') {
      items.push(<rect key={i} x={x} y={y} width={S} height={S} className="cell-blank" />)
      continue
    }
    if (kind === 'C') {
      const cc = m.clueCells.get(i) ?? {}
      const both = cc.right !== undefined && cc.down !== undefined
      const isActive = i === activeClueCell
      const arrowCls = `arrow${isActive ? ' is-active' : ''}`
      if (cc.right !== undefined) {
        const ay = y + (both ? S / 4 : S / 2)
        arrows.push(<path key={`r${i}`} className={arrowCls} d={`M${x + S + 1} ${ay - 5} l6 5 -6 5z`} />)
      }
      if (cc.down !== undefined) {
        arrows.push(<path key={`d${i}`} className={arrowCls} d={`M${x + S / 2 - 5} ${y + S + 1} l5 6 5 -6z`} />)
      }
      items.push(
        <g key={i} className={`cell-clue${isActive ? ' is-active' : ''}`} onClick={() => onCell(i)}>
          <rect x={x} y={y} width={S} height={S} />
          {both && <line x1={x + 4} x2={x + S - 4} y1={y + S / 2} y2={y + S / 2} className="clue-split" />}
          {cc.right !== undefined && (
            <ClueText text={puzzle.clues[cc.right].text} x={x} y={y} w={S} h={both ? S / 2 : S} print={!!printMode} />
          )}
          {cc.down !== undefined && (
            <ClueText text={puzzle.clues[cc.down].text} x={x} y={both ? y + S / 2 : y} w={S} h={both ? S / 2 : S} print={!!printMode} />
          )}
        </g>,
      )
      continue
    }
    // letter cell
    const isSel = i === sel && !printMode
    const inWord = active.has(i) && !printMode
    const num = m.solNum.get(i)
    const shown = printMode === 'key' ? m.answers[i] : printMode === 'puzzle' ? '' : entries[i]
    const isWrong = !printMode && wrong.has(i)
    const cls = ['cell-letter', isSel && 'is-sel', inWord && 'in-word', num && 'is-sol'].filter(Boolean).join(' ')
    const textCls = ['letter', isWrong && 'is-wrong', !printMode && revealed[i] && 'is-revealed'].filter(Boolean).join(' ')
    items.push(
      <g key={i} className={cls} onClick={() => onCell(i)}>
        <rect x={x} y={y} width={S} height={S} />
        {num && <text x={x + 5} y={y + 14} className="sol-num">{num}</text>}
        {shown && (
          <text x={x + S / 2} y={y + S / 2 + (shown.length > 1 ? 9 : 11.5)} textAnchor="middle"
                className={textCls} fontSize={shown.length > 1 ? 25 : 32}>{shown}</text>
        )}
        {isWrong && shown && <line x1={x + 10} y1={y + S - 10} x2={x + S - 10} y2={y + 10} className="wrong-mark" />}
      </g>,
    )
  }

  // several-word answers (RADOVATI SE): a dotted line where the next word starts
  const breaks: ReactElement[] = []
  puzzle.clues.forEach((c, idx) => {
    for (const k of c.breaks ?? []) {
      const right = c.dir === 'right'
      const x = (c.col + (right ? k : 0)) * S
      const y = (c.row + (right ? 0 : k)) * S
      breaks.push(<line key={`b${idx}-${k}`} className="word-break"
                        x1={x} y1={y} x2={right ? x : x + S} y2={right ? y + S : y} />)
    }
  })

  const ta = puzzle.titleArea
  const pad = 14
  const taW = ta ? ta.cols * S : 0
  const taH = ta ? ta.rows * S : 0
  const titleSize = Math.min(30, ((taW - 2 * pad) / Math.max(6, puzzle.title.length)) * 1.8)
  const meta = puzzle.edition?.subtitle ?? `${SIZE_NAME[puzzle.options.size]} · ${W} × ${H}`
  const kicker = puzzle.edition?.kicker ?? (printMode ? 'TEMA' : 'SKANDINAVKA')
  return (
    <svg className="grid-svg" viewBox={`-2 -2 ${W * S + 4} ${H * S + 4}`} role="img"
         preserveAspectRatio={printMode ? 'xMidYMin meet' : undefined}
         aria-label={`Skandinavka ${puzzle.title}, ${W} puta ${H} polja`}>
      {ta && (
        <g className="title-area">
          <rect x={0} y={0} width={taW} height={taH} />
          <text x={pad} y={taH - pad - 18 - titleSize - 6} className="title-kicker">{kicker}</text>
          <text x={pad} y={taH - pad - 18} className="title-main" fontSize={titleSize}>{puzzle.title}</text>
          <text x={pad} y={taH - pad} className="title-meta">{meta}</text>
        </g>
      )}
      {items}
      {breaks}
      {arrows}
      <rect x={0} y={0} width={W * S} height={H * S} className="grid-border" />
    </svg>
  )
}

export const Grid = memo(GridImpl)
