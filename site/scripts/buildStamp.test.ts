import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { buildStamp } from './buildStamp.ts'

/** The web app's inputs in miniature. */
function fixture(): string {
  const root = mkdtempSync(join(tmpdir(), 'cnc-stamp-'))
  mkdirSync(join(root, 'src', 'pages'), { recursive: true })
  mkdirSync(join(root, 'src', 'test'), { recursive: true })
  mkdirSync(join(root, 'public'), { recursive: true })
  writeFileSync(join(root, 'src', 'test', 'setup.ts'), 'import "x"')
  writeFileSync(join(root, 'package.json'), '{"name":"cnc"}')
  writeFileSync(join(root, 'tsconfig.json'), '{}')
  writeFileSync(join(root, 'tsconfig.app.json'), '{}')
  writeFileSync(join(root, 'index.html'), '<!doctype html>')
  writeFileSync(join(root, 'package-lock.json'), '{"name":"cnc"}')
  writeFileSync(join(root, 'vite.config.ts'), 'export default {}')
  writeFileSync(join(root, 'src', 'pages', 'Game.tsx'), 'export const a = 1')
  writeFileSync(join(root, 'src', 'pages', 'Game.test.tsx'), 'it("passes", () => {})')
  writeFileSync(join(root, 'public', 'sw.js'), '// worker')
  return root
}

describe('buildStamp', () => {
  let root: string
  beforeEach(() => {
    root = fixture()
  })
  afterEach(() => {
    rmSync(root, { recursive: true, force: true })
  })

  it('is the same for the same inputs', () => {
    expect(buildStamp(root, {})).toBe(buildStamp(root, {}))
    expect(buildStamp(root, {})).toMatch(/^[0-9a-f]{16}$/)
  })

  it('changes when app source changes', () => {
    const before = buildStamp(root, {})
    writeFileSync(join(root, 'src', 'pages', 'Game.tsx'), 'export const a = 2')
    expect(buildStamp(root, {})).not.toBe(before)
  })

  it('changes when a file is added', () => {
    const before = buildStamp(root, {})
    writeFileSync(join(root, 'src', 'pages', 'Home.tsx'), 'export const b = 1')
    expect(buildStamp(root, {})).not.toBe(before)
  })

  it('changes when a served file or the lockfile changes', () => {
    const before = buildStamp(root, {})
    writeFileSync(join(root, 'public', 'sw.js'), '// worker v2')
    const afterPublic = buildStamp(root, {})
    expect(afterPublic).not.toBe(before)
    writeFileSync(join(root, 'package-lock.json'), '{"name":"cnc","x":1}')
    expect(buildStamp(root, {})).not.toBe(afterPublic)
  })

  it('changes with a VITE_ value and ignores other env', () => {
    const before = buildStamp(root, { VITE_API_URL: 'https://a.example' })
    expect(buildStamp(root, { VITE_API_URL: 'https://b.example' })).not.toBe(before)
    expect(buildStamp(root, { VITE_API_URL: 'https://a.example', HOME: '/x' })).toBe(before)
  })

  it('ignores test files and test setup', () => {
    const before = buildStamp(root, {})
    writeFileSync(join(root, 'src', 'pages', 'Game.test.tsx'), 'it("still passes", () => {})')
    writeFileSync(join(root, 'src', 'test', 'setup.ts'), 'import "y"')
    expect(buildStamp(root, {})).toBe(before)
  })

  it('changes when the compiler settings change', () => {
    const before = buildStamp(root, {})
    writeFileSync(join(root, 'tsconfig.app.json'), '{"compilerOptions":{"jsx":"react"}}')
    expect(buildStamp(root, {})).not.toBe(before)
  })
})
