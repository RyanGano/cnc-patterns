import { useEffect, useRef, useState } from 'react'

/** Checks no more often than this, however often the triggers fire. */
const MIN_GAP_MS = 60 * 1000

/**
 * The build stamp being served now, or null if it can't be read. `version.json` keeps the
 * same URL across deploys, so the cache is skipped and the URL busted.
 */
async function fetchBuildId(signal: AbortSignal): Promise<string | null> {
  try {
    const url = new URL('/version.json', location.origin)
    url.searchParams.set('t', String(Date.now()))
    const response = await fetch(url, { cache: 'no-store', signal })
    if (!response.ok) return null
    const body: unknown = await response.json()
    const build = (body as { build?: unknown } | null)?.build
    return typeof build === 'string' ? build : null
  } catch {
    // Offline, aborted, or a dev server with no version.json.
    return null
  }
}

/**
 * True once the deployed site differs from the one this page is running.
 *
 * It checks when the visitor moves to another page (`path` changes), comes back to the tab,
 * or returns through Back/Forward, and never on a timer while they look at a page: the
 * banner that follows pushes the page down, and that mustn't happen under a thumb about to
 * tap an answer. It only turns on, so a failed check never hides the banner again.
 */
export function useUpdateAvailable(path: string): boolean {
  const [stale, setStale] = useState(false)
  // Loading the page counts as a check: it got the build being served right then.
  const [loadedAt] = useState(() => Date.now())
  const checkedAt = useRef(loadedAt)
  const check = useRef<() => Promise<void>>(async () => {})

  // Set up once (until stale), so a change of page never aborts a check in flight.
  useEffect(() => {
    if (stale || __BUILD_ID__ === 'dev') return
    const controller = new AbortController()

    check.current = async () => {
      if (document.visibilityState !== 'visible') return
      if (Date.now() - checkedAt.current < MIN_GAP_MS) return
      checkedAt.current = Date.now()
      const build = await fetchBuildId(controller.signal)
      if (build && build !== __BUILD_ID__) setStale(true)
    }
    const onVisible = () => void check.current()
    const onPageShow = (event: PageTransitionEvent) => {
      if (event.persisted) void check.current()
    }

    document.addEventListener('visibilitychange', onVisible)
    window.addEventListener('pageshow', onPageShow)
    return () => {
      controller.abort()
      check.current = async () => {}
      document.removeEventListener('visibilitychange', onVisible)
      window.removeEventListener('pageshow', onPageShow)
    }
  }, [stale])

  useEffect(() => {
    void check.current()
  }, [path])

  return stale
}
