---
name: add-pattern
description: Add a new CNC pattern to this repo — copy its files (or design them) into its own folder under patterns/, write pattern.json and its README, check the G-code against the 3018-PROVer limits, preview it on the site, and publish it to cnc-patterns.ryangano.com. Use when the user runs /add-pattern, or says "add a pattern", "add this to cnc-patterns", "put this box on the site".
---

# Add a pattern

Takes an optional pattern name and source: `/add-pattern <Pattern Name> [where the files are]`.

Read `CLAUDE.md` at the repo root first. Its machine section (travel limits, fit, bits, SD card
rules, G-code conventions) is the spec every pattern must meet. Don't restate it to the user;
apply it.

## 1. Find out what's being added

Ask with AskUserQuestion, only for what the request and the files don't already say:

- **Name.** The folder name, written the way the user says it ("First Hand Last Hand Edition 1").
  The slug is that name in lowercase words joined by hyphens.
- **Source.** One of:
  - a folder of finished files on disk (G-code, SVGs, a generator script);
  - a claude.ai artifact link (a cut list or plan page): read it with `read_artifact`;
  - an idea to design from scratch. Then this skill builds the files too, in step 3.
- **Status.** `ready` (files are final), `in-progress` (still being tuned) or `idea`.
- **Material and bits**, if the files don't say.

Never search the user's profile for the source. If they name a folder, list that folder.

## 2. Copy the files in

Make `patterns/<Pattern Name>/` and **copy** the files into it. Never move or delete the
originals: the user keeps working in them.

- Copy the working set: the G-code, SVGs, any generator script and what it reads, fonts it
  needs, preview images, the source README.
- Leave out scratch and history: `_to_delete`, `old_*`, `before_*`, backups, `__pycache__`,
  and large design originals (`.ai`, `.psd`) unless the user asks for them.
- If a generator script reads a file outside its own folder (`..\Other\art.svg`), copy that file
  into the pattern (`art/`) and change the path **in the copy only**.
- If the user's own paths appear in the copied text (`OneDrive\...`), replace them with paths
  inside the pattern folder.
- Keep G-code bytes exactly as they are. `.gitattributes` keeps git from touching line endings
  under `patterns/`; don't run anything over the files that rewrites them.

If the source is an artifact cut list, save it as `cut-list.html` in the pattern folder:

- Copy the page as it is. Where an inline drawing is too large to copy faithfully, replace it
  with a sentence that points at the matching file in `svg/`, and tell the user which ones.
- Add a back link at the top of the header:
  `<a class="backlink" href="/patterns/<slug>">← <Title></a>`, styled with
  `min-height:44px` so it's easy to tap.
- Replace the user's local paths with folder names inside the pattern.

## 3. Design the files (new designs only)

When the pattern starts as an idea, build a generator script in the pattern folder, the way
`patterns/First Hand Last Hand Edition 1/cardbox.py` does: settings at the top in mm, one SVG
and one G-code file per sheet, short SD card copies in `SD_CARD/`. Follow every rule in
`CLAUDE.md` ("Every G-code file", "Travel limits", "The SD card"). For any joint or sliding
fit, start from the fit values in `CLAUDE.md` and offer a fit coupon first.

## 4. Check the G-code

```
python tools/check_gcode.py "patterns/<Pattern Name>"
```

**Done when** every file it reports is `ok`, or the user has been told which ones are flagged
and has chosen to keep them. A file over the X or Y limit gets split into runs on one board
(run A, turn the board end-for-end, re-zero X/Y, run B). Fix new files; for copied files, report
the flags and ask before changing anything, because the originals are the user's.

## 5. Write pattern.json and the README

`pattern.json` in the pattern folder, following the field table in `CLAUDE.md`. Use
`patterns/First Hand Last Hand Edition 1/pattern.json` as the model. Set `added` to today.
Make download groups the user will want as one zip: the SD card files first (`"path":
"SD_CARD"`, so the zip unpacks straight onto a card), then re-cuts, full-name G-code, SVGs and
the generator.

`README.md` in the pattern folder: what it is, the blanks to cut (inches, face up, minimum
size), bits, the run order, the SD card files, assembly. The site shows it as the pattern's
Instructions section. If the source had a README, keep it and fix only what step 2 changed.

## 6. Preview

In `site/`: `npm ci` if `node_modules` is missing, then `npm run lint`, `npm test` and
`npm run build`. All three must pass. A bad `pattern.json` fails the build with the folder name
and the reason.

Start `site-preview` from `.claude/launch.json` with `preview_start` and check:

- the home page lists the new pattern first (newest `added` first);
- `/patterns/<slug>` shows the summary, facts, every download group and the instructions;
- the cut list opens, and its back link returns to the pattern page;
- each zip and a sample of single files download (fetch them and check the sizes match);
- no horizontal scroll at 375 px wide (`resize_window` preset `mobile`), and no console errors.

**Done when** all of that passes. Show the user a screenshot of the pattern page.

## 7. Publish

Commit on `main` with a message like `Add <Pattern Name>`, ending with the attribution lines
from the session's system reminder. Ask the user before pushing: pushing to `main` deploys the
site. Once they say yes, push, then watch the deploy (`gh run watch <id> --exit-status`) and
open `https://cnc-patterns.ryangano.com/patterns/<slug>` to confirm it's live.

## 8. Report

Lead with the pattern's live URL. Then list any G-code flags from step 4 that are still open,
any drawings left out of the cut list, and anything the user still has to do.
