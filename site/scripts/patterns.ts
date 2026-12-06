import { createHash } from 'node:crypto'
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs'
import { join, posix } from 'node:path'
import { zipSync } from 'fflate'
import { marked } from 'marked'
import { z } from 'zod'
import type { Download, Pattern } from '../src/patternTypes.ts'

/**
 * Reads every `patterns/<folder>/pattern.json`, checks it against the files on disk, and
 * works out what the site serves: the page data, and each file or zip at its URL.
 */

/** A path inside the pattern folder, normalised: forward slashes, no `./`, no trailing slash. */
const relPath = z
  .string()
  .min(1)
  .refine((p) => !p.startsWith('/') && !p.split(/[\\/]/).includes('..'), 'must stay inside the pattern folder')
  .transform((p) => posix.normalize(p.replaceAll('\\', '/')).replace(/\/+$/, ''))
  .refine((p) => p !== '.' && p !== '', 'must name a file or folder inside the pattern folder')

const manifestSchema = z.strictObject({
  slug: z.string().regex(/^[a-z0-9]+(-[a-z0-9]+)*$/, 'lowercase words joined by hyphens'),
  title: z.string().min(1),
  summary: z.string().min(1),
  added: z.iso.date(),
  status: z.enum(['ready', 'in-progress', 'idea']),
  machine: z.string().min(1),
  material: z.string().min(1),
  finishedSize: z.string().min(1).optional(),
  bits: z.array(z.string().min(1)),
  image: relPath.optional(),
  imageAlt: z.string().min(1).optional(),
  cutList: relPath.optional(),
  readme: relPath.optional(),
  downloads: z.array(
    z.strictObject({
      label: z.string().min(1),
      path: z.union([relPath, z.array(relPath).min(1)]),
      description: z.string().min(1),
    }),
  ),
})

type Manifest = z.infer<typeof manifestSchema>

/** What one served URL holds. */
export type Served = { kind: 'file'; path: string } | { kind: 'zip'; entries: { name: string; path: string }[] }

export interface LoadedPatterns {
  patterns: Pattern[]
  /** URL path (decoded, starting `/files/`) → what to serve there. */
  served: Map<string, Served>
  /** Changes whenever any pattern file changes, so the build stamp follows content too. */
  contentHash: string
}

function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
}

/**
 * URL for a file path inside a pattern, each segment encoded. `+` stays as it is: it's legal
 * in a path, and static servers differ on whether they decode `%2B` back to it.
 */
function fileUrl(slug: string, rel: string): string {
  const segment = (s: string) => encodeURIComponent(s).replaceAll('%2B', '+')
  return ['/files', slug, ...rel.split('/')].map((s, i) => (i === 0 ? s : segment(s))).join('/')
}

/** Every file under `dir`, as forward-slash paths relative to `base`, sorted. */
function listFiles(base: string, rel: string): string[] {
  const full = join(base, rel)
  if (!statSync(full).isDirectory()) return [rel]
  const found: string[] = []
  for (const entry of readdirSync(full, { withFileTypes: true })) {
    if (entry.name.startsWith('.')) continue
    found.push(...listFiles(base, posix.join(rel, entry.name)))
  }
  return found.sort()
}

function mustExist(folder: string, dir: string, rel: string): void {
  if (!existsSync(join(dir, rel))) throw new Error(`patterns/${folder}/pattern.json names "${rel}", which doesn't exist`)
}

export function loadPatterns(patternsDir: string): LoadedPatterns {
  const patterns: Pattern[] = []
  const served = new Map<string, Served>()
  const hash = createHash('sha256')
  const slugs = new Set<string>()

  const folders = readdirSync(patternsDir, { withFileTypes: true })
    .filter((e) => e.isDirectory() && !e.name.startsWith('.'))
    .map((e) => e.name)
    .sort()

  for (const folder of folders) {
    const dir = join(patternsDir, folder)
    const manifestPath = join(dir, 'pattern.json')
    if (!existsSync(manifestPath)) throw new Error(`patterns/${folder} has no pattern.json`)
    const parsed = manifestSchema.safeParse(JSON.parse(readFileSync(manifestPath, 'utf8')))
    if (!parsed.success) throw new Error(`patterns/${folder}/pattern.json: ${z.prettifyError(parsed.error)}`)
    const m: Manifest = parsed.data
    if (slugs.has(m.slug)) throw new Error(`two patterns use the slug "${m.slug}"`)
    slugs.add(m.slug)

    for (const rel of listFiles(dir, '.')) {
      const clean = rel.replace(/^\.\//, '')
      const bytes = readFileSync(join(dir, clean))
      hash.update(`${folder}/${clean}\0${bytes.length}\0`)
      hash.update(bytes)
    }

    const serveFile = (rel: string): string => {
      mustExist(folder, dir, rel)
      const url = fileUrl(m.slug, rel)
      served.set(decodeURIComponent(url), { kind: 'file', path: join(dir, rel) })
      return url
    }
    const zipUrls = new Set<string>()

    const downloads: Download[] = m.downloads.map((d) => {
      const roots = typeof d.path === 'string' ? [d.path] : d.path
      roots.forEach((r) => mustExist(folder, dir, r))
      const rels = roots.flatMap((r) => listFiles(dir, r))
      const files = rels.map((rel) => ({ name: rel, url: serveFile(rel), bytes: statSync(join(dir, rel)).size }))
      // A single folder zips with its contents at the top level, ready to copy as-is.
      const single = typeof d.path === 'string' && statSync(join(dir, d.path)).isDirectory() ? `${d.path}/` : ''
      const zipName = `${m.slug}-${slugify(d.label)}.zip`
      const zipUrl = `/files/${m.slug}/${zipName}`
      if (zipUrls.has(zipUrl) || served.has(zipUrl)) {
        throw new Error(`patterns/${folder}/pattern.json: the "${d.label}" download's zip, ${zipName}, clashes with another download or file`)
      }
      zipUrls.add(zipUrl)
      served.set(zipUrl, {
        kind: 'zip',
        entries: rels.map((rel) => ({ name: single ? rel.slice(single.length) : rel, path: join(dir, rel) })),
      })
      return { label: d.label, description: d.description, zipUrl, zipName, files }
    })

    if (m.image) mustExist(folder, dir, m.image)
    if (m.cutList) mustExist(folder, dir, m.cutList)
    if (m.readme) mustExist(folder, dir, m.readme)

    patterns.push({
      slug: m.slug,
      folder,
      title: m.title,
      summary: m.summary,
      added: m.added,
      status: m.status,
      machine: m.machine,
      material: m.material,
      finishedSize: m.finishedSize ?? null,
      bits: m.bits,
      image: m.image ? { url: serveFile(m.image), alt: m.imageAlt ?? '' } : null,
      cutListUrl: m.cutList ? serveFile(m.cutList) : null,
      readmeHtml: m.readme ? marked.parse(readFileSync(join(dir, m.readme), 'utf8'), { async: false }) : null,
      downloads,
    })
  }

  patterns.sort((a, b) => b.added.localeCompare(a.added) || a.title.localeCompare(b.title))
  return { patterns, served, contentHash: hash.digest('hex') }
}

/** The bytes to serve for one entry. */
export function servedBytes(entry: Served): Uint8Array {
  if (entry.kind === 'file') return readFileSync(entry.path)
  const files: Record<string, Uint8Array> = {}
  for (const { name, path } of entry.entries) files[name] = readFileSync(path)
  return zipSync(files, { level: 6 })
}
