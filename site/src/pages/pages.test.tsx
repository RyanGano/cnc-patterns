import { render, screen, within } from '@testing-library/react'
import { RouterProvider } from 'react-router/dom'
import { describe, expect, it } from 'vitest'
import type { Pattern } from '../patternTypes'
import { createTestRouter } from '../router'

const box: Pattern = {
  slug: 'test-box',
  folder: 'Test Box',
  title: 'Test Box, Edition 1',
  summary: 'A box for tests.',
  added: '2026-12-05',
  status: 'ready',
  machine: 'Genmitsu 3018-PROVer',
  material: '5.3 mm plywood',
  finishedSize: '6 × 4 × 3 in',
  bits: ['1/8" end mill', '20° V-bit'],
  image: { url: '/files/test-box/art/lid.svg', alt: 'The lid art' },
  cutListUrl: '/files/test-box/cut-list.html',
  readmeHtml: '<h1>Test Box</h1><p>Cut slowly.</p>',
  downloads: [
    {
      label: 'SD card files',
      description: 'Copy to the card.',
      zipUrl: '/files/test-box/test-box-sd-card-files.zip',
      zipName: 'test-box-sd-card-files.zip',
      files: [
        { name: 'SD_CARD/A.nc', url: '/files/test-box/SD_CARD/A.nc', bytes: 2048 },
        { name: 'SD_CARD/B.nc', url: '/files/test-box/SD_CARD/B.nc', bytes: 3 * 1024 * 1024 },
      ],
    },
  ],
}

function visit(path: string, patterns: Pattern[] = [box]) {
  render(<RouterProvider router={createTestRouter(patterns, path)} />)
}

describe('home page', () => {
  it('lists each pattern with a link to its page', () => {
    visit('/')
    const link = screen.getByRole('link', { name: 'Test Box, Edition 1' })
    expect(link).toHaveAttribute('href', '/patterns/test-box')
    expect(screen.getByText('Ready to cut')).toBeInTheDocument()
    expect(screen.getByText('Added Dec 5, 2026')).toBeInTheDocument()
    expect(document.title).toBe('CNC Patterns')
  })

  it('says so when there are no patterns', () => {
    visit('/', [])
    expect(screen.getByText('No patterns yet.')).toBeInTheDocument()
  })
})

describe('pattern page', () => {
  it('links the cut list and offers each download group as a zip', () => {
    visit('/patterns/test-box')
    expect(screen.getByRole('heading', { level: 1, name: 'Test Box, Edition 1' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open the cut list' })).toHaveAttribute(
      'href',
      '/files/test-box/cut-list.html',
    )
    expect(screen.getByRole('link', { name: 'Download .zip' })).toHaveAttribute(
      'href',
      '/files/test-box/test-box-sd-card-files.zip',
    )
    expect(screen.getByText('2 files, 3.0 MB')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'SD_CARD/A.nc' })).toHaveAttribute('href', '/files/test-box/SD_CARD/A.nc')
    expect(document.title).toBe('Test Box, Edition 1 · CNC Patterns')
  })

  it('shows the facts and the instructions', () => {
    visit('/patterns/test-box')
    const facts = screen.getByRole('heading', { name: 'At a glance' }).nextElementSibling
    if (!(facts instanceof HTMLElement)) throw new Error('no facts list')
    expect(within(facts).getByText('5.3 mm plywood')).toBeInTheDocument()
    expect(within(facts).getByText('20° V-bit')).toBeInTheDocument()
    expect(screen.getByText('Cut slowly.')).toBeInTheDocument()
  })

  it('shows not found for an unknown pattern', () => {
    visit('/patterns/nope')
    expect(screen.getByRole('heading', { name: "That page isn't here" })).toBeInTheDocument()
  })
})

describe('unknown paths', () => {
  it('show not found with a way home', () => {
    visit('/somewhere/else')
    expect(screen.getByRole('link', { name: 'See all patterns' })).toHaveAttribute('href', '/')
  })
})
