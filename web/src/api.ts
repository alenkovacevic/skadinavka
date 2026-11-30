import { seenElsewhere } from './seenClues'
import type { Difficulty, Puzzle, Size, Topic } from './types'

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = `Greška ${res.status}`
    try {
      const body = await res.json()
      if (body?.detail) msg = typeof body.detail === 'string' ? body.detail : msg
    } catch { /* not JSON */ }
    throw new Error(msg)
  }
  return res.json() as Promise<T>
}

export async function getTopics(): Promise<{ topics: Topic[] }> {
  return json(await fetch('/api/topics?lang=bs'))
}

export interface PuzzleRequest {
  topic: string | null
  size: Size
  difficulty: Difficulty
  solution: boolean
}

/** Returns a puzzle code: from the ready pool, or after polling a live job. */
export async function createPuzzle(req: PuzzleRequest, onWait?: (seconds: number) => void): Promise<string> {
  const res = await json<{ status: string; code?: string; jobId?: string }>(
    await fetch('/api/puzzles', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ language: 'bs', ...req }),
    }),
  )
  if (res.status === 'ready' && res.code) return res.code
  const started = Date.now()
  for (;;) {
    await new Promise((r) => setTimeout(r, 1000))
    onWait?.(Math.round((Date.now() - started) / 1000))
    const st = await json<{ status: string; code?: string; error?: string }>(await fetch(`/api/jobs/${res.jobId}`))
    if (st.status === 'ready' && st.code) return st.code
    if (st.status === 'failed') throw new Error('Mreža se nije dala složiti. Pokušajte ponovo.')
  }
}

export async function getPuzzle(code: string): Promise<Puzzle> {
  const seen = seenElsewhere(code)
  const query = seen.length ? `?seen=${encodeURIComponent(seen.join(','))}` : ''
  return json(await fetch(`/api/puzzles/${encodeURIComponent(code)}${query}`))
}

export async function reportClue(code: string, clueId: string, clueKey: string, reason: string) {
  return json(
    await fetch('/api/reports', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code, clueId, clueKey, reason }),
    }),
  )
}

/** Answers are lightly encoded (XOR with the code, base64). Not a secret. */
export function decodeAnswers(blob: string, code: string): string[] {
  const raw = atob(blob)
  const bytes = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i) ^ code.charCodeAt(i % code.length)
  return new TextDecoder().decode(bytes).split(',')
}
