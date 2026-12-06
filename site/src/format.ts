import type { PatternStatus } from './patternTypes'

/** "Dec 5, 2026" from "2026-12-05", without the time zone shifting the day. */
export function formatDate(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  })
}

/** "2.6 MB", "15 KB". */
export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function statusLabel(status: PatternStatus): string {
  switch (status) {
    case 'ready':
      return 'Ready to cut'
    case 'in-progress':
      return 'In progress'
    case 'idea':
      return 'Idea'
    default: {
      const _exhaustive: never = status
      return _exhaustive
    }
  }
}
