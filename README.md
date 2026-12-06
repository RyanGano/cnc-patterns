# CNC Patterns

Patterns cut on a Genmitsu 3018-PROVer, with cut lists, ready-to-run G-code and the files to
make each one again.

**Site:** <https://cnc-patterns.ryangano.com>

## Patterns

Each pattern has its own folder in [`patterns/`](patterns):

- [First Hand Last Hand Edition 1](patterns/First%20Hand%20Last%20Hand%20Edition%201): a
  box-jointed card box with a sliding engraved lid and a centre divider.

## Adding a pattern

In Claude Code, run `/add-pattern`. It copies the files into a new folder, writes the
`pattern.json` the site reads, checks the G-code against the machine's travel limits, and
previews the page before publishing.

To check G-code by hand:

```
python tools/check_gcode.py "patterns/<Pattern Name>"
```

## Running the site

The site is in `site/` (Vite, React, TypeScript). It needs Node.js.

```
cd site
npm ci
npm run dev
```

`npm run build` writes the finished site to `site/dist`. Every push to `main` builds it and
publishes it to GitHub Pages.
