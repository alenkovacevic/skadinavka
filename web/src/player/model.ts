import { decodeAnswers } from '../api'
import type { Clue, Dir, Puzzle } from '../types'

export interface Model {
  W: number
  H: number
  puzzle: Puzzle
  answers: string[]
  /** per cell: index of the clue whose word covers it, per direction */
  cellWords: { right?: number; down?: number }[]
  /** per clue cell index: clue indexes it holds */
  clueCells: Map<number, { right?: number; down?: number }>
  /** per clue: the letter cells of its answer */
  wordCells: number[][]
  /** cell -> number in the hidden solution word (1-based) */
  solNum: Map<number, number>
  letterCells: number[]
}

export function buildModel(p: Puzzle): Model {
  const W = p.width
  const H = p.height
  const answers = decodeAnswers(p.answers, p.code)
  const cellWords: Model['cellWords'] = Array.from({ length: W * H }, () => ({}))
  const clueCells: Model['clueCells'] = new Map()
  const wordCells: number[][] = []
  p.clues.forEach((c: Clue, idx) => {
    const cells: number[] = []
    for (let k = 0; k < c.length; k++) {
      const r = c.row + (c.dir === 'down' ? k : 0)
      const col = c.col + (c.dir === 'right' ? k : 0)
      const i = r * W + col
      cells.push(i)
      cellWords[i][c.dir] = idx
    }
    wordCells.push(cells)
    const ci = c.clueRow * W + c.clueCol
    const entry = clueCells.get(ci) ?? {}
    entry[c.dir] = idx
    clueCells.set(ci, entry)
  })
  const solNum = new Map<number, number>()
  p.solution?.cells.forEach(([r, c], k) => solNum.set(r * W + c, k + 1))
  const letterCells = p.cells.flatMap((k, i) => (k === 'L' ? [i] : []))
  return { W, H, puzzle: p, answers, cellWords, clueCells, wordCells, solNum, letterCells }
}

export function wordAt(m: Model, cell: number, dir: Dir): number | undefined {
  const w = m.cellWords[cell]
  return w?.[dir] ?? w?.[dir === 'right' ? 'down' : 'right']
}

export function dirOfWord(m: Model, word: number): Dir {
  return m.puzzle.clues[word].dir
}

export function describeClue(c: Clue): string {
  const where = c.dir === 'right' ? 'Desno' : 'Dolje'
  const words = c.breaks?.length ? `, ${c.breaks.length + 1} riječi` : ''
  return `${where} od reda ${c.clueRow + 1}, kolone ${c.clueCol + 1}: ${c.text}, ${c.length} ${c.length === 1 ? 'slovo' : 'slova'}${words}`
}
