import { useUpdateAvailable } from '../useUpdateAvailable'

/**
 * Says a newer version of the site is out, with a button to load it. The live region is
 * always there and only its text arrives, so screen readers announce it.
 *
 * The site has nothing to lose on a reload: every page is read-only.
 */
export function UpdateBanner({ path }: { path: string }) {
  const stale = useUpdateAvailable(path)
  return (
    <div role="status">
      {stale && (
        <div className="update-banner">
          <p>A new version of CNC Patterns is out.</p>
          <button type="button" className="button primary small" onClick={() => location.reload()}>
            Refresh
          </button>
        </div>
      )}
    </div>
  )
}
