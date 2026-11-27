const ROWS = [
  ['E', 'R', 'T', 'Z', 'U', 'I', 'O', 'P', 'Š', 'Đ', 'Ž'],
  ['A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L', 'Č', 'Ć'],
  ['↔', 'DŽ', 'LJ', 'NJ', 'C', 'V', 'B', 'N', 'M', '⌫'],
]

interface Props {
  onLetter: (t: string) => void
  onBackspace: () => void
  onToggle: () => void
}

export function Keyboard({ onLetter, onBackspace, onToggle }: Props) {
  return (
    <div className="keyboard" role="group" aria-label="Tipkovnica">
      {ROWS.map((row, k) => (
        <div className="kb-row" key={k}>
          {row.map((key) => {
            const special = key === '⌫' || key === '↔'
            const label = key === '⌫' ? 'Obriši' : key === '↔' ? 'Promijeni smjer' : key
            return (
              <button
                key={key}
                type="button"
                className={`kb-key${special ? ' kb-wide' : ''}${key.length === 2 ? ' kb-digraph' : ''}`}
                aria-label={label}
                onPointerDown={(e) => {
                  e.preventDefault()
                  if (key === '⌫') onBackspace()
                  else if (key === '↔') onToggle()
                  else onLetter(key)
                }}
              >
                {key}
              </button>
            )
          })}
        </div>
      ))}
    </div>
  )
}
