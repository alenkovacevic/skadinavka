import type { Puzzle } from './types'

/**
 * Clues of short answers (2-3 letters) this browser has shown, per puzzle. Short answers
 * recur across grids, so when another puzzle is opened the server swaps those clues for
 * other clues of the same answer. The current puzzle's own clues are never sent, so a
 * reload keeps its clues. Kept only in this browser; everything works without it.
 */
const KEY = 'skandi.seenClues'
const MAX_PUZZLES = 15
const MAX_KEYS = 300
const SHORT = 3

interface Store {
  pack: string
  puzzles: { code: string; keys: string[] }[]
}

function load(): Store | null {
  try {
    const s = JSON.parse(localStorage.getItem(KEY) || 'null') as Store | null
    return s && Array.isArray(s.puzzles) ? s : null
  } catch {
    return null
  }
}

/** Clue keys seen in other puzzles, newest first. */
export function seenElsewhere(code: string): string[] {
  const s = load()
  if (!s) return []
  return s.puzzles.filter((p) => p.code !== code).flatMap((p) => p.keys).slice(0, MAX_KEYS)
}

/** Remember the short-answer clues of a puzzle that was just shown. */
export function rememberClues(puzzle: Puzzle): void {
  const keys = puzzle.clues.filter((c) => c.length <= SHORT).map((c) => c.clueKey)
  const old = load()
  const puzzles = old && old.pack === puzzle.pack ? old.puzzles.filter((p) => p.code !== puzzle.code) : []
  const next: Store = { pack: puzzle.pack, puzzles: [{ code: puzzle.code, keys }, ...puzzles].slice(0, MAX_PUZZLES) }
  try {
    localStorage.setItem(KEY, JSON.stringify(next))
  } catch {
    /* storage full or blocked: clues just won't be swapped */
  }
}
