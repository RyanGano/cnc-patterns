import { useEffect } from 'react'
import { Link } from 'react-router'
import { formatDate, statusLabel } from '../format'
import type { Pattern } from '../patternTypes'

export function HomePage({ patterns }: { patterns: Pattern[] }) {
  useEffect(() => {
    document.title = 'CNC Patterns'
  }, [])

  return (
    <>
      <section className="hero">
        <div className="wrap">
          <h1>CNC Patterns</h1>
          <p className="lede">
            Things cut on a small desktop CNC router. Each pattern has its cut list, the G-code ready for the SD card,
            and the files to make it again.
          </p>
        </div>
      </section>
      <section className="wrap section">
        <h2 className="visually-hidden">Patterns</h2>
        {patterns.length === 0 ? (
          <p>No patterns yet.</p>
        ) : (
          <ul className="cards">
            {patterns.map((p) => (
              <li key={p.slug} className="card">
                {p.image && (
                  <div className="card-art">
                    <img src={p.image.url} alt="" loading="lazy" />
                  </div>
                )}
                <div className="card-body">
                  <p className="meta">
                    <span className={`status status-${p.status}`}>{statusLabel(p.status)}</span>
                    <span>Added {formatDate(p.added)}</span>
                  </p>
                  <h3>
                    <Link to={`/patterns/${p.slug}`} className="card-link">
                      {p.title}
                    </Link>
                  </h3>
                  <p>{p.summary}</p>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  )
}
