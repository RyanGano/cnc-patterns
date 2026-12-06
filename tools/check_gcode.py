#!/usr/bin/env python3
"""
Check G-code files against the 3018-PROVer limits in CLAUDE.md.

    python tools/check_gcode.py "patterns/<Pattern Name>"          # every .nc under it
    python tools/check_gcode.py path/to/file.nc [more.nc ...]

For each file it prints the X/Y/Z extents of every move (boundary trace and rapids included,
measured from work zero) and flags:
  * X or Y travel over the limit (X 250 mm from the spec; Y 154.2 mm, observed on the card box lids), or Z travel over 25 mm
  * moves to negative X or Y (behind the zero corner)
  * files in an SD_CARD folder whose name is over 19 characters, or that lack CR/LF line endings
  * a spindle start (M3/M4) before any X/Y move, so there was no boundary trace first

Exit code 1 if anything is flagged. Assumes absolute mm (G90 G21), which every pattern uses.
"""
import os, re, sys

LIMIT_X, LIMIT_Y, LIMIT_Z = 250.0, 154.2, 25.0   # see CLAUDE.md, "Travel limits"
SD_NAME_MAX = 19
WORD = re.compile(r'([GXYZM])\s*(-?\d+(?:\.\d+)?)', re.I)


def nc_files(args):
    for a in args:
        if os.path.isdir(a):
            for dirpath, _, names in os.walk(a):
                for n in sorted(names):
                    if n.lower().endswith(('.nc', '.gcode', '.ngc', '.tap')):
                        yield os.path.join(dirpath, n)
        else:
            yield a


def check(path):
    problems = []
    raw = open(path, 'rb').read()
    in_sd = os.path.basename(os.path.dirname(os.path.abspath(path))).upper().startswith('SD_CARD')
    if in_sd:
        name = os.path.basename(path)
        if len(name) > SD_NAME_MAX:
            problems.append(f'name is {len(name)} characters; the controller shows only {SD_NAME_MAX}')
        lf = raw.count(b'\n')
        if lf and raw.count(b'\r\n') != lf:
            problems.append('not CR/LF line endings; the SD card controller needs CR/LF')

    x = y = z = 0.0
    lo = [0.0, 0.0, 0.0]
    hi = [0.0, 0.0, 0.0]
    moved_xy = False
    traced_before_spindle = None   # set when the spindle first starts
    for line in raw.decode('ascii', 'replace').splitlines():
        line = re.sub(r'\(.*?\)|;.*', '', line)
        words = WORD.findall(line)
        if not words:
            continue
        for letter, value in words:
            letter = letter.upper(); v = float(value)
            if letter == 'X': x = v; moved_xy = True
            elif letter == 'Y': y = v; moved_xy = True
            elif letter == 'Z': z = v
            elif letter == 'M' and int(v) in (3, 4) and traced_before_spindle is None:
                traced_before_spindle = moved_xy
        for k, v in enumerate((x, y, z)):
            lo[k] = min(lo[k], v); hi[k] = max(hi[k], v)

    span_x, span_y, span_z = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    if span_x > LIMIT_X + 0.05:
        problems.append(f'X travel {span_x:.1f} mm is over the {LIMIT_X:.1f} mm limit: split it into runs')
    if span_y > LIMIT_Y + 0.05:
        problems.append(f'Y travel {span_y:.1f} mm is over the {LIMIT_Y:.1f} mm limit: split it into runs')
    if span_z > LIMIT_Z:
        problems.append(f'Z travel {span_z:.1f} mm is over the {LIMIT_Z:.0f} mm limit')
    if lo[0] < -0.001 or lo[1] < -0.001:
        problems.append(f'moves behind the zero corner (X min {lo[0]:.1f}, Y min {lo[1]:.1f})')
    if traced_before_spindle is False:
        problems.append('the spindle starts before any X/Y move: add the boundary trace first')

    summary = (f'X {lo[0]:.1f}..{hi[0]:.1f}  Y {lo[1]:.1f}..{hi[1]:.1f}  Z {lo[2]:.2f}..{hi[2]:.1f}')
    return summary, problems


def main(argv):
    if not argv:
        print(__doc__.strip()); return 2
    bad = 0
    for path in nc_files(argv):
        summary, problems = check(path)
        mark = 'FLAG' if problems else 'ok  '
        print(f'{mark} {path}\n     {summary}')
        for p in problems:
            print(f'     - {p}')
        bad += bool(problems)
    print(f'\n{bad} file(s) flagged' if bad else '\nAll files within the limits.')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
