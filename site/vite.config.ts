/// <reference types="vitest/config" />
import { createHash } from 'node:crypto'
import { join } from 'node:path'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv, normalizePath, type Plugin } from 'vite'
import { buildStamp } from './scripts/buildStamp.ts'
import { loadPatterns, servedBytes, type LoadedPatterns } from './scripts/patterns.ts'

const PATTERNS_DIR = join(import.meta.dirname, '..', 'patterns')
const VIRTUAL_ID = 'virtual:patterns'
const RESOLVED_ID = `\0${VIRTUAL_ID}`

/**
 * Turns `patterns/` into the site's data and downloads. The app imports the pattern list
 * from `virtual:patterns`. Every file a pattern offers, and a zip per download group, is
 * served under `/files/<slug>/` by the dev server and written there by a build.
 */
function patternsPlugin(): Plugin {
  return {
    name: 'cnc-patterns',
    resolveId: (id) => (id === VIRTUAL_ID ? RESOLVED_ID : undefined),
    load(id) {
      if (id !== RESOLVED_ID) return
      const { patterns } = loadPatterns(PATTERNS_DIR)
      this.addWatchFile(PATTERNS_DIR)
      return `export const patterns = ${JSON.stringify(patterns)}`
    },
    configureServer(server) {
      // Read once, then again only after a pattern file changes.
      let loaded: LoadedPatterns | null = null
      const watched = normalizePath(PATTERNS_DIR)
      server.watcher.add(PATTERNS_DIR)
      server.watcher.on('all', (_event, file) => {
        if (!normalizePath(file).startsWith(watched)) return
        loaded = null
        const mod = server.moduleGraph.getModuleById(RESOLVED_ID)
        if (mod) server.moduleGraph.invalidateModule(mod)
        server.ws.send({ type: 'full-reload' })
      })
      server.middlewares.use((req, res, next) => {
        let path: string
        try {
          path = decodeURIComponent((req.url ?? '').split('?')[0])
        } catch {
          return next()
        }
        if (!path.startsWith('/files/')) return next()
        loaded ??= loadPatterns(PATTERNS_DIR)
        const entry = loaded.served.get(path)
        if (!entry) return next()
        res.setHeader('Content-Type', contentType(path))
        res.end(servedBytes(entry))
      })
    },
    generateBundle() {
      for (const [url, entry] of loadPatterns(PATTERNS_DIR).served) {
        this.emitFile({ type: 'asset', fileName: url.slice(1), source: servedBytes(entry) })
      }
    },
  }
}

function contentType(path: string): string {
  const ext = path.slice(path.lastIndexOf('.') + 1).toLowerCase()
  const types: Record<string, string> = {
    html: 'text/html; charset=utf-8',
    svg: 'image/svg+xml',
    png: 'image/png',
    md: 'text/markdown; charset=utf-8',
    zip: 'application/zip',
  }
  return types[ext] ?? 'application/octet-stream'
}

/** GitHub Pages serves 404.html for any unknown path, so deep links still load the app. */
const spaFallback: Plugin = {
  name: 'spa-404-fallback',
  apply: 'build',
  enforce: 'post',
  generateBundle(_options, bundle) {
    const page = bundle['index.html']
    if (page?.type !== 'asset') throw new Error('index.html missing from the bundle')
    this.emitFile({ type: 'asset', fileName: '404.html', source: page.source })
  },
}

/** Only the built site gets a policy: the dev server needs inline scripts for hot reload. */
const contentSecurityPolicy: Plugin = {
  name: 'content-security-policy',
  apply: 'build',
  transformIndexHtml: (html) =>
    html.replace(
      '<meta charset="UTF-8" />',
      `<meta charset="UTF-8" />\n    <meta http-equiv="Content-Security-Policy" content="${[
        "default-src 'self'",
        "connect-src 'self'",
        "img-src 'self' data:",
        "style-src 'self'",
        "script-src 'self'",
        "manifest-src 'self'",
        "base-uri 'self'",
        "form-action 'self'",
        "object-src 'none'",
      ].join('; ')}" />`,
    ),
}

/**
 * `version.json` beside the bundle names the build being served. An open page compares it
 * with the stamp baked into its own bundle to offer a refresh (see `useUpdateAvailable`).
 */
function buildVersion(build: string): Plugin {
  return {
    name: 'build-version',
    apply: 'build',
    generateBundle() {
      this.emitFile({ type: 'asset', fileName: 'version.json', source: JSON.stringify({ build }) })
    },
  }
}

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  // The stamp covers the app and the patterns, so adding a pattern also offers a refresh.
  // A dev server has nothing to compare against; tests get a stamp of their own.
  const buildId =
    command === 'build'
      ? createHash('sha256')
          .update(buildStamp(import.meta.dirname, env))
          .update(loadPatterns(PATTERNS_DIR).contentHash)
          .digest('hex')
          .slice(0, 16)
      : mode === 'test'
        ? 'test'
        : 'dev'
  return {
    base: '/',
    define: { __BUILD_ID__: JSON.stringify(buildId) },
    plugins: [react(), patternsPlugin(), spaFallback, contentSecurityPolicy, buildVersion(buildId)],
    build: { sourcemap: false, chunkSizeWarningLimit: 1000 },
    test: {
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.ts'],
      restoreMocks: true,
    },
  }
})
