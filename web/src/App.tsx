import type { ReactNode } from 'react'
import { About, GitHubMark, REPO_URL } from './About'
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
