// Fit a clue into a box of the SVG grid: pick the largest font that fits,
// wrapping on spaces and hyphenating words that are too long for a line.

const CHAR_W = 0.5 // average glyph width of Inter Tight (500), in em

export interface ClueLayout {
  lines: string[]
  size: number
}

function wrap(text: string, maxChars: number): string[] {
  const lines: string[] = []
  let line = ''
  for (let word of text.split(/\s+/)) {
    while (word.length > maxChars) {
      if (line) { lines.push(line); line = '' }
      lines.push(word.slice(0, maxChars - 1) + '-')
      word = word.slice(maxChars - 1)
    }
    const next = line ? `${line} ${word}` : word
    if (next.length <= maxChars) line = next
    else { lines.push(line); line = word }
  }
  if (line) lines.push(line)
  return lines
}

export function layoutClue(text: string, w: number, h: number, maxSize = 11.5, minSize = 6.2): ClueLayout {
  // First try without splitting words, then allow hyphenation.
  const longest = Math.max(...text.split(/\s+/).map((x) => x.length))
  for (let size = maxSize; size >= minSize; size -= 0.25) {
    const maxChars = Math.floor(w / (size * CHAR_W))
    if (longest > maxChars) continue
    const lines = wrap(text, maxChars)
    if (lines.length * size * 1.05 <= h) return { lines, size }
  }
  for (let size = maxSize; size >= minSize; size -= 0.25) {
    const maxChars = Math.max(3, Math.floor(w / (size * CHAR_W)))
    const lines = wrap(text, maxChars)
    if (lines.length * size * 1.05 <= h) return { lines, size }
  }
  const size = minSize
  const lines = wrap(text, Math.max(3, Math.floor(w / (size * CHAR_W))))
  const fit = Math.max(1, Math.floor(h / (size * 1.05)))
  if (lines.length > fit) {
    lines.length = fit
    lines[fit - 1] = lines[fit - 1].replace(/.?$/, '…')
  }
  return { lines, size }
}
