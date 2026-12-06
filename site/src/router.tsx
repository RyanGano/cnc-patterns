import { createBrowserRouter, createMemoryRouter, type RouteObject } from 'react-router'
import { Layout } from './components/Layout'
import { HomePage } from './pages/HomePage'
import { NotFoundPage } from './pages/NotFoundPage'
import { PatternPage } from './pages/PatternPage'
import type { Pattern } from './patternTypes'

function routes(patterns: Pattern[]): RouteObject[] {
  return [
    {
      element: <Layout />,
      children: [
        { index: true, element: <HomePage patterns={patterns} /> },
        { path: 'patterns/:slug', element: <PatternPage patterns={patterns} /> },
        { path: '*', element: <NotFoundPage /> },
      ],
    },
  ]
}

export function createAppRouter(patterns: Pattern[]) {
  return createBrowserRouter(routes(patterns))
}

/** For tests: the same routes, starting at `path`. */
export function createTestRouter(patterns: Pattern[], path: string) {
  return createMemoryRouter(routes(patterns), { initialEntries: [path] })
}
