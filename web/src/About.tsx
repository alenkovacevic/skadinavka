import { useEffect, useState } from 'react'
import { getTopics } from './api'
import { navigate } from './router'
import type { Topic } from './types'

export const REPO_URL = 'https://github.com/alenkovacevic/skadinavka'

export function GitHubMark({ size = 18 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" aria-hidden="true" fill="currentColor">
      <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z" />
    </svg>
  )
}

/** One clue cell and its answer, to show how a skandinavka reads. */
function HowItReads() {
  const s = 40
  const letters = ['S', 'A', 'R', 'A', 'J', 'E', 'V', 'O']
  return (
    <figure className="about-figure">
      <svg viewBox={`0 0 ${s * 9 + 2} ${s + 2}`} role="img"
           aria-label="Primjer: polje s pojmom „Glavni grad BiH“ i strelica prema odgovoru SARAJEVO u osam polja">
        <g transform="translate(1 1)">
          <rect width={s} height={s} className="fig-clue" />
          {['Glavni', 'grad', 'BiH'].map((t, i) => (
            <text key={t} x={s / 2} y={12 + i * 10} className="fig-clue-text">{t}</text>
          ))}
          {letters.map((l, i) => (
            <g key={i} transform={`translate(${s * (i + 1)} 0)`}>
              <rect width={s} height={s} className="fig-cell" />
              <text x={s / 2} y={s / 2 + 7} className="fig-letter">{l}</text>
            </g>
          ))}
          <path d={`M${s} ${s / 2 - 4} L${s + 5} ${s / 2} L${s} ${s / 2 + 4} Z`} className="fig-arrow" />
          <text x={s * 5 + 3} y={10} className="fig-num">1</text>
          <rect width={s * 9} height={s} className="fig-frame" />
        </g>
      </svg>
      <figcaption>
        Pojam stoji u polju mreže, a strelica pokazuje kuda ide odgovor. Slova iz polja s brojem
        na kraju daju skriveno rješenje.
      </figcaption>
    </figure>
  )
}

const STEPS = [
  { title: 'Riječi', text: 'Bosanski leksikon od više od 40.000 riječi, složen iz otvorenih izvora i provjeren bosanskim pravopisnim rječnikom.' },
  { title: 'Pojmovi', text: 'Svaki odgovor ima pojam, za mnoge riječi poseban za laku, srednju i tešku igru. Pojmove pregledamo ručno, dio po dio.' },
  { title: 'Mreža', text: 'Program slaže mrežu red po red i pazi da svaka riječ postoji, da se nijedna ne ponavlja i da LJ, NJ i DŽ stanu u jedno polje.' },
  { title: 'Vaša tema', text: 'Riječi s izabrane teme imaju prednost, a od nekoliko složenih mreža ostaje ona s najviše pojmova s teme.' },
]

const SOURCES = [
  { name: 'hrLex 1.3', href: 'http://hdl.handle.net/11356/1232', use: 'Osnovni oblici i vrste riječi', licence: 'CC BY-SA 4.0' },
  { name: 'srLex 1.3', href: 'http://hdl.handle.net/11356/1233', use: 'Osnovni oblici i vrste riječi', licence: 'CC BY-SA 4.0' },
  { name: 'bsWaC 1.1', href: 'http://hdl.handle.net/11356/1062', use: 'Učestalost riječi u bosanskim tekstovima', licence: 'CC BY-SA 4.0' },
  { name: 'Hunspell bs_BA', href: 'https://github.com/ebukva/bs_BA', use: 'Provjera da je riječ bosanska', licence: 'LGPL' },
]

const ext = { target: '_blank', rel: 'noopener noreferrer' } as const

export function About() {
  const [topics, setTopics] = useState<Topic[] | null>(null)

  useEffect(() => {
    document.title = 'O projektu · Skandinavka'
    getTopics().then((r) => setTopics(r.topics)).catch(() => setTopics(null))
  }, [])

  return (
    <article className="about">
      <header className="hero">
        <p className="eyebrow">O projektu</p>
        <h1>Besplatna skandinavka na bosanskom, nova svaki put.</h1>
        <p>
          Skandinavka je projekat otvorenog koda. Izaberete temu, veličinu i težinu, a program za nekoliko
          sekundi složi mrežu koju niko prije vas nije rješavao. Igra se u pregledniku ili na papiru.
        </p>
        <div className="about-actions">
          <a className="btn btn-primary btn-lg" href="/" onClick={(e) => { e.preventDefault(); navigate('/') }}>
            Složi skandinavku
          </a>
          <a className="btn btn-lg" href={REPO_URL} {...ext}>
            <GitHubMark /> Izvorni kod na GitHubu
          </a>
        </div>
      </header>

      <section aria-labelledby="h-what">
        <h2 id="h-what">Šta je skandinavka?</h2>
        <p>
          U skandinavki nema posebnog spiska pitanja. Pojmovi su upisani u samu mrežu, a mala strelica
          pokazuje ide li odgovor udesno ili nadolje. Ovdje svaka mreža nastaje iznova, iz bosanskog
          rječnika i oko teme koju izaberete.
        </p>
        <HowItReads />
      </section>

      <section aria-labelledby="h-how">
        <h2 id="h-how">Kako nastaje mreža</h2>
        <ol className="steps">
          {STEPS.map((s, i) => (
            <li key={s.title} className="panel step">
              <span className="step-num">{i + 1}</span>
              <h3>{s.title}</h3>
              <p>{s.text}</p>
            </li>
          ))}
        </ol>
        {topics && topics.length > 0 && (
          <p className="about-note">
            Teme: {topics.map((t) => t.name).join(', ')} i opća skandinavka.
          </p>
        )}
      </section>

      <section aria-labelledby="h-code">
        <h2 id="h-code">Otvoren kod</h2>
        <div className="panel repo-card">
          <div className="repo-text">
            <a className="repo-name" href={REPO_URL} {...ext}>
              <GitHubMark size={20} /> alenkovacevic/skadinavka
            </a>
            <p>Generator mreža, API i ovaj web, s uputama kako sve pokrenuti na svom računaru.</p>
            <ul className="tags" aria-label="Tehnologije">
              {['Python', 'FastAPI', 'React', 'TypeScript', 'Postgres'].map((t) => <li key={t} className="tag">{t}</li>)}
            </ul>
          </div>
          <a className="btn" href={REPO_URL} {...ext}>Otvori na GitHubu</a>
        </div>
        <p>
          Pogrešan ili nejasan pojam možete prijaviti odmah u igri, linkom <em>Prijavi pogrešan trag</em> ispod
          pojma. Greške u programu i prijedloge rado primamo na <a href={`${REPO_URL}/issues`} {...ext}>GitHubu</a>.
        </p>
      </section>

      <section aria-labelledby="h-src">
        <h2 id="h-src">Izvori i licence</h2>
        <p>Spisak riječi zasnovan je na ovim otvorenim izvorima:</p>
        <div className="table-scroll">
          <table className="src-table">
            <thead>
              <tr><th scope="col">Izvor</th><th scope="col">Za šta</th><th scope="col">Licenca</th></tr>
            </thead>
            <tbody>
              {SOURCES.map((s) => (
                <tr key={s.name}>
                  <td><a href={s.href} {...ext}>{s.name}</a></td>
                  <td>{s.use}</td>
                  <td>{s.licence}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="about-note">
          hrLex, srLex i bsWaC objavljuje CLARIN.SI. Programski kod je pod licencom{' '}
          <a href={`${REPO_URL}/blob/main/LICENSE`} {...ext}>GPL-2.0</a>, a spisak riječi i pojmovi pod licencom{' '}
          <a href={`${REPO_URL}/blob/main/data/LICENSE.md`} {...ext}>CC BY-SA 4.0</a>.
        </p>
      </section>

      <section aria-labelledby="h-privacy">
        <h2 id="h-privacy">Privatnost</h2>
        <p>
          Nema računa ni kolačića za praćenje. Napredak u igri čuva se samo u vašem pregledniku. Da bi se
          ograničio broj novih mreža po osobi, najduže dva sata čuvamo skraćeni otisak (hash) vaše IP adrese,
          a ne samu adresu.
        </p>
        <p>
          Za osnovnu statistiku posjeta koristimo Vercel Web Analytics, koji ne koristi kolačiće. Bilježi se
          koja je stranica otvorena, odakle ste došli, zemlja te vrsta preglednika, operativnog sistema i
          uređaja. IP adresa se ne čuva, a posjete se razlikuju samo po anonimnom otisku koji se briše nakon
          24 sata, pa vas ne možemo pratiti iz dana u dan.
        </p>
        <p>
          Vercel Speed Insights, također bez kolačića, mjeri koliko brzo se stranice učitavaju i reaguju. Uz
          te mjere šalje se adresa stranice, vrsta uređaja, preglednika i veze te zemlja, bez ikakvog
          podatka po kojem bi se mogli prepoznati.
        </p>
      </section>
    </article>
  )
}
