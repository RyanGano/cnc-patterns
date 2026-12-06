import { useEffect } from 'react'
import { Link, useParams } from 'react-router'
import { formatBytes, formatDate, statusLabel } from '../format'
import type { Download, Pattern } from '../patternTypes'
import { NotFoundPage } from './NotFoundPage'

export function PatternPage({ patterns }: { patterns: Pattern[] }) {
  const { slug } = useParams()
  const pattern = patterns.find((p) => p.slug === slug)

  useEffect(() => {
    if (pattern) document.title = `${pattern.title} · CNC Patterns`
  }, [pattern])

  if (!pattern) return <NotFoundPage />

  return (
    <article>
      <section className="hero">
        <div className="wrap hero-grid">
          <div>
            <nav aria-label="Breadcrumb" className="crumbs">
              <Link to="/">All patterns</Link>
            </nav>
            <h1>{pattern.title}</h1>
            <p className="lede">{pattern.summary}</p>
            <p className="meta">
              <span className={`status status-${pattern.status}`}>{statusLabel(pattern.status)}</span>
              <span>Added {formatDate(pattern.added)}</span>
            </p>
            {pattern.cutListUrl && (
              <p>
                <a className="button primary" href={pattern.cutListUrl}>
                  Open the cut list
                </a>
              </p>
            )}
          </div>
          {pattern.image && (
            <div className="hero-art">
              <img src={pattern.image.url} alt={pattern.image.alt} />
            </div>
          )}
        </div>
      </section>

      <section className="wrap section">
        <h2>At a glance</h2>
        <dl className="facts">
          <div>
            <dt>Machine</dt>
            <dd>{pattern.machine}</dd>
          </div>
          <div>
            <dt>Material</dt>
            <dd>{pattern.material}</dd>
          </div>
          {pattern.finishedSize && (
            <div>
              <dt>Finished size</dt>
              <dd>{pattern.finishedSize}</dd>
            </div>
          )}
          {pattern.bits.length > 0 && (
            <div>
              <dt>Bits</dt>
              <dd>
                <ul>
                  {pattern.bits.map((b) => (
                    <li key={b}>{b}</li>
                  ))}
                </ul>
              </dd>
            </div>
          )}
        </dl>
      </section>

      {pattern.downloads.length > 0 && (
        <section className="wrap section">
          <h2>Downloads</h2>
          <div className="downloads">
            {pattern.downloads.map((d) => (
              <DownloadGroup key={d.zipUrl} download={d} />
            ))}
          </div>
        </section>
      )}

      {pattern.readmeHtml && (
        <section className="wrap section">
          <h2>Instructions</h2>
          {/* Rendered at build time from the pattern's README in this repo. */}
          <div className="prose" dangerouslySetInnerHTML={{ __html: pattern.readmeHtml }} />
        </section>
      )}
    </article>
  )
}

function DownloadGroup({ download }: { download: Download }) {
  const total = download.files.reduce((sum, f) => sum + f.bytes, 0)
  const count = download.files.length
  return (
    <div className="download">
      <h3>{download.label}</h3>
      <p>{download.description}</p>
      <p>
        <a className="button" href={download.zipUrl} download={download.zipName}>
          Download .zip
        </a>{' '}
        <span className="muted">
          {count} {count === 1 ? 'file' : 'files'}, {formatBytes(total)}
        </span>
      </p>
      <details>
        <summary>Show the files</summary>
        <ul className="files">
          {download.files.map((f) => (
            <li key={f.url}>
              <a href={f.url} download>
                {f.name}
              </a>
              <span className="muted">{formatBytes(f.bytes)}</span>
            </li>
          ))}
        </ul>
      </details>
    </div>
  )
}
