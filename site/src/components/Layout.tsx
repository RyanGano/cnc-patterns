import { useEffect } from 'react'
import { Link, Outlet, useLocation } from 'react-router'
import { UpdateBanner } from './UpdateBanner'

export function Layout() {
  const { pathname } = useLocation()

  // A new page starts at the top, like a normal page load.
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])

  return (
    <>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <UpdateBanner path={pathname} />
      <header className="site-header">
        <div className="wrap">
          <Link to="/" className="brand">
            <img src="/favicon.svg" alt="" width="28" height="28" />
            CNC Patterns
          </Link>
        </div>
      </header>
      <main id="main" tabIndex={-1}>
        <Outlet />
      </main>
      <footer className="site-footer">
        <div className="wrap">
          <p>
            Cut on a Genmitsu 3018-PROVer. Source and every file:{' '}
            <a href="https://github.com/RyanGano/cnc-patterns">github.com/RyanGano/cnc-patterns</a>
          </p>
        </div>
      </footer>
    </>
  )
}
