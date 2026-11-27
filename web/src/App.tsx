import { Home } from './Home'
import { PuzzlePage } from './PuzzlePage'
import { navigate, usePath } from './router'

export default function App() {
  const path = usePath()
  const match = path.match(/^\/p\/([a-z0-9]+)\/?$/i)
  return (
    <>
      <header className="site-head">
        <a className="logo" href="/" onClick={(e) => { e.preventDefault(); navigate('/') }}>
          <span className="logo-mark" aria-hidden="true"><i /><i /><i /><i /></span>
          Skandinavka
        </a>
        <span className="site-tag">nova skandinavka za par sekundi</span>
      </header>
      <main>{match ? <PuzzlePage code={match[1].toLowerCase()} /> : <Home />}</main>
      <footer className="site-foot">
        Bez računa i bez kolačića za praćenje · Napredak se čuva samo u vašem pregledniku
      </footer>
    </>
  )
}
