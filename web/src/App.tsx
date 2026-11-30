import type { ReactNode } from 'react'
import { About, GitHubMark, REPO_URL } from './About'
import { Home } from './Home'
import { LogoMark } from './Logo'
import { PuzzlePage } from './PuzzlePage'
import { navigate, usePath } from './router'

const ABOUT = '/o-projektu'

function InternalLink({ to, className, children }: { to: string; className?: string; children: ReactNode }) {
  const current = usePath() === to
  return (
    <a className={className} href={to} aria-current={current ? 'page' : undefined}
       onClick={(e) => { e.preventDefault(); navigate(to) }}>
      {children}
    </a>
  )
}

export default function App() {
  const path = usePath()
  const match = path.match(/^\/p\/([a-z0-9]+)\/?$/i)
  const isAbout = path.replace(/\/$/, '') === ABOUT
  return (
    <>
      <header className="site-head">
        <div className="wrap">
          <InternalLink className="logo" to="/">
            <LogoMark />
            Skandinavka
          </InternalLink>
          <div className="site-head-right">
            <span className="site-tag">Bosanska skandinavka, nova mreža svaki put</span>
            <nav className="site-nav" aria-label="Glavni meni">
              <InternalLink to={ABOUT}>O projektu</InternalLink>
              <a href={REPO_URL} target="_blank" rel="noopener noreferrer" aria-label="Izvorni kod na GitHubu">
                <GitHubMark /> <span className="nav-label">GitHub</span>
              </a>
            </nav>
          </div>
        </div>
      </header>
      <main className="wrap">
        {match ? <PuzzlePage code={match[1].toLowerCase()} /> : isAbout ? <About /> : <Home />}
      </main>
      <footer className="site-foot">
        <div className="wrap foot-row">
          <span>Bez računa i bez kolačića za praćenje · Napredak se čuva samo u vašem pregledniku</span>
          <span className="foot-links">
            <InternalLink to={ABOUT}>O projektu</InternalLink>
            <a href={REPO_URL} target="_blank" rel="noopener noreferrer">Izvorni kod</a>
            <a href={`${REPO_URL}/blob/main/LICENSE`} target="_blank" rel="noopener noreferrer">GPL-2.0</a>
            <a href={`${REPO_URL}/blob/main/data/LICENSE.md`} target="_blank" rel="noopener noreferrer">Podaci CC BY-SA 4.0</a>
          </span>
        </div>
      </footer>
    </>
  )
}
