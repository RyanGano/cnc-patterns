/** A pattern as the site shows it. Built from `patterns/<folder>/pattern.json` at build time. */
export interface Pattern {
  slug: string
  /** The folder under `patterns/` in the repo. */
  folder: string
  title: string
  summary: string
  /** ISO date, YYYY-MM-DD. */
  added: string
  status: PatternStatus
  machine: string
  material: string
  finishedSize: string | null
  bits: string[]
  image: { url: string; alt: string } | null
  cutListUrl: string | null
  /** The pattern's README, already rendered. It comes from the repo, so it's trusted. */
  readmeHtml: string | null
  downloads: Download[]
}

export type PatternStatus = 'ready' | 'in-progress' | 'idea'

export interface Download {
  label: string
  description: string
  zipUrl: string
  zipName: string
  files: { name: string; url: string; bytes: number }[]
}
