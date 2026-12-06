import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { unzipSync, strFromU8 } from 'fflate'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { loadPatterns, servedBytes } from './patterns.ts'

const manifest = {
  slug: 'test-box',
  title: 'Test Box',
  summary: 'A box for tests.',
  added: '2026-12-05',
  status: 'ready',
  machine: 'Genmitsu 3018-PROVer',
  material: '6 mm plywood',
  bits: ['1/8" end mill'],
  cutList: 'cut-list.html',
  readme: 'README.md',
  downloads: [
    { label: 'SD card files', path: 'SD_CARD', description: 'Copy to the card.' },
    { label: 'Generator', path: ['make.py', 'art/lid.svg'], description: 'Makes the files.' },
  ],
}

function writePattern(root: string, folder: string, data: object = manifest) {
  const dir = join(root, folder)
  mkdirSync(join(dir, 'SD_CARD'), { recursive: true })
  mkdirSync(join(dir, 'art'), { recursive: true })
  writeFileSync(join(dir, 'pattern.json'), JSON.stringify(data))
  writeFileSync(join(dir, 'cut-list.html'), '<!doctype html><title>cut</title>')
  writeFileSync(join(dir, 'README.md'), '# Test Box\n\nCut **slowly**.')
  writeFileSync(join(dir, 'SD_CARD', 'A_EM18.nc'), 'G0 X0 Y0\r\n')
  writeFileSync(join(dir, 'SD_CARD', 'B_EM18.nc'), 'G0 X1 Y1\r\n')
  writeFileSync(join(dir, 'make.py'), 'print(1)')
  writeFileSync(join(dir, 'art', 'lid.svg'), '<svg/>')
}

describe('loadPatterns', () => {
  let root: string
  beforeEach(() => {
    root = mkdtempSync(join(tmpdir(), 'cnc-patterns-'))
  })
  afterEach(() => {
    rmSync(root, { recursive: true, force: true })
  })

  it('reads a pattern folder into page data with file and zip URLs', () => {
    writePattern(root, 'Test Box Edition 1')
    const { patterns, served } = loadPatterns(root)

    expect(patterns).toHaveLength(1)
    const p = patterns[0]
    expect(p.folder).toBe('Test Box Edition 1')
    expect(p.cutListUrl).toBe('/files/test-box/cut-list.html')
    expect(p.readmeHtml).toContain('<strong>slowly</strong>')
    expect(p.downloads[0].files.map((f) => f.url)).toEqual([
      '/files/test-box/SD_CARD/A_EM18.nc',
      '/files/test-box/SD_CARD/B_EM18.nc',
    ])
    expect(p.downloads[0].files[0].bytes).toBe(10)
    expect(p.downloads[1].zipUrl).toBe('/files/test-box/test-box-generator.zip')
    expect(served.get('/files/test-box/SD_CARD/A_EM18.nc')).toEqual({
      kind: 'file',
      path: join(root, 'Test Box Edition 1', 'SD_CARD', 'A_EM18.nc'),
    })
  })

  it('keeps G-code bytes exactly, CR/LF included', () => {
    writePattern(root, 'Box')
    const { served } = loadPatterns(root)
    const entry = served.get('/files/test-box/SD_CARD/A_EM18.nc')
    if (!entry) throw new Error('not served')
    expect(strFromU8(servedBytes(entry))).toBe('G0 X0 Y0\r\n')
  })

  it('zips a folder with its files at the top, ready to copy to the card', () => {
    writePattern(root, 'Box')
    const { served } = loadPatterns(root)
    const zip = served.get('/files/test-box/test-box-sd-card-files.zip')
    if (!zip) throw new Error('no zip')
    const files = unzipSync(servedBytes(zip))
    expect(Object.keys(files).sort()).toEqual(['A_EM18.nc', 'B_EM18.nc'])
    expect(strFromU8(files['B_EM18.nc'])).toBe('G0 X1 Y1\r\n')
  })

  it('zips a list of paths under their own names', () => {
    writePattern(root, 'Box')
    const { served } = loadPatterns(root)
    const zip = served.get('/files/test-box/test-box-generator.zip')
    if (!zip) throw new Error('no zip')
    expect(Object.keys(unzipSync(servedBytes(zip))).sort()).toEqual(['art/lid.svg', 'make.py'])
  })

  it('zips a folder the same however its path is written', () => {
    writePattern(root, 'Box', {
      ...manifest,
      downloads: [{ label: 'Card', path: './SD_CARD/', description: 'x' }],
    })
    const zip = loadPatterns(root).served.get('/files/test-box/test-box-card.zip')
    if (!zip) throw new Error('no zip')
    expect(Object.keys(unzipSync(servedBytes(zip))).sort()).toEqual(['A_EM18.nc', 'B_EM18.nc'])
  })

  it('refuses two downloads whose zips would share a name', () => {
    writePattern(root, 'Box', {
      ...manifest,
      downloads: [
        { label: 'SD card', path: 'SD_CARD', description: 'x' },
        { label: 'SD-card', path: 'make.py', description: 'y' },
      ],
    })
    expect(() => loadPatterns(root)).toThrow(/"SD-card" download's zip, test-box-sd-card\.zip, clashes/)
  })

  it('encodes awkward file names in URLs', () => {
    writePattern(root, 'Box', { ...manifest, downloads: [{ label: 'One', path: 'Lid 2+3 #1.nc', description: 'x' }] })
    writeFileSync(join(root, 'Box', 'Lid 2+3 #1.nc'), 'G0')
    const { patterns, served } = loadPatterns(root)
    expect(patterns[0].downloads[0].files[0].url).toBe('/files/test-box/Lid%202+3%20%231.nc')
    expect(served.has('/files/test-box/Lid 2+3 #1.nc')).toBe(true)
  })

  it('lists the newest pattern first', () => {
    writePattern(root, 'Old', { ...manifest, slug: 'old', added: '2025-01-01' })
    writePattern(root, 'New', { ...manifest, slug: 'new', added: '2026-06-01' })
    expect(loadPatterns(root).patterns.map((p) => p.slug)).toEqual(['new', 'old'])
  })

  it('names the folder and the problem when pattern.json is wrong', () => {
    writePattern(root, 'Bad Box', { ...manifest, slug: 'Bad Box' })
    expect(() => loadPatterns(root)).toThrow(/patterns\/Bad Box\/pattern\.json:[\s\S]*slug/)
  })

  it('refuses a download that points at a missing file', () => {
    writePattern(root, 'Box', { ...manifest, downloads: [{ label: 'X', path: 'nope', description: 'x' }] })
    expect(() => loadPatterns(root)).toThrow('patterns/Box/pattern.json names "nope", which doesn\'t exist')
  })

  it('refuses paths that leave the pattern folder', () => {
    writePattern(root, 'Box', { ...manifest, readme: '../secret.md' })
    expect(() => loadPatterns(root)).toThrow(/must stay inside the pattern folder/)
  })

  it('refuses two patterns with the same slug', () => {
    writePattern(root, 'One')
    writePattern(root, 'Two')
    expect(() => loadPatterns(root)).toThrow('two patterns use the slug "test-box"')
  })

  it('refuses a folder without pattern.json', () => {
    mkdirSync(join(root, 'Empty'))
    expect(() => loadPatterns(root)).toThrow('patterns/Empty has no pattern.json')
  })

  it('changes the content hash when any pattern file changes', () => {
    writePattern(root, 'Box')
    const before = loadPatterns(root).contentHash
    writeFileSync(join(root, 'Box', 'SD_CARD', 'A_EM18.nc'), 'G0 X9\r\n')
    expect(loadPatterns(root).contentHash).not.toBe(before)
  })
})
