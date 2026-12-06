declare module 'virtual:patterns' {
  import type { Pattern } from './patternTypes'
  /** Every pattern in the repo, newest first. */
  export const patterns: Pattern[]
}
