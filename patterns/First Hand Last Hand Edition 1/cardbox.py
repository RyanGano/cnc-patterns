#!/usr/bin/env python3
"""
Card Box generator - box-jointed card box for a SainSmart Genmitsu 3018-PROVer.

Produces, for every part:
  * an SVG (real mm size) you can import into Easel, and
  * ready-to-run GRBL G-code (mm) - zero X/Y at the lower-left corner of the
    stock blank, Z at the TOP of the stock.

Box features
  * box joints on all four corners, with dogbone reliefs so they seat fully
  * base that glues into a groove in all four walls
  * centre divider (two card stacks), glued into dados in front, back and base
  * lid that slides out over the lowered FRONT (long) wall
  * thumb notch in the back wall to push the lid out
  * lid art engraved with the small detail bit

Usage:
  python cardbox.py                       # defaults below
  python cardbox.py --thickness 5.3 --fit 0.10
  python cardbox.py --art "MyLid #3.svg" --lid-name Lid_3
  python cardbox.py --coupon-only         # just the fit test

Requires:  pip install shapely svgelements
"""
import argparse, math, os, re, sys
from shapely.geometry import Polygon, box, Point, LineString, MultiLineString
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

# --------------------------------------------------------------------------
# SETTINGS  (all mm)
# --------------------------------------------------------------------------
P = dict(
    thickness=5.3,        # MEASURE your board with calipers and set this
    inner_len=142.2,      # inside length  (two stacks side by side + divider)
    inner_wid=94.6,       # inside width   (card long edge runs this way)
    card_space=54.8,      # floor of box to underside of lid
    fit=-0.25,            # gap at each finger face  <- coupon 2 pair 5
    bit=3.175,            # main bit: 1/8" flat end mill
    detail_bit=1.2,       # lid engraving bit
    groove_w=3.4,         # base & lid grooves (wider than the bit)
    groove_d=2.7,         # groove depth into the walls
    lid_tongue_fit=0.05,  # lid tongue thinner than groove by this (slides) <- coupon 2 strip 2
    base_tongue_fit=0.00, # base tongue thinner than groove (glued)        <- coupon 2 strip 3
    tongue_gap=0.4,       # tongue stops this short of the groove bottom
    field_gap=0.3,        # gap between raised lid/base panel and the walls
    base_lift=3.0,        # wall below the base groove
    lid_lip=2.5,          # wall above the lid groove
    dado_d=2.5,           # divider dado depth in front/back
    dado_fit=0.00,        # divider slots = exactly the board thickness
    base_dado_d=1.5,      # divider dado depth in the base
    divider_trim=0.2,     # divider edges that go into slots are cut this much thinner (one face)
    notch_r=12.7,         # thumb notch radius in the back wall (1/2")
    # position divots in the wall base grooves: at every corner both walls carry
    # the same count (box RIGHT corners 1, LEFT corners 2), so they show which
    # wall goes where and which edge is the bottom. Hidden by the base tongue.
    divot_below=0.5,      # divot floor this far below the base groove floor
    divot_in=(10.0, 15.0),  # divot centres from the end of the wall
    finger_target=7.5,    # approximate finger width
    # fit coupon 2 (coupon 1 was 0.00..0.20 and 0.15..0.45: all too loose on this machine)
    coupon_fits=[-0.05, -0.10, -0.15, -0.20, -0.25],   # pairs 1..5 (negative = tighter than drawn)
    coupon_strips=[0.10, 0.05, 0.00],                  # strips 1..3 (tongue thinner than groove by)
    # machining
    edge_wood=1.0,        # wood left between the board edge and the outer edge of the cut
    cut_gap_wood=3.0,     # solid wood left between the cuts of neighbouring parts (for tabs)
    trace_feed=1500,      # boundary-trace speed (spindle off) at the start of every file
    safe_z=5.0,
    through_extra=0.3,    # cut this far below the board
    doc=1.0,              # depth per pass, 1/8" bit
    feed=400, plunge=120, rpm=10000,
    stepover=0.45,        # pocket stepover as fraction of bit
    tab_w=5.0, tab_h=1.2, tabs=4,
    engrave_depth=0.6, engrave_doc=0.3, engrave_feed=300, engrave_plunge=80,
    engrave_tool='1.2mm',  # label used in file names
)

# Engraving tool presets (--engrave-bit)
ENGRAVE_BITS = {
    # flat 1.2 mm end mill: line width = 1.2 mm at any depth
    '1.2mm': dict(detail_bit=1.2, engrave_depth=0.6, engrave_doc=0.3, notch_depth=1.0,
                  engrave_feed=300, engrave_plunge=80, engrave_tool='FLAT-1.2mm-bit',
                  tool_desc='1.2mm flat end mill'),
    # Genmitsu 70V20: 20 deg V-bit, 0.1 mm tip. width = 0.1 + 2*depth*tan(10deg)
    # 0.5 mm deep -> ~0.28 mm line. Light passes: the tip is fragile.
    'vbit20': dict(detail_bit=0.1 + 2 * 0.5 * math.tan(math.radians(10)),
                   engrave_depth=0.5, engrave_doc=0.2, engrave_feed=350,
                   notch_depth=3.0,   # zero notch: cone ~1.2 mm across at the corner
                   engrave_plunge=50, engrave_tool='VBIT-20deg',
                   # small text is carved out solid (not outlined): shallower, slow,
                   # concentric passes 0.15 mm apart (line width ~0.24 mm at 0.4 deep)
                   fill_depth=0.4, fill_doc=0.2, fill_feed=150, fill_plunge=30,
                   fill_width=0.1 + 2 * 0.4 * math.tan(math.radians(10)), fill_step=0.15,
                   tool_desc='20deg V-bit, 0.1mm tip (Genmitsu 70V20)'),
}

# --------------------------------------------------------------------------
# geometry helpers
# --------------------------------------------------------------------------
def finger_intervals(height, target):
    n = max(3, int(round(height / target)))
    if n % 2 == 0:
        n += 1
    p = height / n
    return [(i * p, (i + 1) * p) for i in range(n)]


def notch_end(panel, p_len, p_h, end, notches, T, fit, r):
    """Cut finger notches (v intervals) at one end of a panel lying in u-v.
    end='L' -> u in [0,T], 'R' -> u in [p_len-T, p_len]. Adds dogbones."""
    cuts = []
    for v0, v1 in notches:
        # each part's notch is widened by fit/2, so the gap at every finger
        # face is exactly `fit`
        a = v0 - fit / 2 if v0 > 1e-6 else -1.0
        b = v1 + fit / 2 if v1 < p_h - 1e-6 else p_h + 1.0
        if end == 'L':
            cuts.append(box(-1.0, a, T, b))
            ux, sx = T, 1
        else:
            cuts.append(box(p_len - T, a, p_len + 1.0, b))
            ux, sx = p_len - T, -1
        rr = r + 0.05
        for vy, sy in ((a, -1), (b, 1)):
            if 0 < vy < p_h:   # internal corner -> dogbone
                c = (ux - sx * r / math.sqrt(2), vy - sy * r / math.sqrt(2))  # into the notch
                cuts.append(Point(c).buffer(rr, 32))
    return panel.difference(unary_union(cuts))


class Part:
    def __init__(self, name, outline, pockets=(), notes=''):
        self.name = name
        self.outline = outline          # Polygon (u-v, mm, y up)
        self.pockets = list(pockets)    # [(Polygon region, depth, label)]
        self.engrave = []               # list of LineStrings
        self.fill = []                  # polygons carved out solid (small text)
        self.divots = []                # (u, v) plunge points, see divot_below
        self.notes = notes


def build(P):
    T = P['thickness']; r = P['bit'] / 2
    Lin, Win = P['inner_len'], P['inner_wid']
    L, W = Lin + 2 * T, Win + 2 * T
    w, d = P['groove_w'], P['groove_d']
    b = P['base_lift']
    g_base = w - P['base_tongue_fit']
    g_lid = w - P['lid_tongue_fit']
    zg = b + T + P['card_space']            # lid groove bottom = front wall top
    lip = max(P['lid_lip'], T - w)
    H = zg + w + lip
    Hf = zg
    floor = b + T
    div_top = H - P['notch_r'] - 1.0
    dado_w = T + P['dado_fit']
    fit = P['fit']

    back_iv = finger_intervals(H, P['finger_target'])
    front_iv = finger_intervals(Hf, P['finger_target'])
    back_tabs = back_iv[0::2]; back_notches = back_iv[1::2]
    front_tabs = front_iv[0::2]; front_notches = front_iv[1::2]

    parts = []
    # ---- FRONT (lowered) -------------------------------------------------
    pan = box(0, 0, L, Hf)
    for e in 'LR':
        pan = notch_end(pan, L, Hf, e, front_notches, T, fit, r)
    pk = [(box(T - d, b, L - (T - d), b + w), d, 'base groove'),
          (box(L / 2 - dado_w / 2, b + w - 0.01, L / 2 + dado_w / 2, div_top + r + 0.5),
           P['dado_d'], 'divider dado')]
    parts.append(Part('Front', pan, pk, 'inside face up; lid slides out over this wall'))
    # divots: centred in the base groove. Seen inside face up, the front's u=0
    # end is the box RIGHT; the back's u=0 end is the box LEFT.
    dv = b + w / 2
    near, far = P['divot_in']
    parts[-1].divots = [(near, dv), (L - near, dv), (L - far, dv)]

    # ---- BACK -------------------------------------------------------------
    pan = box(0, 0, L, H)
    for e in 'LR':
        pan = notch_end(pan, L, H, e, back_notches, T, fit, r)
    pan = pan.difference(Point(L / 2, H).buffer(P['notch_r'], 64))
    pk = [(box(T - d, b, L - (T - d), b + w), d, 'base groove'),
          (box(T - d, zg, L - (T - d), zg + w), d, 'lid groove'),
          (box(L / 2 - dado_w / 2, b + w - 0.01, L / 2 + dado_w / 2, div_top + r + 0.5),
           P['dado_d'], 'divider dado')]
    parts.append(Part('Back', pan, pk, 'inside face up; thumb notch on top edge'))
    parts[-1].divots = [(near, dv), (far, dv), (L - near, dv)]

    # ---- SIDES --------------------------------------------------------------
    # side notches = where the front/back have tabs
    for name, front_end in (('Side_Left', 'L'), ('Side_Right', 'R')):
        back_end = 'R' if front_end == 'L' else 'L'
        pan = box(0, 0, W, H)
        pan = notch_end(pan, W, H, front_end, front_tabs, T, fit, r)
        pan = notch_end(pan, W, H, back_end, back_tabs, T, fit, r)
        if front_end == 'L':
            lidg = box(-1.0, zg, W - (T - d), zg + w)
        else:
            lidg = box(T - d, zg, W + 1.0, zg + w)
        pk = [(box(T - d, b, W - (T - d), b + w), d, 'base groove'),
              (lidg, d, 'lid groove (open at front end)')]
        side = 'LEFT' if front_end == 'L' else 'RIGHT'
        parts.append(Part(name, pan, pk,
                          f'{side} side, inside face up; FRONT end is on the {"left" if front_end=="L" else "right"}'))
        ins = P['divot_in'][:2 if side == 'LEFT' else 1]
        parts[-1].divots = [(u, dv) for u in ins] + [(W - u, dv) for u in ins]

    # ---- BASE ---------------------------------------------------------------
    c, fg = P['tongue_gap'], P['field_gap']
    x0, x1 = T - d + c, L - (T - d) - c
    y0, y1 = T - d + c, W - (T - d) - c
    out = box(x0, y0, x1, y1)
    field = box(T + fg, T + fg, L - T - fg, W - T - fg)
    rab = out.buffer(r + 0.6, join_style=2).difference(field)
    bd = box(L / 2 - dado_w / 2, T + fg - r - 1, L / 2 + dado_w / 2, W - T - fg + r + 1)
    pk = [(rab, T - g_base, 'rabbet -> tongue %.2f' % g_base),
          (bd, P['base_dado_d'], 'divider dado')]
    parts.append(Part('Base', out, pk, 'inside (top) face up'))

    # ---- LID ----------------------------------------------------------------
    out = box(x0, 0, x1, W - (T - d) - c)
    field = box(T + fg, -5, L - T - fg, W - T - fg)
    rab = out.buffer(r + 0.6, join_style=2).difference(field)
    lid = Part('Lid', out, [(rab, T - g_lid, 'rabbet -> tongue %.2f' % g_lid)],
               'top face up; FRONT edge (no rabbet) is at the bottom (Y=0)')
    lid.field = box(T + fg, 0, L - T - fg, W - T - fg)
    parts.append(lid)

    # ---- DIVIDER ------------------------------------------------------------
    dw = Win + 2 * (P['dado_d'] - 0.3)
    dz0 = floor - P['base_dado_d']
    dh = div_top - dz0
    # Board thickness varies, so a full-thickness divider can bind in slots cut
    # exactly the board thickness. Step the top face down along the two ends
    # (into the front/back slots) and the bottom edge (into the base slot),
    # 0.5 mm past where each edge goes in. The top edge stays full thickness.
    dout = box(0, 0, dw, dh)
    pk = []
    if P.get('divider_trim', 0) > 0:
        ins = P['dado_d'] - 0.3 + 0.5
        keep = box(ins, P['base_dado_d'] + 0.5, dw - ins, dh + 10)
        drab = dout.buffer(r + 0.6, join_style=2).difference(keep)
        pk = [(drab, P['divider_trim'], 'edge trim %.2f thinner for the slots' % P['divider_trim'])]
    parts.append(Part('Divider', dout, pk, 'either face up'))

    dims = dict(L=L, W=W, H=H, Hf=Hf, zg=zg, floor=floor, div_top=div_top,
                g_base=g_base, g_lid=g_lid, back_iv=back_iv, front_iv=front_iv,
                divider=(dw, dh), compartment=((Lin - T) / 2, Win))
    return parts, dims


# --------------------------------------------------------------------------
# lid art
# --------------------------------------------------------------------------
EDITION_SLOT = (387.1, 74.85)   # centre (pt) of the "2" in "#2 of 7" on the lid art


def _glyph_polys(e):
    import svgelements as se
    from shapely.geometry import Polygon
    rings = []
    for sub in e.as_subpaths():
        sp = se.Path(sub)
        n = max(16, int(sp.length() / 0.2))
        pts = [(p.x, p.y) for p in (sp.point(i / n) for i in range(n + 1)) if p is not None]
        if len(pts) > 3:
            rings.append(Polygon(pts).buffer(0))
    g = None
    for r_ in rings:                         # even-odd fill
        g = r_ if g is None else g.symmetric_difference(r_)
    return g


def font_digit(ch, font, ref):
    """Outline of digit `ch` from a TTF, rotated like the lid text and
    thickened to match the stroke weight of `ref` (shapely polygon of the
    original glyph). Returns a shapely geometry in art (pt) coordinates."""
    from matplotlib.textpath import TextPath
    from matplotlib.font_manager import FontProperties
    from shapely.affinity import translate, scale
    tp = TextPath((0, 0), ch, size=100, prop=FontProperties(fname=font))
    g = None
    for poly in tp.to_polygons():
        if len(poly) > 3:
            p_ = Polygon(poly).buffer(0)
            g = p_ if g is None else g.symmetric_difference(p_)
    # font glyph is (gx right, gy up); lid text is rotated so up = -x, advance = -y
    rx0, ry0, rx1, ry1 = ref.bounds
    ref_h = rx1 - rx0
    ref_w = ref.area / (ref.exterior.length / 2 + sum(i.length for i in ref.interiors) / 2)
    gx0, gy0, gx1, gy1 = g.bounds
    for _ in range(3):                      # fit height after thickening
        s = ref_h / (gy1 - gy0)
        gs = scale(g, s, s, origin=(0, 0))
        fw = gs.area / (gs.exterior.length / 2 + sum(i.length for i in gs.interiors) / 2) \
            if gs.geom_type == 'Polygon' else ref_w
        gb = gs.buffer(max(0.0, (ref_w - fw) / 2), quad_segs=8)
        h_now = gb.bounds[3] - gb.bounds[1]
        g = scale(g, ref_h / h_now, ref_h / h_now, origin=(0, 0)); gx0, gy0, gx1, gy1 = g.bounds
    b = gb.bounds
    from shapely.affinity import affine_transform
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    # x_svg = -(gy - cy) + slotx ; y_svg = -(gx - cx) + sloty
    tx, ty = EDITION_SLOT
    return affine_transform(gb, [0, -1, -1, 0, tx + cy, ty + cx])


def load_art(path, field, P, edition=None, font=None):
    """Return engraving polylines from an Illustrator SVG lid file.
    Uses every visible stroked path; hidden layers are skipped.
    The art's inner panel (or whole page) is scaled to fit the lid field."""
    import svgelements as se
    import xml.etree.ElementTree as ET
    src = open(path, encoding='utf-8').read()
    # find classes with display:none, then drop groups using them
    hidden = set(re.findall(r'\.(st\d+)\{[^}]*display:none', src))
    ET.register_namespace('', 'http://www.w3.org/2000/svg')
    ET.register_namespace('xlink', 'http://www.w3.org/1999/xlink')
    root = ET.fromstring(src)
    def prune(el):
        for ch in list(el):
            cls = set((ch.get('class') or '').split())
            if cls & hidden or 'display:none' in (ch.get('style') or ''):
                el.remove(ch)
            else:
                prune(ch)
    prune(root)
    tmp = '/tmp/_art.svg'
    ET.ElementTree(root).write(tmp)
    svg = se.SVG.parse(tmp)
    vb = svg.viewbox
    vw, vh = (vb.width, vb.height) if vb else (svg.width, svg.height)
    lines = []
    fills = []      # (art coords) polygons to carve out solid
    paths = [e for e in svg.elements() if isinstance(e, se.Path)
             and e.stroke is not None and e.stroke.value is not None]
    def unfilled(e):   # the small edition text is drawn as outline-only glyphs
        return e.fill is None or e.fill.value is None
    if edition:
        def near(e, c):
            bb = e.bbox(); return bb and abs((bb[0] + bb[2]) / 2 - c[0]) < 2 and abs((bb[1] + bb[3]) / 2 - c[1]) < 2
        slot = [e for e in paths if near(e, EDITION_SLOT)]
        if not slot:
            sys.exit('edition digit not found on this art - use the original lid SVG')
        ref = _glyph_polys(slot[0])
        paths.remove(slot[0])
        if str(edition) == '7':          # reuse your own hand-drawn 7 from "of 7"
            seven = [e for e in paths if near(e, (387.0, 32.05))][0]
            g7 = _glyph_polys(seven)
            from shapely.affinity import translate
            b7, br = g7.bounds, ref.bounds   # align glyph tops (-x) and centres along the line
            new = translate(g7, br[0] - b7[0], (br[1] + br[3]) / 2 - (b7[1] + b7[3]) / 2)
        elif str(edition) == '2':
            new = ref
        else:
            new = font_digit(str(edition), font, ref)
        fills.append(new)
    for e in paths:
        bb = e.bbox()
        if bb is None or (bb[2] - bb[0]) < 0.5 and (bb[3] - bb[1]) < 0.5:
            continue
        if (bb[2] - bb[0]) >= vw * 0.98 and (bb[3] - bb[1]) >= vh * 0.98:
            continue   # page frame
        if unfilled(e) and P.get('fill_width'):
            g = _glyph_polys(e)
            if g is not None and not g.is_empty:
                fills.append(g)
                continue
        for sub in e.as_subpaths():
            sp = se.Path(sub)
            n = max(8, int(sp.length() / 0.8))
            pts = [sp.point(i / n) for i in range(n + 1)]
            pts = [(p.x, p.y) for p in pts if p is not None]
            if len(pts) > 1:
                lines.append(pts)
    # Art was drawn on the old lid; its visible panel is inset from the page.
    # Map the page minus that 7.56pt border onto the lid field.
    inset = 7.56 if abs(vw - 419.4) < 1 else 0.0
    ax0, ay0, aw, ah = inset, inset, vw - 2 * inset, vh - 2 * inset
    fx0, fy0, fx1, fy1 = field.bounds
    fw, fh = fx1 - fx0 - 2, fy1 - fy0 - 2
    s = min(fw / aw, fh / ah)
    cx, cy = (fx0 + fx1) / 2, (fy0 + fy1) / 2
    clip = field.buffer(-1.0 - P['detail_bit'] / 2)
    out = []
    for pts in lines:
        q = [(cx + (x - ax0 - aw / 2) * s, cy - (y - ay0 - ah / 2) * s) for x, y in pts]
        g = LineString(q).intersection(clip)
        for seg in getattr(g, 'geoms', [g]):
            if isinstance(seg, LineString) and seg.length > 0.3:
                out.append(seg)
    from shapely.affinity import affine_transform
    m = [s, 0, 0, -s, cx - (ax0 + aw / 2) * s, cy + (ay0 + ah / 2) * s]
    fill_out = []
    for g in fills:
        g = affine_transform(g, m).intersection(field.buffer(-1.0))
        fill_out += [p_ for p_ in getattr(g, 'geoms', [g]) if p_.geom_type == 'Polygon' and p_.area > 0.01]
    if not P.get('fill_width'):           # flat bit: no solid carving, outline them instead
        out += [LineString(rg) for g in fill_out for rg in rings_of(g)]
        fill_out = []
    return out, s, fill_out


# --------------------------------------------------------------------------
# G-code
# --------------------------------------------------------------------------
def _safe_comment(ln):
    """GRBL ends a comment at the first ')': keep exactly one ( ... ) per comment line."""
    if ln.startswith('('):
        inner = ln[1:-1] if ln.endswith(')') else ln[1:]
        return '(' + inner.replace('(', '[').replace(')', ']') + ')'
    return ln


class G:
    def __init__(self, P, tool, title, tool_r=None):
        self.P = P
        self.tool_r = P['bit'] / 2 if tool_r is None else tool_r
        self.l = ['(%s)' % title, '(tool: %s)' % tool,
                  '(zero X/Y = lower-left corner of stock, Z = top of stock)',
                  'G21 G90 G17 G94', 'G0 Z%.3f' % P['safe_z'],
                  'M3 S%d' % P['rpm'], 'G4 P3']
        self.z = P['safe_z']
        self.x = self.y = 0.0
        self.min = [1e9, 1e9, 1e9]; self.max = [-1e9, -1e9, -1e9]
        self.cmin = [1e9, 1e9]; self.cmax = [-1e9, -1e9]   # tool-centre extents of cutting moves

    def _cut(self, x, y):
        self.cmin = [min(self.cmin[0], x), min(self.cmin[1], y)]
        self.cmax = [max(self.cmax[0], x), max(self.cmax[1], y)]

    def _track(self, x=None, y=None, z=None):
        for i, v in enumerate((x, y, z)):
            if v is not None:
                self.min[i] = min(self.min[i], v); self.max[i] = max(self.max[i], v)

    def rapid_to(self, x, y):
        self.retract()
        self.l.append('G0 X%.3f Y%.3f' % (x, y)); self._track(x, y)
        self.x, self.y = x, y

    def retract(self):
        if self.z < self.P['safe_z']:
            self.l.append('G0 Z%.3f' % self.P['safe_z']); self.z = self.P['safe_z']

    def zmove(self, z, f):
        if abs(z - self.z) > 1e-4:
            if z > self.z:
                self.l.append('G0 Z%.3f' % z)
            else:
                if self.z > 0.5:
                    self.l.append('G0 Z0.500')
                self.l.append('G1 Z%.3f F%d' % (z, f))
            self.z = z; self._track(z=z)
            if z < 0:
                self._cut(self.x, self.y)

    def line(self, x, y, f):
        self.l.append('G1 X%.3f Y%.3f F%d' % (x, y, f)); self._track(x, y)
        if self.z < 0:
            self._cut(self.x, self.y); self._cut(x, y)
        self.x, self.y = x, y

    def extent(self):
        """Outer edge of every cut: tool-centre extents + tool radius."""
        r = self.tool_r
        return (max(0.0, self.cmin[0] - r), max(0.0, self.cmin[1] - r),
                self.cmax[0] + r, self.cmax[1] + r)

    def boundary_trace(self):
        """Spindle-off preview: lift to safe Z, trace the outer edge of everything
        this file cuts (tool-centre extents + tool radius), return to X0 Y0."""
        if self.cmax[0] < self.cmin[0]:
            return []
        x0, y0, x1, y1 = getattr(self, 'trace_rect', None) or self.extent()
        f = self.P.get('trace_feed', 1500)
        return ['(BOUNDARY TRACE - spindle OFF - Z+%g then the outer edge of all cuts)' % self.P['safe_z'],
                '(X %.1f to %.1f, Y %.1f to %.1f mm - check the bit clears clamps and stays on the board)' % (x0, x1, y0, y1),
                'M5', 'G0 Z%.3f' % self.P['safe_z'], 'G0 X0 Y0',
                'G1 X%.3f Y%.3f F%d' % (x0, y0, f), 'G1 X%.3f Y%.3f' % (x1, y0),
                'G1 X%.3f Y%.3f' % (x1, y1), 'G1 X%.3f Y%.3f' % (x0, y1),
                'G1 X%.3f Y%.3f' % (x0, y0), 'G0 X0 Y0', 'G4 P1', '(END BOUNDARY TRACE)'] + (
               ['(ZERO CHECK - bit drops to 1 mm above X0 Y0 for 4 s: it should sit right over the corner notch, or the bare corner on a first run)',
                'G0 Z1.000', 'G4 P4', 'G0 Z%.3f' % self.P['safe_z']] if getattr(self, 'zero_check', False) else [])

    def end(self):
        self.retract()
        self.l += ['M5', 'G0 X0 Y0', 'M30']
        i = next(k for k, ln in enumerate(self.l) if ln.startswith('M3'))
        self.l[i:i] = self.boundary_trace()
        return '\n'.join(map(_safe_comment, self.l)) + '\n'


def depth_layers(total, doc):
    n = max(1, math.ceil(total / doc - 1e-6))
    return [-total * (i + 1) / n for i in range(n)]


def rings_of(geom):
    gs = getattr(geom, 'geoms', [geom])
    out = []
    for g in gs:
        if g.is_empty:
            continue
        g = orient(g, 1.0)
        out.append(list(g.exterior.coords))
        out += [list(i.coords) for i in g.interiors]
    return out


def pocket(gc, region, depth, P, dx, dy):
    r = P['bit'] / 2
    step = P['bit'] * P['stepover']
    rings = []
    cur = region.buffer(-r, join_style=1)
    if cur.is_empty:
        raise ValueError('pocket narrower than bit')
    while not cur.is_empty:
        rings.append(rings_of(cur))
        cur = cur.buffer(-step, join_style=1)
    rings = [rg for lvl in reversed(rings) for rg in lvl]   # inner first
    for z in depth_layers(depth, P['doc']):
        for rg in rings:
            gc.rapid_to(rg[0][0] + dx, rg[0][1] + dy)
            gc.zmove(z, P['plunge'])
            for x, y in rg[1:]:
                gc.line(x + dx, y + dy, P['feed'])


def profile(gc, outline, P, dx, dy, T):
    r = P['bit'] / 2
    path = orient(outline.buffer(r, join_style=1, quad_segs=12), 1.0)
    pts = list(path.exterior.coords)[:-1]
    # tab windows on the longest straight segments
    segs = sorted(((math.dist(pts[i], pts[(i + 1) % len(pts)]), i) for i in range(len(pts))),
                  reverse=True)
    tabsegs = [i for ln, i in segs if ln > P['tab_w'] + 4 * r + 6][:P['tabs']]
    # rotate so we start at the middle of a non-tab long segment
    start = next((i for ln, i in segs if i not in tabsegs), 0)
    pts = pts[start:] + pts[:start]
    tabsegs = [(i - start) % len(pts) for i in tabsegs]
    half = P['tab_w'] / 2 + r
    total = T + P['through_extra']
    tab_top = -T + P['tab_h']
    layers = depth_layers(total, P['doc'])
    layers.append(layers[-1])          # spring / finishing pass
    n = len(pts)
    gc.rapid_to(pts[0][0] + dx, pts[0][1] + dy)
    for z in layers:
        gc.zmove(z, P['plunge'])
        for i in range(n):
            a, bpt = pts[i], pts[(i + 1) % n]
            if i in tabsegs and z < tab_top:
                ln = math.dist(a, bpt); m = ln / 2
                def at(t):
                    return (a[0] + (bpt[0] - a[0]) * t / ln, a[1] + (bpt[1] - a[1]) * t / ln)
                p1, p2 = at(m - half), at(m + half)
                gc.line(p1[0] + dx, p1[1] + dy, P['feed'])
                gc.zmove(tab_top, P['plunge'])
                gc.line(p2[0] + dx, p2[1] + dy, P['feed'])
                gc.zmove(z, P['plunge'])
            gc.line(bpt[0] + dx, bpt[1] + dy, P['feed'])
    gc.retract()
    return path


def zero_notch(gc, P):
    """Drill the detail bit straight down at X0 Y0 (the board corner) in small
    pecks. Left behind: a notch whose point is exactly the work zero, so the
    zero can be found again after an alarm or a moved board."""
    gc.l.append('(ZERO NOTCH at X0 Y0, %.1f mm deep - re-find zero here after an alarm)' % P['notch_depth'])
    gc.rapid_to(0.0, 0.0)
    for z in depth_layers(P['notch_depth'], 0.3):
        gc.zmove(z, P['engrave_plunge'])
        gc.l.append('G0 Z0.500'); gc.z = 0.5
    gc.retract()


def divots(gc, part, P, dx, dy):
    """Plunge the main bit at each of the part's divot points, down to
    divot_below under the base groove floor (the groove is already cut)."""
    if not part.divots:
        return
    depth = P['groove_d'] + P['divot_below']
    gc.l.append('(%s position divots: %d, %.1f mm deep, in the base groove)' % (part.name, len(part.divots), depth))
    for u, v in part.divots:
        gc.rapid_to(u + dx, v + dy)
        for z in depth_layers(depth, P['doc']):
            gc.zmove(z, P['plunge'])
        gc.retract()


def divot_svg(part, P, dx, dy, H):
    return ''.join('<circle id="%s_divot_%.2fmm" cx="%.3f" cy="%.3f" r="%.3f" fill="#444"/>'
                   % (part.name, P['groove_d'] + P['divot_below'], u + dx, H - (v + dy), P['bit'] / 2)
                   for u, v in part.divots)


def engrave(gc, lines, P, dx, dy):
    for z in depth_layers(P['engrave_depth'], P['engrave_doc']):
        for ln in lines:
            c = list(ln.coords)
            gc.rapid_to(c[0][0] + dx, c[0][1] + dy)
            gc.zmove(z, P['engrave_plunge'])
            for x, y in c[1:]:
                gc.line(x + dx, y + dy, P['engrave_feed'])


def engrave_fill(gc, polys, P, dx, dy):
    """Carve polygons out solid with the V-bit, slow. Passes go from the middle
    of each stroke OUTWARD, so the visible edges (the letter outline and the
    edge of every hole, like the middle of a 6 or e) are cut last, as light
    finishing passes with the waste already gone: less chipping/tear-out."""
    w, st = P['fill_width'], P['fill_step']
    for z in depth_layers(P['fill_depth'], P['fill_doc']):
        for poly in polys:
            offs, o = [], w / 2
            while True:
                g = poly.buffer(-o, join_style=1)
                if g.is_empty:
                    if offs and o - offs[-1] > st / 2 + 1e-6:   # clean up the middle
                        o = offs[-1] + st / 2; continue
                    break
                offs.append(o); o += st
            if not offs:                        # stroke thinner than the bit: cut its centre
                offs = [0.0]
            for o in reversed(offs):            # innermost first, outline + hole edges last
                g = poly.buffer(-o, join_style=1) if o else poly
                for rg in rings_of(g) if o else [list(poly.exterior.coords)]:
                    gc.rapid_to(rg[0][0] + dx, rg[0][1] + dy)
                    gc.zmove(z, P['fill_plunge'])
                    for x, y in rg[1:]:
                        gc.line(x + dx, y + dy, P['fill_feed'])


def part_gcode(part, P, T):
    mx = _margin(P) + P['bit'] / 2
    x0, y0, x1, y1 = part.outline.bounds
    dx, dy = mx - x0, mx - y0
    stock = (x1 - x0 + 2 * mx, y1 - y0 + 2 * mx)
    gc = G(P, '1/8in (3.175mm) flat end mill', part.name)
    gc.l.insert(1, '(stock blank: %.1f x %.1f mm, %.2f mm thick)' % (stock[0], stock[1], T))
    for reg, depth, label in part.pockets:
        gc.l.append('(pocket: %s, %.2f deep)' % (label, depth))
        pocket(gc, reg, depth, P, dx, dy)
    divots(gc, part, P, dx, dy)
    gc.l.append('(profile cut-out with %d holding tabs + finishing pass)' % P['tabs'])
    profile(gc, part.outline, P, dx, dy, T)
    return gc, (dx, dy), stock


# --------------------------------------------------------------------------
# SVG
# --------------------------------------------------------------------------
def poly_d(geom, dx, dy, H):
    d = []
    for rg in rings_of(geom):
        d.append('M' + ' L'.join('%.3f,%.3f' % (x + dx, H - (y + dy)) for x, y in rg) + ' Z')
    return ' '.join(d)


def part_svg(part, P, offset, stock):
    dx, dy = offset
    Wd, Hd = stock
    o = ['<svg xmlns="http://www.w3.org/2000/svg" width="%.3fmm" height="%.3fmm" viewBox="0 0 %.3f %.3f">'
         % (Wd, Hd, Wd, Hd),
         '<title>%s - %s</title>' % (part.name, part.notes)]
    colors = ['#9e9e9e', '#6d6d6d', '#c2c2c2']
    for i, (reg, depth, label) in enumerate(part.pockets):
        o.append('<path id="pocket_%d_%s_%.2fmm" fill="%s" stroke="none" d="%s"/>'
                 % (i + 1, re.sub(r'\W+', '_', label), depth, colors[i % 3],
                    poly_d(reg.intersection(part.outline.buffer(P['bit'])), dx, dy, Hd)))
    o.append('<path id="cut_outside_through" fill="none" stroke="#000" stroke-width="0.2" d="%s"/>'
             % poly_d(part.outline, dx, dy, Hd))
    o.append(divot_svg(part, P, dx, dy, Hd))
    if part.engrave:
        d = ' '.join('M' + ' L'.join('%.3f,%.3f' % (x + dx, Hd - (y + dy)) for x, y in ln.coords)
                     for ln in part.engrave)
        o.append('<path id="engrave_on_path_%.2fmm" fill="none" stroke="#d00" stroke-width="%.2f" d="%s"/>'
                 % (P['engrave_depth'], P['detail_bit'], d))
    o.append('</svg>')
    return '\n'.join(o)


# --------------------------------------------------------------------------
# fit coupon
# --------------------------------------------------------------------------
def coupon(P, outdir):
    T = P['thickness']; r = P['bit'] / 2
    fits = P['coupon_fits']
    p = P['finger_target']; h = 3 * p; ln = 22.0
    iv = [(0, p), (p, 2 * p), (2 * p, 3 * p)]
    gc = G(P, '1/8in (3.175mm) flat end mill', 'FIT COUPON 2 - pairs %s, strips %s' % (fits, P['coupon_strips']))
    gc.l.insert(1, '(stock blank: 160 x 100 mm, %.2f mm thick - same board as the box)' % T)
    items = []
    gap = part_gap(P)
    x = 0.0
    for k, f in enumerate(fits):
        a = notch_end(box(0, 0, ln, h), ln, h, 'L', [iv[1]], T, f, r)
        bb = notch_end(box(0, 0, ln, h), ln, h, 'L', [iv[0], iv[2]], T, f, r)
        items.append((a, x, 0.0, k + 1))
        items.append((bb, x, h + gap, k + 1))
        x += ln + gap
    # slide test: one grooved block + 3 tongue strips
    w, d = P['groove_w'], P['groove_d']
    blk = box(0, 0, 30, 20)
    y2 = 2 * (h + gap)
    sx = 0.0
    slide = [(blk, sx, y2, 0, [(box(-1, 8, 31, 8 + w), d)])]
    sx += 30 + gap
    for k, tf in enumerate(P['coupon_strips']):
        g = w - tf
        strip = box(0, 0, 30, 14)
        slide.append((strip, sx, y2, k + 1, [(box(-r - 1, -r - 1, 31 + r, 4), T - g)]))
        sx += 30 + gap
    m = _margin(P) + r
    allx = []
    dot_xy = []
    # pockets first (slide test), then dots, then profiles
    for shp, ox, oy, dots, pks in slide:
        for reg, depth in pks:
            pocket(gc, reg, depth, P, ox + m, oy + m)
    for shp, ox, oy, dots in items + [(s[0], s[1], s[2], s[3]) for s in slide]:
        for i in range(dots):       # id dimples, 0.8 deep, kept clear of the finger end
            if shp.bounds[2] < 25:  # finger piece: up to 3 dots on top row, rest on bottom row
                px = ox + m + ln - 4 - (i % 3) * 4
                py = oy + m + (shp.bounds[3] - 3.5 if i < 3 else 3.5)
            else:                   # slide strip: dots along the top, away from the tongue
                px = ox + m + 26 - i * 4
                py = oy + m + shp.bounds[3] - 3.5
            gc.rapid_to(px, py); gc.zmove(-0.8, P['plunge']); gc.retract()
            dot_xy.append((px, py))
    for shp, ox, oy, dots in items + [(s[0], s[1], s[2], s[3]) for s in slide]:
        profile(gc, shp, P, ox + m, oy + m, T)
        allx.append((shp, ox + m, oy + m))
    open(os.path.join(outdir, 'gcode', '00_FitCoupon2.nc'), 'w', newline='\r\n').write(gc.end())
    sw = max(b[0].bounds[2] + b[1] for b in allx) + m
    shh = max(b[0].bounds[3] + b[2] for b in allx) + m
    o = ['<svg xmlns="http://www.w3.org/2000/svg" width="%.2fmm" height="%.2fmm" viewBox="0 0 %.2f %.2f">'
         % (sw, shh, sw, shh)]
    for shp, ox, oy, dots, pks in slide:
        for reg, depth in pks:
            o.append('<path id="pocket_%.2fmm" fill="#9e9e9e" d="%s"/>'
                     % (depth, poly_d(reg.intersection(shp), ox + m, oy + m, shh)))
    for shp, ox, oy in allx:
        o.append('<path id="cut_outside_through" fill="none" stroke="#000" stroke-width="0.2" d="%s"/>'
                 % poly_d(shp, ox, oy, shh))
    for px, py in dot_xy:
        o.append('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="#444"/>' % (px, shh - py, r))
    o.append('</svg>')
    open(os.path.join(outdir, 'svg', '00_FitCoupon2.svg'), 'w').write('\n'.join(o))
    return fits, (sw, shh), gc


# --------------------------------------------------------------------------
def rotate_part(part, angle):
    from shapely.affinity import rotate
    o = (0, 0)
    q = Part(part.name, rotate(part.outline, angle, origin=o),
             [(rotate(r_, angle, origin=o), d_, l_) for r_, d_, l_ in part.pockets], part.notes)
    q.engrave = [rotate(ln, angle, origin=o) for ln in part.engrave]
    q.fill = [rotate(g, angle, origin=o) for g in part.fill]
    return q


# Offline controller: root folder only, shows 19 characters incl. extension,
# needs CR/LF line endings. Map long names -> short card names.
SD_NAMES = [
    ('00_FitCoupon2.nc',                                    '00_COUPON2_EM18.nc'),
    ('01A_LongWalls_SHEET_ENDMILL-1-8in.nc',                '01A_LONG_EM18.nc'),
    ('01B_ShortWalls_SHEET_ENDMILL-1-8in.nc',               '01B_SHORT_EM18.nc'),
    ('02A_Base_SHEET_ENDMILL-1-8in.nc',                     '02A_BASE_EM18.nc'),
    ('02B_Divider_SHEET_ENDMILL-1-8in.nc',                  '02B_DIV_EM18.nc'),
]
for _p in ('2+3', '4+5', '6+7'):
    _k = _p.replace('+', '')
    SD_NAMES += [
        ('03a_Lids_%sof7_SHEET_ENGRAVE_VBIT-20deg.nc' % _p,     'L%s_1_ENG_VBIT.nc' % _k),
        ('03b_Lids_%sof7_SHEET_CUTOUT_ENDMILL-1-8in.nc' % _p,   'L%s_2_CUT_EM18.nc' % _k),
    ]
SD_RECUTS = [('single_parts_for_recuts/single_%s_ENDMILL-1-8in.nc' % n, 'R_%s_EM18.nc' % s_)
             for n, s_ in (('Front', 'FRONT'), ('Back', 'BACK'), ('Side_Left', 'LSIDE'),
                           ('Side_Right', 'RSIDE'), ('Base', 'BASE'), ('Divider', 'DIV'))]


def make_sd_folders(out):
    """Copy G-code into SD_CARD (copy its contents to the card's root) and
    SD_CARD_recuts, with short names and CR/LF line endings."""
    import shutil
    made = []
    for folder, table in (('SD_CARD', SD_NAMES), ('SD_CARD_recuts', SD_RECUTS)):
        dst = os.path.join(out, folder)
        if os.path.isdir(dst):
            for f in os.listdir(dst):
                if f.lower().endswith('.nc'):
                    os.remove(os.path.join(dst, f))
        os.makedirs(dst, exist_ok=True)
        for src, short in table:
            assert len(short) <= 19, short
            sp = os.path.join(out, 'gcode', src)
            if not os.path.exists(sp):
                continue
            data = open(sp, newline='').read().replace('\r\n', '\n')
            open(os.path.join(dst, short), 'w', newline='\r\n').write(data)
            made.append(os.path.join(folder, short))
    return made


MACHINE_XY = (300.0, 180.0)   # 3018 working area
def part_gap(P):
    """Edge-to-edge spacing of neighbouring parts: each part's cut is one bit
    wide, so two cuts plus the solid wood left between them."""
    return 2 * P['bit'] + P['cut_gap_wood']


def _margin(P):
    """Board edge to tool centre on the outermost cut."""
    return P['edge_wood'] + P['bit'] / 2


def layout(rows, P):
    """rows: list of rows (bottom first), each a list of parts left to right.
    Returns [(part, dx, dy)] offsets and the stock size."""
    m = _margin(P) + P['bit'] / 2
    PART_GAP = part_gap(P)
    placed, y = [], m
    width = 0.0
    for row in rows:
        x, h = m, 0.0
        for part in row:
            x0, y0, x1, y1 = part.outline.bounds
            placed.append((part, x - x0, y - y0))
            x += (x1 - x0) + PART_GAP
            h = max(h, y1 - y0)
        width = max(width, x - PART_GAP + m)
        y += h + PART_GAP
    return placed, (width, y - PART_GAP + m)


def layout_cols(cols, P, margin=None):
    """cols: list of columns (left first), each a list of parts bottom to top.
    margin: board edge to tool CENTRE on the outermost cut (default P['margin']).
    Wood left outside the cut = margin - bit radius."""
    m = (_margin(P) if margin is None else margin) + P['bit'] / 2
    PART_GAP = part_gap(P)
    placed, x = [], m
    height = 0.0
    for col in cols:
        y, w = m, 0.0
        for part in col:
            x0, y0, x1, y1 = part.outline.bounds
            placed.append((part, x - x0, y - y0))
            y += (y1 - y0) + PART_GAP
            w = max(w, x1 - x0)
        height = max(height, y - PART_GAP + m)
        x += w + PART_GAP
    return placed, (x - PART_GAP + m, height)


def sheet_gcode(title, placed, stock, P, T):
    if stock[0] > MACHINE_XY[0] or stock[1] > MACHINE_XY[1]:
        sys.exit('%s: %.0f x %.0f mm is bigger than the machine' % (title, *stock))
    gc = G(P, '1/8in (3.175mm) flat end mill', title)
    gc.l.insert(1, '(stock blank: %.1f x %.1f mm, %.2f mm thick, INSIDE face up)' % (stock[0], stock[1], T))
    gc.l.insert(2, '(parts: %s)' % ', '.join(p.name for p, _, _ in placed))
    for part, dx, dy in placed:                 # all pockets first: board stays rigid
        for reg, depth, label in part.pockets:
            gc.l.append('(%s pocket: %s, %.2f deep)' % (part.name, label, depth))
            pocket(gc, reg, depth, P, dx, dy)
        divots(gc, part, P, dx, dy)
    for part, dx, dy in placed:
        gc.l.append('(%s cut-out with holding tabs + finishing pass)' % part.name)
        profile(gc, part.outline, P, dx, dy, T)
    return gc


def sheet_svg(placed, stock, P, title):
    Wd, Hd = stock
    o = ['<svg xmlns="http://www.w3.org/2000/svg" width="%.3fmm" height="%.3fmm" viewBox="0 0 %.3f %.3f">'
         % (Wd, Hd, Wd, Hd), '<title>%s</title>' % title,
         '<rect x="0" y="0" width="%.3f" height="%.3f" fill="none" stroke="#bbb" stroke-width="0.3"/>' % (Wd, Hd)]
    colors = ['#9e9e9e', '#6d6d6d', '#c2c2c2']
    for part, dx, dy in placed:
        o.append('<g id="%s">' % part.name)
        for i, (reg, depth, label) in enumerate(part.pockets):
            o.append('<path id="%s_pocket_%d_%s_%.2fmm" fill="%s" d="%s"/>'
                     % (part.name, i + 1, re.sub(r'\W+', '_', label), depth, colors[i % 3],
                        poly_d(reg.intersection(part.outline.buffer(P['bit'])), dx, dy, Hd)))
        o.append('<path id="%s_cut_outside_through" fill="none" stroke="#000" stroke-width="0.2" d="%s"/>'
                 % (part.name, poly_d(part.outline, dx, dy, Hd)))
        if part.divots:
            o.append(divot_svg(part, P, dx, dy, Hd))
        cx = (part.outline.bounds[0] + part.outline.bounds[2]) / 2 + dx
        cy = Hd - ((part.outline.bounds[1] + part.outline.bounds[3]) / 2 + dy)
        o.append('<text x="%.1f" y="%.1f" font-size="5" text-anchor="middle" fill="#06c" '
                 'font-family="sans-serif">%s</text>' % (cx, cy, part.name.replace('_', ' ')))
        o.append('</g>')
    o.append('</svg>')
    return '\n'.join(o)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--thickness', type=float)
    ap.add_argument('--fit', type=float)
    ap.add_argument('--base-fit', type=float,
                    help='base tongue and divider dado gap (mm), from the coupon strips')
    ap.add_argument('--lid-fit', type=float,
                    help='lid tongue thinner than its groove by this (mm), from the coupon strips')
    ap.add_argument('--art', help='lid art SVG (Illustrator export)')
    ap.add_argument('--lid-name', help='default: Lid_<edition>of7 or Lid')
    ap.add_argument('--engrave-bit', choices=sorted(ENGRAVE_BITS), default='vbit20',
                    help='bit for the lid art (default: 20deg V-bit)')
    ap.add_argument('--edition', help='replace the "#2" on the lid art with this number (3-7)')
    ap.add_argument('--edition-font', default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    'Schoolbell-Regular.ttf'), help='TTF used for edition digits 3-6')
    ap.add_argument('--out', default='output')
    ap.add_argument('--coupon-only', action='store_true')
    ap.add_argument('--lids-only', action='store_true')
    a = ap.parse_args(argv)
    if a.thickness: P['thickness'] = a.thickness
    if a.fit is not None: P['fit'] = a.fit
    if a.lid_fit is not None: P['lid_tongue_fit'] = a.lid_fit
    if a.base_fit is not None: P['base_tongue_fit'] = P['dado_fit'] = a.base_fit
    for k_ in ('fill_depth', 'fill_doc', 'fill_feed', 'fill_plunge', 'fill_width', 'fill_step'):
        P.pop(k_, None)                   # the app runs both bits in one process
    P.update(ENGRAVE_BITS[a.engrave_bit])
    if not a.lid_name:
        a.lid_name = 'Lid_%sof7' % a.edition if a.edition else 'Lid'
    G_DIR = os.path.join(a.out, 'gcode'); S_DIR = os.path.join(a.out, 'svg')
    SINGLE = os.path.join(G_DIR, 'single_parts_for_recuts')
    for d in (G_DIR, S_DIR, SINGLE):
        os.makedirs(d, exist_ok=True)
    fits, csize, _ = coupon(P, a.out)
    print('fit coupon: %.0f x %.0f mm stock' % csize)
    if a.coupon_only:
        return
    parts, dims = build(P)
    T = P['thickness']
    pp = {p.name: p for p in parts}
    if a.lids_only:
        sheets_and_singles = False
    else:
        sheets_and_singles = True

    # ---- shared blanks ------------------------------------------------------
    # Each pair of runs shares ONE board: run A at the zero corner, then the
    # board is turned end-for-end (180 deg) and run B is cut in the other end.
    # 'along' = the board direction the two runs are laid out along.
    sheets = [
        ('01A_LongWalls_SHEET', 'Front, Back', 'x',
         layout_cols([[pp['Front'], pp['Back']]], P)),
        ('01B_ShortWalls_SHEET', 'Side_Left, Side_Right', 'x',
         layout_cols([[pp['Side_Left'], pp['Side_Right']]], P)),
        ('02A_Base_SHEET', 'Base', 'y',
         layout_cols([[pp['Base']]], P)),
        ('02B_Divider_SHEET', 'Divider', 'y',
         layout_cols([[pp['Divider']]], P)),
    ]
    for k in range(0, len(sheets) if sheets_and_singles else 0, 2):
        (na, _, along, (_, sa)), (nb, _, _, (_, sb)) = sheets[k], sheets[k + 1]
        board = (sa[0] + sb[0], max(sa[1], sb[1])) if along == 'x' else (max(sa[0], sb[0]), sa[1] + sb[1])
        for fname, desc, _, (placed, stock) in (sheets[k], sheets[k + 1]):
            gc = sheet_gcode(fname, placed, stock, P, T)
            first = fname == na
            gc.l[1] = ('(stock blank: %.1f x %.1f mm, %.2f mm thick, INSIDE face up - ONE board for %s and %s)'
                       % (board[0], board[1], T, na[:3], nb[:3]))
            gc.l.insert(2, '(this file cuts %.1f x %.1f mm at the %s)' % (stock[0], stock[1],
                        ('zero corner end of the board' if first else
                         'other end: turn the board END-FOR-END after %s, re-zero X/Y at the new lower-left corner' % na[:3])))
            open(os.path.join(G_DIR, fname + '_ENDMILL-1-8in.nc'), 'w', newline='\r\n').write(gc.end())
            open(os.path.join(S_DIR, fname + '.svg'), 'w').write(sheet_svg(placed, stock, P, fname))
            print('%-24s cuts %6.1f x %5.1f mm on board %.1f x %.1f  (%s)' % (fname, stock[0], stock[1], board[0], board[1], desc))

    # ---- single parts, only for re-cutting one piece -------------------------
    for name in (['Front', 'Back', 'Side_Left', 'Side_Right', 'Base', 'Divider'] if sheets_and_singles else []):
        gc, off, stock = part_gcode(pp[name], P, T)
        gc.l.insert(1, '(RE-CUT ONLY - normally this part is on a SHEET file)')
        open(os.path.join(SINGLE, 'single_%s_ENDMILL-1-8in.nc' % name), 'w', newline='\r\n').write(gc.end())

    # ---- lids: 1 per blank, or 2 per blank turned 90 deg -------------------
    if not (a.art or a.edition or a.lids_only):
        print('outside: %.1f x %.1f x %.1f mm' % (dims['L'], dims['W'], dims['H']))
        return parts, dims
    eds = [e.strip() for e in a.edition.split(',')] if a.edition else [None]
    if len(eds) > 2:
        sys.exit('at most 2 lids fit on one blank (3 would need ~334 mm of X travel)')
    lids = []
    for ed in eds:
        lp = {p.name: p for p in build(P)[0]}['Lid']
        if a.art:
            lp.engrave, s, lp.fill = load_art(a.art, lp.field, P, ed, a.edition_font)
        lp.name = 'Lid_%sof7' % ed if ed else a.lid_name
        lids.append(lp)
    if len(lids) == 1:
        placed, stock = layout_cols([[lids[0]]], P)
        tag = lids[0].name
    else:
        lids = [rotate_part(l, 90) for l in lids]
        placed, stock = layout_cols([[l] for l in lids], P)
        tag = 'Lids_%s+%sof7_SHEET' % (eds[0], eds[1])
    gc = sheet_gcode(tag + ' CUTOUT', placed, stock, P, T)
    gc.l[1] = gc.l[1].replace('INSIDE face up', 'TOP (outside, engraved) face up')
    gc.l.insert(3, '(run AFTER the ENGRAVE file - same X/Y zero, re-zero Z)')
    gc.zero_check = True
    open(os.path.join(G_DIR, '03b_%s_CUTOUT_ENDMILL-1-8in.nc' % tag), 'w', newline='\r\n').write(gc.end())
    if any(l.engrave for l in lids):
        ge = G(P, P.get('tool_desc', 'detail bit'), tag + ' ENGRAVE (run BEFORE the CUTOUT file)',
               tool_r=P['detail_bit'] / 2)
        ge.l.insert(1, '(stock blank: %.1f x %.1f mm, %.2f mm thick, TOP (outside) face up)' % (stock[0], stock[1], T))
        ge.l.insert(2, '(same stock & X/Y zero as the CUTOUT file; re-zero Z after bit change)')
        # the preview rectangle is the LID CUTOUT's, so this one trace shows
        # where the whole lid job will reach before anything is cut
        ge.trace_rect = gc.extent()
        ge.l.insert(3, '(boundary trace = the full lid CUTOUT area, same as the cutout file)')
        ge.zero_check = True
        zero_notch(ge, P)
        for l, dx, dy in placed:
            if l.fill:
                ge.l.append('(small text: carved out solid, slow)')
                engrave_fill(ge, l.fill, P, dx, dy)
            engrave(ge, l.engrave, P, dx, dy)
        open(os.path.join(G_DIR, '03a_%s_ENGRAVE_%s.nc' % (tag, P['engrave_tool'])), 'w', newline='\r\n').write(ge.end())
    svg = sheet_svg(placed, stock, P, tag)
    eng = []
    for l, dx, dy in placed:
        for ln in l.engrave:
            eng.append('M' + ' L'.join('%.3f,%.3f' % (x + dx, stock[1] - (y + dy)) for x, y in ln.coords))
    fil = ' '.join(poly_d(g, dx, dy, stock[1]) for l, dx, dy in placed for g in l.fill)
    if fil:
        svg = svg.replace('</svg>', '<path id="carve_out_solid_%.2fmm" fill="#d00" fill-rule="evenodd" d="%s"/>\n</svg>'
                          % (P.get('fill_depth', 0), fil))
    if eng:
        svg = svg.replace('</svg>', '<path id="engrave_on_path_%.2fmm" fill="none" stroke="#d00" '
                          'stroke-width="%.2f" d="%s"/>\n</svg>' % (P['engrave_depth'], P['detail_bit'], ' '.join(eng)))
    open(os.path.join(S_DIR, '03_%s_ENGRAVE_%s.svg' % (tag, P['engrave_tool'])), 'w').write(svg)
    print('%-24s stock %6.1f x %5.1f mm' % (tag, stock[0], stock[1]))
    print('outside: %.1f x %.1f x %.1f mm (front wall %.1f)' % (dims['L'], dims['W'], dims['H'], dims['Hf']))
    return parts, dims


if __name__ == '__main__':
    main()
