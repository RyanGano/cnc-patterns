import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// Testing Library only unmounts by itself when Vitest's globals are on, and they're off here:
// without this, every page a test renders stays on the screen for the tests after it.
afterEach(() => cleanup())

// jsdom has no layout, so scrolling does nothing; the layout scrolls to the top on each page.
window.scrollTo = () => {}
