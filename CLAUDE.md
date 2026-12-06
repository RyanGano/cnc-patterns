# CNC Patterns

A holding area for CNC router patterns. Each pattern lives in its own folder under `patterns/`,
and the site in `site/` publishes all of them at <https://cnc-patterns.ryangano.com>.

To add a pattern, use `/add-pattern` (`.claude/skills/add-pattern/SKILL.md`).

## The machine

All patterns are cut on one router. Design every toolpath for it.

| | |
|---|---|
| Router | SainSmart **Genmitsu 3018-PROVer** (GRBL), with limit switches |
| Spindle | 775 spindle; files run at 10,000 RPM |
| Controller | Offline controller reading a **micro SD card** |
| Work zero | X/Y at the **lower-left corner of the blank**, Z on the **top surface** of the blank |
| Units | G-code in mm. Blank sizes for the user are given in inches (fractions to 1/8"). Board thickness stays in mm. |
| Workholding | Double-sided tape, or clamps on wood beyond the boundary trace. Nothing may stick up more than Z +5 mm. |

### Travel limits: the hard rule

SainSmart lists the 3018-PROVer's working area as **260 × 155 × 35 mm** (X × Y × Z). The
user's rule is to back off **5 mm on each side** of every axis, so a single run must fit in:

| Axis | Spec | Design limit (one run, measured from work zero) |
|---|---|---|
| X | 260 mm | **250 mm** |
| Y | 155 mm | **145 mm** |
| Z | 35 mm | **25 mm** of total Z motion, from the lowest cut to safe-Z |

"One run" means the whole file: the boundary trace, every cut and every rapid. Check the file's
real extents, not just the part outlines.

What actually happened on this machine, which is why the rule exists:

- The card box walls as one run (X 4.4 to 274.8 mm, Y 4.4 to 154.8 mm) **hit the limit switches**.
  Split into two runs on the same board (front + back, then the board turned end-for-end for the
  sides: X ≤ 160.2 and X ≤ 112.5 mm), they're within reach.
- The base + divider as one run (Y up to 164.4 mm) **hit the limit switches**. Split into two
  runs (Y ≤ 106.5 mm and Y ≤ 55.8 mm).
- A V-bit seated too deep in the collet put Z near the bottom of its travel and **alarmed** while
  lowering. Leave 15–20 mm of a V-bit sticking out of the collet.
- Some card box files predate the 5 mm rule: `01A_LONG` (Y 148.8 mm), `01B_SHORT` (Y 154.7 mm)
  and the six lid files (Y 154.2 mm). They're within the 155 mm spec but outside the design
  limit. Don't use them as a model, and regenerate them inside the limit if they ever alarm.

Check every file with `python tools/check_gcode.py "patterns/<Pattern Name>"`. It prints each
file's extents from work zero and flags anything over these limits, SD card names over 19
characters, and missing CR/LF line endings.

When a pattern's blank is bigger than the limit, split it into runs on one board: cut run A,
turn the board end-for-end, re-zero X/Y on the new lower-left corner, cut run B. Name the files
`..A_..` and `..B_..` so they sort in order.

### Fit on this machine

The machine cuts slightly **wide**. For box joints in 5.3 mm plywood with a 1/8" end mill:

- Finger fit **−0.25 mm** per face (fingers drawn wider than the slots) was right. 0.00 to
  −0.20 were loose.
- Sliding lid tongue: **0.05 mm** thinner than its groove. Glued base tongue: **0.00 mm**.
- Divider dados exactly the board thickness.

Treat these as a starting point for a new material or bit, and cut a fit coupon first.

### Bits on hand

- **1/8" (3.175 mm) 2-flute flat end mill**, downcut. 400 mm/min feed, 120 mm/min plunge, 1 mm
  per pass. File code `EM18`.
- **20° V-bit, 0.1 mm tip** (Genmitsu 70V20) for engraving. 350 mm/min, 50 mm/min plunge,
  0.2 mm per pass, 0.5 mm deep. Small text carved solid at 150 mm/min. The tip is fragile.
  File code `VBIT`.
- **1.2 mm flat end mill**, a backup engraving bit. Never run it after a V-bit pass on the
  same part.

### The SD card

The offline controller:

- lists only files in the **root** of the card, never in folders;
- shows only the first **19 characters** of a name, so card file names are 19 characters or
  fewer (`01A_LONG_EM18.nc`, `L23_1_ENG_VBIT.nc`);
- needs **CR/LF** line endings. `.gitattributes` stores everything under `patterns/` byte for
  byte so git never changes them;
- keeps `probe.txt` and `Spindle Laser.txt` on the card. Never tell the user to delete them.

### Every G-code file

Every file a pattern ships follows the card box conventions:

1. Header comments: stock size, which face is up, the zero, and the boundary trace extents.
2. **Boundary trace first, spindle off**: rise to Z +5, trace the outer edge of everything the
   file will cut at 1500 mm/min, return to X0 Y0, then start the spindle. The user watches it to
   catch clamps and board edges before anything is cut.
3. 1 mm of wood between the board edge and the outermost cut; 3 mm of solid wood between
   neighbouring parts; small holding tabs on through-cuts.
4. One bit per file, named in the file name. When a job needs two bits, it's two files run in
   order (`_1_` then `_2_`), and the second re-zeroes Z only.

## Repo layout

```
patterns/<Pattern Name>/   one folder per pattern, named the way the user names it
  pattern.json             what the site shows: title, summary, bits, downloads (see below)
  README.md                how to cut and assemble it (shown on the pattern's page)
  cut-list.html            optional, a stand-alone cut list page
  SD_CARD/ gcode/ svg/ …   the files, as the pattern needs
site/                      the website (Vite + React + TypeScript)
.claude/skills/add-pattern the /add-pattern skill
```

Pattern folders are copies. The user's working originals stay where they were made (for
example under OneDrive); never move or delete those.

### pattern.json

`site/scripts/patterns.ts` validates it at build time, so a bad file fails the build with the
folder name and the problem.

| Field | Required | Meaning |
|---|---|---|
| `slug` | yes | URL name, lowercase words joined by hyphens: `/patterns/<slug>` |
| `title`, `summary` | yes | Shown on the list and the pattern page |
| `added` | yes | `YYYY-MM-DD`. The list is newest first. |
| `status` | yes | `ready`, `in-progress` or `idea` |
| `machine`, `material` | yes | Usually `Genmitsu 3018-PROVer`, and the stock |
| `finishedSize` | no | Free text |
| `bits` | yes | One line per bit |
| `image`, `imageAlt` | no | A picture inside the folder (SVG or PNG) |
| `cutList` | no | An HTML page inside the folder. Give it a back link to `/patterns/<slug>`. |
| `readme` | no | Markdown inside the folder |
| `downloads` | yes | Groups: `{ label, path, description }`. `path` is a file, a folder, or a list of them. |

Each download group is served file by file and as one zip. A group whose `path` is one folder
zips with that folder's files at the top level, so the SD card zip unpacks straight onto a card.

## The site

- `site/` is a Vite + React + TypeScript app. `site/vite.config.ts` has a plugin that reads
  `patterns/` (through `site/scripts/patterns.ts`), hands the page data to the app as
  `virtual:patterns`, and serves or writes every download under `/files/<slug>/`.
- Routes are real paths (`/`, `/patterns/<slug>`), never `/#/`. `404.html` is a copy of
  `index.html` so deep links load on GitHub Pages.
- Light and dark follow the device. A page left open offers a Refresh button once a new build
  is out (`useUpdateAvailable`); the build stamp covers the app and every pattern file.
- `.github/workflows/deploy.yml` lints, tests and builds on every push and pull request, and
  deploys `main` to GitHub Pages. The custom domain is set in the Pages settings; `site/public/CNAME`
  records it.

Commands, run in `site/`:

```
npm ci
npm run dev
npm run lint
npm test
npm run build     # writes site/dist
npm run preview
```

`.claude/launch.json` has `site-dev` and `site-preview` entries for the browser pane.
