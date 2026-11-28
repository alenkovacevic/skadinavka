import { Home } from './Home'
import { PuzzlePage } from './PuzzlePage'
import { navigate, usePath } from './router'

function LogoMark() {
  return (
    <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">
      <rect x="0" y="0" width="10" height="10" fill="currentColor" />
      <rect x="12" y="0" width="10" height="10" fill="currentColor" />
      <rect x="0" y="12" width="10" height="10" fill="currentColor" />
      <rect x="12.75" y="12.75" width="8.5" height="8.5" fill="none" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  )
}

export default function App() {
  const path = usePath()
  const match = path.match(/^\/p\/([a-z0-9]+)\/?$/i)
  return (
    <>
      <header className="site-head">
        <div className="wrap">
          <a className="logo" href="/" onClick={(e) => { e.preventDefault(); navigate('/') }}>
            <LogoMark />
            Skandinavka
          </a>
          <span className="site-tag">Bosanska skandinavka, nova mreža svaki put</span>
        </div>
      </header>
      <main className="wrap">{match ? <PuzzlePage code={match[1].toLowerCase()} /> : <Home />}</main>
      <footer className="site-foot">
        <div className="wrap">Bez računa i bez kolačića za praćenje · Napredak se čuva samo u vašem pregledniku</div>
      </footer>
    </>
  )
}
