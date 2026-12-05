export type Dir = 'right' | 'down'
export type CellKind = 'L' | 'C' | 'B' | 'F' // letter, clue, blank frame, title area

export interface Clue {
  id: string
  dir: Dir
  clueRow: number
  clueCol: number
  row: number
  col: number
  length: number
  text: string
  clueKey: string
  onTopic: boolean
  hidden?: boolean
  /** several-word answers (RADOVATI SE): letter indexes where a later word starts */
  breaks?: number[]
}

export interface PuzzleOptions {
  size: Size
  topic: string | null
  difficulty: Difficulty
  solution: boolean
  title_area: boolean
}

export interface Puzzle {
  format: number
  code: string
  pack: string
  language: string
  seed: number
  options: PuzzleOptions
  title: string
  width: number
  height: number
  titleArea: { rows: number; cols: number } | null
  cells: CellKind[]
  clues: Clue[]
  answers: string
  /** `words`: lengths of the solution's words when it has several ("HACK THE FUTURE") */
  solution: { length: number; cells: [number, number][]; words?: number[] } | null
  stats: Record<string, number | boolean>
  /** special edition for an event: labels for the title area and print */
  edition?: { code: string; kicker: string; subtitle: string }
}

/** Indexes into solution.cells, one array per solution word. */
export function solutionWords(sol: Puzzle['solution']): number[][] {
  if (!sol) return []
  const out: number[][] = []
  let k = 0
  for (const len of sol.words ?? [sol.length]) {
    out.push(Array.from({ length: len }, (_, j) => k + j))
    k += len
  }
  return out
}

export type Size = 'small' | 'medium' | 'large'
export type Difficulty = 'easy' | 'medium' | 'hard'

export interface Topic {
  slug: string
  name: string
  description: string
  words: number
}

export const LETTERS = [
  'A', 'B', 'C', 'Č', 'Ć', 'D', 'DŽ', 'Đ', 'E', 'F', 'G', 'H', 'I', 'J', 'K',
  'L', 'LJ', 'M', 'N', 'NJ', 'O', 'P', 'R', 'S', 'Š', 'T', 'U', 'V', 'Z', 'Ž',
]
