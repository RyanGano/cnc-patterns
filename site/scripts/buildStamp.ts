import { createHash } from 'node:crypto'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'

/**
 * A fingerprint of what is being built. The bundle carries it and `version.json` beside the
 * bundle publishes it, so an open page can tell that a different app has been deployed.
 *
 * It hashes the app's inputs rather than taking the time, so a deploy re-run on the same
 * code, or a push that changed nothing the browser runs, doesn't tell every open page to
 * refresh. Tests and `src/test/` are left out because they are never bundled. `VITE_`
 * values are hashed because Vite inlines them into the bundle; they go in hashed, never
 * readable.
 */
const INPUTS = [
  'index.html',
  'package.json',
  'package-lock.json',
  'public',
  'src',
  'tsconfig.app.json',
  'tsconfig.json',
  'vite.config.ts',
]

/** Test setup and helpers: never bundled. */
const SKIPPED = new Set(['src/test'])

/** Long enough never to collide, short enough to read. */
const STAMP_LENGTH = 16

function filesUnder(root: string, rel: string, found: string[]): void {
  for (const entry of readdirSync(join(root, rel), { withFileTypes: true })) {
    if (entry.name.startsWith('.')) continue
    const path = `${rel}/${entry.name}`
    if (SKIPPED.has(path)) continue
    if (entry.isDirectory()) filesUnder(root, path, found)
    else if (!entry.name.includes('.test.')) found.push(path)
  }
}

/** The stamp for the web app at `root` built with `env`. Same inputs, same stamp. */
export function buildStamp(root: string, env: Record<string, string | undefined>): string {
  const files: string[] = []
  for (const input of INPUTS) {
    if (statSync(join(root, input)).isDirectory()) filesUnder(root, input, files)
    else files.push(input)
  }

  const hash = createHash('sha256')
  for (const path of files.sort()) {
    const bytes = readFileSync(join(root, path))
    // Path and length go in too, so moving or splitting content still counts as a change.
    hash.update(`${path}\0${bytes.length}\0`)
    hash.update(bytes)
  }
  for (const key of Object.keys(env).filter((k) => k.startsWith('VITE_')).sort()) {
    hash.update(`\0${key}=${env[key] ?? ''}`)
  }
  return hash.digest('hex').slice(0, STAMP_LENGTH)
}
