import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UpdateBanner } from './UpdateBanner'

/** The site serves `version.json` naming `build`; tests run as build `test`. */
function serving(build: string) {
  return vi
    .spyOn(globalThis, 'fetch')
    .mockImplementation(async () => new Response(JSON.stringify({ build }), { status: 200 }))
}

/** Lets the one-minute gap since the last check (or the page load) run out. */
function aMinuteLater() {
  vi.setSystemTime(Date.now() + 61_000)
}

async function comeBackToTab() {
  await act(async () => {
    document.dispatchEvent(new Event('visibilitychange'))
  })
}

const refresh = () => screen.queryByRole('button', { name: 'Refresh' })

describe('UpdateBanner', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] })
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('offers a refresh on coming back to the tab after a newer build is deployed', async () => {
    const fetch = serving('newer')
    render(<UpdateBanner path="/" />)
    // The page just loaded, so it doesn't ask yet.
    expect(fetch).not.toHaveBeenCalled()

    aMinuteLater()
    await comeBackToTab()

    expect(await screen.findByRole('button', { name: 'Refresh' })).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('A new version of CNC Patterns is out.')
    expect(String(fetch.mock.calls[0][0])).toMatch(/\/version\.json\?t=\d+$/)
  })

  it('checks when the visitor moves to another page', async () => {
    const fetch = serving('newer')
    const { rerender } = render(<UpdateBanner path="/" />)

    aMinuteLater()
    await act(async () => rerender(<UpdateBanner path="/how-to-play" />))

    expect(fetch).toHaveBeenCalledOnce()
    expect(await screen.findByRole('button', { name: 'Refresh' })).toBeInTheDocument()
  })

  it('checks at most once a minute', async () => {
    const fetch = serving('test')
    render(<UpdateBanner path="/" />)

    await comeBackToTab()
    expect(fetch).not.toHaveBeenCalled()

    aMinuteLater()
    await comeBackToTab()
    await comeBackToTab()
    expect(fetch).toHaveBeenCalledOnce()
  })

  it("doesn't check while the tab is hidden", async () => {
    const fetch = serving('newer')
    render(<UpdateBanner path="/" />)
    vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')

    aMinuteLater()
    await comeBackToTab()

    expect(fetch).not.toHaveBeenCalled()
    expect(refresh()).not.toBeInTheDocument()
  })

  it('checks the first time a tab opened in the background comes into view', async () => {
    const fetch = serving('newer')
    const hidden = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
    render(<UpdateBanner path="/" />)

    vi.setSystemTime(Date.now() + 24 * 60 * 60 * 1000)
    hidden.mockReturnValue('visible')
    await comeBackToTab()

    expect(fetch).toHaveBeenCalledOnce()
    expect(await screen.findByRole('button', { name: 'Refresh' })).toBeInTheDocument()
  })

  it('finishes a check even if the visitor changes page while it runs', async () => {
    let answer: (response: Response) => void = () => {}
    // Like a real fetch, it fails if aborted before the answer comes.
    const fetch = vi.spyOn(globalThis, 'fetch').mockImplementation(
      (_input, init) =>
        new Promise<Response>((resolve, reject) => {
          answer = resolve
          init?.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))
        }),
    )
    const { rerender } = render(<UpdateBanner path="/" />)

    aMinuteLater()
    await act(async () => rerender(<UpdateBanner path="/how-to-play" />))
    await act(async () => rerender(<UpdateBanner path="/" />))
    await act(async () => answer(new Response(JSON.stringify({ build: 'newer' }), { status: 200 })))

    expect(fetch).toHaveBeenCalledOnce()
    expect(await screen.findByRole('button', { name: 'Refresh' })).toBeInTheDocument()
  })

  it('checks on coming back through Back or Forward', async () => {
    const fetch = serving('newer')
    render(<UpdateBanner path="/" />)

    aMinuteLater()
    await act(async () => {
      window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))
    })

    expect(fetch).toHaveBeenCalledOnce()
    expect(await screen.findByRole('button', { name: 'Refresh' })).toBeInTheDocument()
  })

  it('stays hidden while the same build is deployed', async () => {
    const fetch = serving('test')
    render(<UpdateBanner path="/" />)

    aMinuteLater()
    await comeBackToTab()

    expect(fetch).toHaveBeenCalledOnce()
    expect(refresh()).not.toBeInTheDocument()
  })

  it('stays hidden when version.json cannot be read', async () => {
    const fetch = vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('offline'))
    render(<UpdateBanner path="/" />)

    aMinuteLater()
    await comeBackToTab()

    expect(fetch).toHaveBeenCalledOnce()
    expect(refresh()).not.toBeInTheDocument()
  })

  it('keeps the banner up once shown, even if a later check would fail', async () => {
    const fetch = serving('newer')
    render(<UpdateBanner path="/" />)
    aMinuteLater()
    await comeBackToTab()
    expect(await screen.findByRole('button', { name: 'Refresh' })).toBeInTheDocument()

    fetch.mockRejectedValue(new TypeError('offline'))
    aMinuteLater()
    await comeBackToTab()

    expect(fetch).toHaveBeenCalledOnce()
    expect(refresh()).toBeInTheDocument()
  })
})
