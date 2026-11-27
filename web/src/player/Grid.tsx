import { memo, type ReactElement } from 'react'
import { layoutClue } from '../clueText'
import type { Model } from './model'

const S = 60 // cell size in SVG units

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

function ClueText({ text, x, y, w, h }: { text: string; x: number; y: number; w: number; h: number }) {
  const { lines, size } = layoutClue(text, w - 5, h - 3)
  const lh = size * 1.05
  const top = y + (h - lines.length * lh) / 2 + size * 0.82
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
  const activeClueCell = activeWord !== undefined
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
      if (cc.right !== undefined) {
        const ay = y + (both ? S / 4 : S / 2)
        arrows.push(<path key={`r${i}`} className="arrow" d={`M${x + S + 1} ${ay - 5} l6 5 -6 5z`} />)
      }
      if (cc.down !== undefined) {
        arrows.push(<path key={`d${i}`} className="arrow" d={`M${x + S / 2 - 5} ${y + S + 1} l5 6 5 -6z`} />)
      }
      items.push(
        <g key={i} className={`cell-clue${isActive ? ' is-active' : ''}`} onClick={() => onCell(i)}>
          <rect x={x} y={y} width={S} height={S} />
          {both && <line x1={x + 3} x2={x + S - 3} y1={y + S / 2} y2={y + S / 2} className="clue-split" />}
          {cc.right !== undefined && (
            <>
              <ClueText text={puzzle.clues[cc.right].text} x={x} y={y} w={S} h={both ? S / 2 : S} />
            </>
          )}
          {cc.down !== undefined && (
            <>
              <ClueText text={puzzle.clues[cc.down].text} x={x} y={both ? y + S / 2 : y} w={S} h={both ? S / 2 : S} />
            </>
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
    const cls = ['cell-letter', isSel && 'is-sel', inWord && 'in-word', num && 'is-sol'].filter(Boolean).join(' ')
    const textCls = ['letter', wrong.has(i) && 'is-wrong', revealed[i] && 'is-revealed'].filter(Boolean).join(' ')
    items.push(
      <g key={i} className={cls} onClick={() => onCell(i)}>
        <rect x={x} y={y} width={S} height={S} />
        {num && <circle cx={x + S - 11} cy={y + S - 11} r={8.5} className="sol-ring" />}
        {num && <text x={x + S - 11} y={y + S - 7.6} className="sol-num" textAnchor="middle">{num}</text>}
        {shown && (
          <text x={x + S / 2} y={y + S / 2 + (shown.length > 1 ? 10 : 12)} textAnchor="middle"
                className={textCls} fontSize={shown.length > 1 ? 26 : 34}>{shown}</text>
        )}
      </g>,
    )
  }

  const ta = puzzle.titleArea
  return (
    <svg className="grid-svg" viewBox={`-2 -2 ${W * S + 4} ${H * S + 4}`} role="img"
         aria-label={`Skandinavka ${puzzle.title}, ${W} puta ${H} polja`}>
      {ta && (
        <g className="title-area">
          <rect x={0} y={0} width={ta.cols * S} height={ta.rows * S} />
          <text x={ta.cols * S / 2} y={ta.rows * S / 2 - 4} textAnchor="middle" className="title-main"
                fontSize={Math.min(30, (ta.cols * S) / Math.max(6, puzzle.title.length) * 1.55)}>{puzzle.title}</text>
          <text x={ta.cols * S / 2} y={ta.rows * S / 2 + 24} textAnchor="middle" className="title-sub">SKANDINAVKA</text>
        </g>
      )}
      {items}
      {arrows}
      <rect x={0} y={0} width={W * S} height={H * S} className="grid-border" />
    </svg>
  )
}

export const Grid = memo(GridImpl)
