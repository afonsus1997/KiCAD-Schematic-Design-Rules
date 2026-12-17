#!/usr/bin/env python3
"""
sch_lint.py - check KiCad schematics against the house style (references/style-guide.md).

    sch_lint.py <file.kicad_sch | project folder | file.kicad_pro> [--json] [--quiet]

Checks what a style reviewer would catch and ERC does not:
  grid, page bounds, text sizes, section boxes and titles, Sheet Ports box, label naming,
  global labels, power-symbol orientation, BOM fields (MPN/LCSC/Tolerance/Voltage),
  placeholder values, text-on-text and text-on-body overlaps.
Electrical checks (dangling wires, unconnected pins, net merges) belong to ERC: run
scripts/verify.sh as well. Exit code 1 when any ERROR is found.
"""
import glob
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict

TOK = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')
PAPER = {'A4': (297, 210), 'A3': (420, 297), 'A2': (594, 420), 'A5': (210, 148), 'A': (279.4, 215.9), 'B': (431.8, 279.4)}
CHAR_W = 0.88   # KiCad stroke font advance, measured ~0.87 x size on mixed text
NO_BOM_FIELDS = ('#', 'TP', 'H', 'MH', 'NT', 'FLG', 'JP', 'LOGO', 'FID', 'G')
LABEL_RE = re.compile(r'^[A-Z0-9_./+\-~{}\[\]]+$')


def parse(s):
    st = [[]]
    for m in TOK.finditer(s):
        t = m.group(0)
        if t == '(':
            st.append([])
        elif t == ')':
            x = st.pop()
            st[-1].append(x)
        else:
            st[-1].append(t[1:-1].replace('\\"', '"') if t[0] == '"' else t)
    return st[0][0]


def kids(n, k):
    return [c for c in n[1:] if isinstance(c, list) and c and c[0] == k]


def kid(n, k):
    r = kids(n, k)
    return r[0] if r else None


def at(n):
    a = kid(n, 'at')
    return tuple(float(v) for v in a[1:]) if a else None


def fsize(n):
    e = kid(n, 'effects')
    f = kid(e, 'font') if e else None
    s = kid(f, 'size') if f else None
    return float(s[1]) if s else 1.27


def bold(n):
    e = kid(n, 'effects')
    f = kid(e, 'font') if e else None
    b = kid(f, 'bold') if f else None
    return bool(b and b[-1] == 'yes')


def justify(n):
    e = kid(n, 'effects')
    j = kid(e, 'justify') if e else None
    return j[1:] if j else []


def hidden(p):
    h = kid(p, 'hide')
    if h is not None:
        return len(h) < 2 or h[1] == 'yes'
    e = kid(p, 'effects')
    return bool(e and ('hide' in e or (kid(e, 'hide') and kid(e, 'hide')[-1] != 'no')))


def on_grid(v, g=1.27):
    return abs(v / g - round(v / g)) < 2e-3


def text_box(x, y, s, size, ang, just):
    """approximate bbox of a KiCad text item"""
    lines = s.split('\\n') if '\\n' in s else s.split('\n')
    w = max(len(re.sub(r'~\{|\}', '', l)) for l in lines) * size * CHAR_W
    h = size * (1.6 * (len(lines) - 1) + 1.1)
    vertical = int(round(ang)) % 180 == 90
    if vertical:
        w, h = h, w
    # horizontal justification along the reading direction
    if not vertical:
        x0 = x - w if 'right' in just else x if 'left' in just else x - w / 2
        y0 = y - h if 'bottom' in just else y if 'top' in just else y - h / 2
    else:
        rev = int(round(ang)) % 360 == 270
        if 'right' in just:
            y0 = y if rev else y - h
        elif 'left' in just:
            y0 = y - h if rev else y
        else:
            y0 = y - h / 2
        x0 = x - w if 'bottom' in just else x if 'top' in just else x - w / 2
    return (x0, y0, x0 + w, y0 + h)


def overlap(a, b, m=0.15):
    return a[0] < b[2] - m and b[0] < a[2] - m and a[1] < b[3] - m and b[1] < a[3] - m


def lib_body_bbox(libsym):
    xs, ys = [], []

    def walk(n, in_pin=False):
        for c in n[1:] if isinstance(n, list) else []:
            if not isinstance(c, list) or not c:
                continue
            if c[0] == 'pin' or c[0] == 'property' or c[0] == 'text':
                continue
            if c[0] in ('xy', 'start', 'end', 'center', 'mid') and len(c) >= 3:
                try:
                    xs.append(float(c[1]))
                    ys.append(float(c[2]))
                except ValueError:
                    pass
            if c[0] == 'circle':
                ce = kid(c, 'center')
                r = kid(c, 'radius')
                if ce and r:
                    cx, cy, rr = float(ce[1]), float(ce[2]), float(r[1])
                    xs.extend([cx - rr, cx + rr])
                    ys.extend([cy - rr, cy + rr])
                continue
            walk(c)
    walk(libsym)
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def place_bbox(bb, x, y, rot, mirror):
    pts = [(bb[0], bb[1]), (bb[0], bb[3]), (bb[2], bb[1]), (bb[2], bb[3])]
    out = []
    for px, py in pts:
        py = -py                                    # lib y is up, sheet y is down
        if mirror == 'x':
            py = -py
        if mirror == 'y':
            px = -px
        a = math.radians(-rot)
        rx = px * math.cos(a) - py * math.sin(a)
        ry = px * math.sin(a) + py * math.cos(a)
        out.append((x + rx, y + ry))
    return (min(p[0] for p in out), min(p[1] for p in out), max(p[0] for p in out), max(p[1] for p in out))


def lib_pins(libsym):
    """[(unit, x, y, number)] connection points of a library symbol (lib coords, y up)"""
    out = []

    def walk(n, unit):
        for c in n[1:]:
            if isinstance(c, list) and c:
                if c[0] == 'symbol':
                    m = re.search(r'_(\d+)_\d+$', c[1])
                    walk(c, int(m.group(1)) if m else unit)
                elif c[0] == 'pin':
                    a = at(c)
                    num = kid(c, 'number')
                    out.append((unit, a[0], a[1], num[1] if num else '?', a[2] if len(a) > 2 else 0))
    walk(libsym, 0)
    return out


def place_pt(px, py, x, y, rot, mirror):
    py = -py
    if mirror == 'x':
        py = -py
    if mirror == 'y':
        px = -px
    a = math.radians(-rot)
    return (round(x + px * math.cos(a) - py * math.sin(a), 2), round(y + px * math.sin(a) + py * math.cos(a), 2))


class Report:
    def __init__(self, fn):
        self.fn = fn
        self.items = []

    def add(self, sev, rule, msg, where=None):
        self.items.append({'sev': sev, 'rule': rule, 'msg': msg, 'at': where})


_TB_CACHE = {}


def title_block_extent(fn):
    """(width, height) of the title block measured from the frame's bottom-right corner, read
    from the project's worksheet (embedded in the root sheet, or the .kicad_wks file the
    .kicad_pro names). Falls back to KiCad's default 77 x 26.5 mm."""
    d = os.path.dirname(os.path.abspath(fn))
    for _ in range(3):
        pros = glob.glob(os.path.join(d, '*.kicad_pro'))
        if pros:
            break
        d = os.path.dirname(d)
    else:
        return (77.0, 26.5)
    if d in _TB_CACHE:
        return _TB_CACHE[d]
    wks = ''
    try:
        pro = json.load(open(pros[0]))
        ref = pro.get('schematic', {}).get('page_layout_descr_file', '') or ''
        if ref and not ref.startswith('kicad-embed://') and os.path.exists(os.path.join(d, ref)):
            wks = open(os.path.join(d, ref)).read()
        else:
            root = pros[0][:-len('.kicad_pro')] + '.kicad_sch'
            m = re.search(r'\(name "[^"]*\.kicad_wks"\)\s*\(type worksheet\)\s*\(data \|([^|]*)\|', open(root).read())
            if m:
                import base64
                import subprocess
                raw = base64.b64decode(re.sub(r'\s', '', m.group(1)))
                r = subprocess.run(['zstd', '-dqc'], input=raw, capture_output=True)
                wks = r.stdout.decode('utf-8', 'replace') if r.returncode == 0 else ''
    except Exception:
        wks = ''
    ext = (77.0, 26.5)
    if wks:
        xs, ys = [], []
        # drawn outline only (rect / line / bitmap): empty comment fields do not count
        body = '\n'.join(m.group(0) for m in re.finditer(r'\n\t\((?:rect|line|bitmap|polygon)\b.*?\n\t\)', wks, re.S))
        for m in re.finditer(r'\((?:start|end|pos) ([-\d.]+) ([-\d.]+)( (\w+))?\)', body):
            if (m.group(4) or 'rbcorner') == 'rbcorner':
                x, y = float(m.group(1)), float(m.group(2))
                if x < 200 and y < 120:
                    xs.append(x)
                    ys.append(y)
        if xs:
            ext = (max(xs), max(ys))
    _TB_CACHE[d] = ext
    return ext


def lint(fn):
    R = Report(fn)
    t = parse(open(fn, encoding='utf-8').read())
    paper = kid(t, 'paper')
    pname = paper[1] if paper else 'A4'
    W, H = PAPER.get(pname, (297, 210))
    if pname == 'User' and len(paper) >= 4:
        W, H = float(paper[2]), float(paper[3])
    if paper and 'portrait' in paper:
        W, H = H, W
    if pname not in ('A4',) and pname != 'A3':
        R.add('WARN', 'page', 'paper %s: house style is A4 (portrait only for long stacks)' % pname)
    libs = {}
    lsb = kid(t, 'lib_symbols')
    libpins = {}
    for ls in kids(lsb, 'symbol') if lsb else []:
        libpins[ls[1]] = lib_pins(ls)
        units = {}
        common = [c for c in kids(ls, 'symbol') if re.search(r'_0_\d+$', c[1])]
        for c in kids(ls, 'symbol'):
            m = re.search(r'_(\d+)_\d+$', c[1])
            if m and m.group(1) != '0':
                units[int(m.group(1))] = lib_body_bbox(['u', c] + common)
        libs[ls[1]] = (lib_body_bbox(ls), units)

    texts = []      # (bbox, owner, what)
    bodies = []     # (bbox, ref)
    rects = []
    titles = []
    is_child = bool(kids(t, 'hierarchical_label'))
    has_sheets = bool(kids(t, 'sheet'))

    FR = 12.0                                   # inner border of the drawing frame (10 mm margin + 2 mm ribbon)
    tbw, tbh = title_block_extent(fn)
    TB = (W - 10.0 - tbw, H - 10.0 - tbh)       # title block corner (default worksheet: 77 x 26.5 mm)

    def inpage(x, y, what):
        if not (0 <= x <= W and 0 <= y <= H):
            R.add('ERROR', 'page', '%s outside the page (%.2f, %.2f)' % (what, x, y), (x, y))
        elif not (FR <= x <= W - FR and FR <= y <= H - FR):
            R.add('ERROR', 'page', '%s outside the drawing frame (%.2f, %.2f)' % (what, x, y), (x, y))


    # ---- rectangles / section titles
    for r in kids(t, 'rectangle'):
        s, e = kid(r, 'start'), kid(r, 'end')
        st = kid(r, 'stroke')
        ty = kid(st, 'type')[1] if st and kid(st, 'type') else 'default'
        box = (min(float(s[1]), float(e[1])), min(float(s[2]), float(e[2])), max(float(s[1]), float(e[1])), max(float(s[2]), float(e[2])))
        rects.append((box, ty))
        inpage(box[0], box[1], 'rectangle corner')
        inpage(box[2], box[3], 'rectangle corner')
    # outlines drawn as graphic polylines (L-shaped boxes): group segments sharing end points
    segs = []
    for pl in kids(t, 'polyline'):
        pts = [(round(float(q[1]), 2), round(float(q[2]), 2)) for q in kids(kid(pl, 'pts'), 'xy')]
        st = kid(pl, 'stroke')
        ty = kid(st, 'type')[1] if st and kid(st, 'type') else 'default'
        if ty in ('dash', 'dot', 'solid') or len(pts) >= 5:
            segs.append((pts, ty))
    groups = []
    for pts, ty in segs:
        g = {'pts': set(pts), 'n': 1, 'ty': ty, 'all': list(pts)}
        for o in [o for o in groups if o['pts'] & set(pts)]:
            groups.remove(o)
            g['pts'] |= o['pts']
            g['n'] += o['n']
            g['all'] += o['all']
        groups.append(g)
    for g in groups:
        if g['n'] >= 4 or len(g['all']) >= 5:
            xs = [p[0] for p in g['all']]
            ys = [p[1] for p in g['all']]
            rects.append(((min(xs), min(ys), max(xs), max(ys)), g['ty']))
    for x in kids(t, 'text'):
        a = at(x)
        sz = fsize(x)
        s = x[1]
        bb = text_box(a[0], a[1], s, sz, a[2] if len(a) > 2 else 0, justify(x) or ['center'])  # no justify = centred
        texts.append((bb, 'text', s[:30]))
        inpage(bb[2], bb[3], 'text "%s"' % s[:30])
        if abs(sz - 1.905) < 0.01:
            titles.append((s, a))
            if not bold(x):
                R.add('WARN', 'title-style', 'section title "%s" should be bold' % s, a[:2])
            enc = [b for b, ty in rects if b[0] <= a[0] <= b[2] and b[1] <= a[1] <= b[3]]
            if not enc:
                R.add('WARN', 'section', 'title "%s" is not inside a section box' % s, a[:2])
            else:
                b = min(enc, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
                dx, dy = a[0] - b[0], a[1] - b[1]
                if not (1.5 < dx < 6.5 and 2.5 < dy < 6.5):
                    R.add('INFO', 'title-style', 'title "%s" inset (%.2f, %.2f); house inset is (2.794, 4.064)' % (s, dx, dy), a[:2])
        elif abs(sz - 1.27) > 0.01:
            R.add('WARN', 'text-size', 'text "%s" size %.3f: use 1.27 (notes) or 1.905 bold (titles)' % (s[:30], sz), a[:2])
    for x in kids(t, 'text_box'):
        if abs(fsize(x) - 1.27) > 0.01:
            R.add('WARN', 'text-size', 'text_box size %.3f: use 1.27' % fsize(x))
        a = at(x)
        sz = kid(x, 'size')
        if a and sz:
            inpage(a[0] + float(sz[1]), a[1] + float(sz[2]), 'text_box')
            texts.append(((a[0], a[1], a[0] + float(sz[1]), a[1] + float(sz[2])), 'text_box', x[1][:30]))
    tc = Counter(s for s, a in titles)
    for s, n in tc.items():
        if n > 1 and s not in ('Sheet Ports',):
            R.add('ERROR', 'section', 'section title "%s" used %d times on one sheet (copy-paste?)' % (s, n))
    if is_child and 'Sheet Ports' not in tc:
        R.add('WARN', 'sheet-ports', 'child sheet has hierarchical labels but no "Sheet Ports" box')
    for b, ty in rects:
        pass
    sp = [a for s, a in titles if s == 'Sheet Ports']
    for s, a in titles:
        if s == 'Sheet Ports':
            enc = [(b, ty) for b, ty in rects if b[0] <= a[0] <= b[2] and b[1] <= a[1] <= b[3]]
            if enc and min(enc, key=lambda e: (e[0][2] - e[0][0]) * (e[0][3] - e[0][1]))[1] not in ('solid', 'default'):
                R.add('INFO', 'sheet-ports', 'Sheet Ports box is usually solid')
        else:
            enc = [(b, ty) for b, ty in rects if b[0] <= a[0] <= b[2] and b[1] <= a[1] <= b[3]]
            if enc and min(enc, key=lambda e: (e[0][2] - e[0][0]) * (e[0][3] - e[0][1]))[1] not in ('dash', 'dot'):
                R.add('INFO', 'section', 'section "%s" box is not dashed' % s)

    # ---- labels
    for k in ('label', 'global_label', 'hierarchical_label'):
        for l in kids(t, k):
            a = at(l)
            nm = l[1]
            if not (on_grid(a[0]) and on_grid(a[1])):
                R.add('ERROR', 'grid', '%s "%s" off the 1.27 grid' % (k, nm), a[:2])
            if abs(fsize(l) - 1.27) > 0.01:
                R.add('WARN', 'text-size', '%s "%s" size %.3f' % (k, nm, fsize(l)), a[:2])
            if not LABEL_RE.match(re.sub(r'\{[^}]*\}', '{X}', nm)) and not nm.startswith('u'):
                R.add('INFO', 'naming', '%s "%s" is not UPPER_SNAKE (overbar ~{..}, NAME{ALIAS}, NAME.MEMBER ok)' % (k, nm), a[:2])
            if k == 'global_label':
                R.add('WARN', 'global-label', 'global label "%s": house style uses hierarchy + local labels' % nm, a[:2])
            if k == 'hierarchical_label' and sp:
                pass
            inpage(a[0], a[1], '%s "%s"' % (k, nm))
            bb = text_box(a[0], a[1], nm, fsize(l), a[2] if len(a) > 2 else 0, justify(l) or ['left', 'bottom'])
            if k != 'label':   # flag shape adds length
                bb = (bb[0] - 2, bb[1], bb[2] + 2, bb[3])
            texts.append((bb, k, nm))

    # ---- wires
    for w in kids(t, 'wire') + kids(t, 'bus'):
        pts = kid(w, 'pts')
        for xy in kids(pts, 'xy'):
            x, y = float(xy[1]), float(xy[2])
            if not (on_grid(x) and on_grid(y)):
                R.add('ERROR', 'grid', '%s end off grid' % w[0], (x, y))
            inpage(x, y, w[0] + ' end')
        p = [(float(xy[1]), float(xy[2])) for xy in kids(pts, 'xy')]
        if len(p) == 2 and w[0] == 'wire' and p[0][0] != p[1][0] and p[0][1] != p[1][1]:
            R.add('WARN', 'wire', 'diagonal wire (house style: 90 deg bends only)', p[0])

    # ---- symbols
    refs = Counter()
    pin_at = defaultdict(list)          # (x, y) -> [(ref, pin)]
    pin_dir = []                        # (ref, pin, end, outward vector)
    for x in kids(t, 'symbol'):
        lib = kid(x, 'lib_id')[1]
        a = at(x)
        rot = int(a[2]) if len(a) > 2 else 0
        mir = kid(x, 'mirror')
        mir = mir[1] if mir else None
        props = {p[1]: p for p in kids(x, 'property')}
        ref = props.get('Reference', [0, 0, '?'])[2]
        un = kid(x, 'unit')
        un = int(un[1]) if un else 1
        for u, px, py, num, pang in libpins.get(lib, []):
            if u in (0, un):
                e = place_pt(px, py, a[0], a[1], rot, mir)
                pin_at[e].append((ref, num))
                if not ref.startswith('#'):
                    q = place_pt(px + math.cos(math.radians(pang)), py + math.sin(math.radians(pang)), a[0], a[1], rot, mir)
                    pin_dir.append((ref, num, e, (e[0] - q[0], e[1] - q[1])))
        val = props.get('Value', [0, 0, ''])[2]
        if not (on_grid(a[0]) and on_grid(a[1])):
            R.add('ERROR', 'grid', '%s off the 1.27 grid' % ref, a[:2])
        inpage(a[0], a[1], ref)
        if ref.startswith('#PWR') or lib.startswith('power:'):
            if lib == 'power:PWR_FLAG':
                continue
            down = 'GND' in lib or lib.endswith(('GNDREF', 'GNDA', 'GNDD', 'Earth'))
            if rot == 180 and not '-' in val:
                R.add('WARN', 'power-orientation', '%s (%s) upside down: supplies point up, grounds point down unless that truly reads worse' % (val, ref), a[:2])
            elif rot in (90, 270):
                R.add('INFO', 'power-orientation', '%s (%s) sideways: fine if it reads better (net tie, connector column); check the render' % (val, ref), a[:2])
            vp = props.get('Value')
            if vp and not hidden(vp):
                va = at(vp)
                texts.append((text_box(va[0], va[1], val, fsize(vp), 0, justify(vp) or []), ref, val))
            continue
        refs[ref] += 1
        bb, units = libs.get(lib, (None, {}))
        un = kid(x, 'unit')
        if units:
            bb = units.get(int(un[1]) if un else 1, bb)
        if bb:
            bodies.append((place_bbox(bb, a[0], a[1], rot, mir), ref))
        dnp = kid(x, 'dnp')
        dnp = bool(dnp and dnp[1] == 'yes')
        inbom = kid(x, 'in_bom')
        inbom = not (inbom and inbom[1] == 'no')
        pre = re.match(r'[A-Z]+', ref.lstrip('#'))
        pre = pre.group(0) if pre else ref
        if not props.get('Footprint', [0, 0, ''])[2] and inbom:
            R.add('WARN', 'fields', '%s has no footprint' % ref, a[:2])
        if re.search(r'x{2,}|\?', val, re.I) and inbom:
            R.add('WARN', 'fields', '%s value "%s" is a placeholder (use TBD or a real value)' % (ref, val), a[:2])
        if re.match(r'U\d', ref) and (rot != 0 or mir):
            R.add('INFO', 'ic-orientation', '%s is rotated/mirrored: keep ICs upright and unmirrored' % ref, a[:2])
        if inbom and not ref.startswith(NO_BOM_FIELDS) and not props.get('Description', [0, 0, ''])[2].strip():
            R.add('INFO', 'fields', '%s has no Description' % ref, a[:2])
        if inbom and not ref.startswith(NO_BOM_FIELDS):
            for f in ('MANUFACTURER_PART_NUMBER', 'LCSC'):
                if not props.get(f, [0, 0, ''])[2].strip():
                    R.add('WARN', 'bom', '%s missing %s (mandatory on every BOM part)' % (ref, f), a[:2])
        for bad in ('MPN', 'LCSC Part', 'Manufacturer_part_no', 'MANUFACTURER-PART-NUMBER'):
            if bad in props:
                R.add('WARN', 'fields', '%s uses field "%s": the mandatory fields are named exactly MANUFACTURER_PART_NUMBER and LCSC' % (ref, bad), a[:2])
        if pre == 'R' and 'R_Small' in lib or pre == 'R' and lib.endswith(('R_US', ':R')):
            p = props.get('Tolerance')
            if not p or hidden(p):
                R.add('INFO', 'fields', '%s: Tolerance field should be visible (third line, e.g. 1%%)' % ref, a[:2])
        if pre == 'C' and ('C_Small' in lib or lib.endswith(':C')):
            p = props.get('Voltage')
            if not p or hidden(p):
                R.add('INFO', 'fields', '%s: Voltage field should be visible (third line, e.g. 16V)' % ref, a[:2])
        for n, p in props.items():
            if hidden(p) or not p[2]:
                continue
            pa = at(p)
            if abs(fsize(p) - 1.27) > 0.01:
                R.add('WARN', 'text-size', '%s field %s size %.3f' % (ref, n, fsize(p)), pa[:2])
            ang = (pa[2] if len(pa) > 2 else 0)
            # KiCad shows symbol fields upright: angle is relative to the symbol rotation
            eff = (ang + rot) % 180 if rot in (90, 270) else ang
            j = justify(p)
            if rot in (90, 270) and mir is None and int(eff) % 180 == 0 and j:
                j = [{'left': 'right', 'right': 'left'}.get(v, v) for v in j] if rot == 90 and False else j
            texts.append((text_box(pa[0], pa[1], p[2], fsize(p), eff, j), ref, '%s.%s' % (ref, n)))
    for r, n in refs.items():
        if n > 1 and not r.endswith('?') and not has_sheets:
            pass   # multi-unit parts repeat refs legitimately

    # ---- house rule: a net never lands directly on a pin - always >= 1 grid unit (1.27 mm) of wire
    for pt, ps in pin_at.items():
        owners = sorted(set(r for r, n in ps))
        if len(owners) < 2 or all(r.startswith('#FLG') for r in owners[1:]) or any(r.startswith('#FLG') for r in owners):
            continue
        what = 'power symbol' if any(r.startswith('#PWR') for r in owners) else 'pin-to-pin'
        R.add('WARN', 'pin-stub', '%s directly on a pin: %s (add a 1.27 mm wire)' % (
            what, ' + '.join('%s.%s' % (r, n) if not r.startswith('#') else r for r, n in ps)), pt)
    # ---- house rule: a pin leaves along its own axis, never side-on to a wire
    WS = []
    for w in kids(t, 'wire'):
        pts = [(round(float(q[1]), 2), round(float(q[2]), 2)) for q in kids(kid(w, 'pts'), 'xy')]
        WS += list(zip(pts, pts[1:]))
    PASSIVE = re.compile(r'^(R|C|L|D|FB|F|RN|CN)\d')
    for ref, num, e, d in pin_dir:
        if re.match(r'^(TP|H|MH|NT|FID|LOGO)\d', ref):
            continue                       # test points are dots on a wire by design
        passive = bool(PASSIVE.match(ref))
        touch = ok = mid = False
        for p, q in WS:
            for s0, o in ((p, q), (q, p)):
                if s0 == e:
                    touch = True
                    v = (o[0] - e[0], o[1] - e[1])
                    if abs(v[0] * d[1] - v[1] * d[0]) < 1e-3 and v[0] * d[0] + v[1] * d[1] > 0:
                        ok = True
            if p != e and q != e and min(p[0], q[0]) - 1e-3 <= e[0] <= max(p[0], q[0]) + 1e-3 \
                    and min(p[1], q[1]) - 1e-3 <= e[1] <= max(p[1], q[1]) + 1e-3 \
                    and abs((q[0] - p[0]) * (e[1] - p[1]) - (q[1] - p[1]) * (e[0] - p[0])) < 1e-3:
                touch = mid = True
        if mid and not ok:
            R.add('WARN', 'pin-axis', '%s.%s sits in the middle of a wire (T on the pin): give it its own stub along the pin axis' % (ref, num), e)
        elif passive and touch and not ok:
            R.add('WARN', 'pin-axis', '%s.%s joins a wire side-on: a passive leaves along its axis on >= 1.27 mm of wire' % (ref, num), e)


    # ---- crossings and 4-way junctions: avoid unless they genuinely read better
    jset = {(round(at(j)[0], 2), round(at(j)[1], 2)) for j in kids(t, 'junction')}
    Hs = [(p, q) for p, q in WS if p[1] == q[1] and p[0] != q[0]]
    Vs = [(p, q) for p, q in WS if p[0] == q[0] and p[1] != q[1]]
    ncross = 0
    for p, q in Hs:
        for r, u in Vs:
            x, y = r[0], p[1]
            if min(p[0], q[0]) < x < max(p[0], q[0]) and min(r[1], u[1]) < y < max(r[1], u[1]) and (x, y) not in jset:
                ncross += 1
                R.add('INFO', 'crossing', 'wires cross here: avoid with labels or rerouting unless the crossing reads better', (x, y))
    ends = defaultdict(int)
    for p, q in WS:
        ends[p] += 1
        ends[q] += 1
    for pt in jset:
        deg = ends[pt] + 2 * sum(1 for p, q in WS if pt not in (p, q) and min(p[0], q[0]) <= pt[0] <= max(p[0], q[0])
                                 and min(p[1], q[1]) <= pt[1] <= max(p[1], q[1]) and (p[0] == q[0] == pt[0] or p[1] == q[1] == pt[1]))
        deg += len({r for r, _ in pin_at.get(pt, [])})    # stacked pins of one part = one branch
        if deg >= 4:
            R.add('INFO', 'junction-4way', '4-way junction: split into two T-junctions one grid step apart unless that reads worse', pt)

    # ---- junction on every T, and only there. KiCad connects a wire end or pin that lands on a
    # wire without a dot, but the reader cannot tell it from a crossing or a near miss.
    # Branches at a point: each wire end 1, a wire running through 2, each part's pins 1, a sheet pin 1.
    for w in kids(t, 'wire'):
        q = [(round(float(v[1]), 2), round(float(v[2]), 2)) for v in kids(kid(w, 'pts'), 'xy')]
        if len(q) == 2 and q[0] == q[1]:
            R.add('INFO', 'wire-zero', 'zero-length wire: delete it', q[0])
    spins = defaultdict(int)
    for sh in kids(t, 'sheet'):
        for sp in kids(sh, 'pin'):
            a = at(sp)
            spins[(round(a[0], 2), round(a[1], 2))] += 1
    WSn = [(p, q) for p, q in WS if p != q]

    def through(pt):
        return sum(1 for p, q in WSn if pt not in (p, q)
                   and ((p[0] == q[0] == pt[0] and min(p[1], q[1]) < pt[1] < max(p[1], q[1]))
                        or (p[1] == q[1] == pt[1] and min(p[0], q[0]) < pt[0] < max(p[0], q[0]))))
    ends = defaultdict(int)
    for p, q in WSn:
        ends[p] += 1
        ends[q] += 1
    pts = set(ends) | set(spins) | {(round(k[0], 2), round(k[1], 2)) for k in pin_at}
    pin_r = defaultdict(set)
    for k, ps in pin_at.items():
        pin_r[(round(k[0], 2), round(k[1], 2))] |= {r for r, _ in ps}
    for pt in sorted(pts | jset):
        n_wire = ends[pt] + 2 * through(pt)
        if not n_wire:
            continue                          # pins with no wire: pin-stub / ERC cover those
        deg = n_wire + len(pin_r.get(pt, ())) + spins.get(pt, 0)
        if deg >= 3 and pt not in jset:
            who = sorted(r for r in pin_r.get(pt, ()))
            R.add('WARN', 'junction-missing', 'T without a junction dot%s: add one (or reroute) so it does not read as a crossing or a near miss' % (
                (' (' + ', '.join(who) + ')') if who else ''), pt)
        elif deg < 3 and pt in jset:
            R.add('INFO', 'junction-stray', 'junction where nothing branches: delete it', pt)

    # ---- page balance: block of section boxes centred left-right, top/left anchored
    # the Sheet Ports box (solid) is anchored top-left by rule: balance the dashed section boxes
    big = [b for b, ty in rects if (b[2] - b[0]) * (b[3] - b[1]) > 200 and ty in ('dash', 'dot')]
    if not big:
        big = [b for b, ty in rects if (b[2] - b[0]) * (b[3] - b[1]) > 200]
    for sh in kids(t, 'sheet'):                 # sheet symbols count as blocks on hierarchy pages
        a0, sz = at(sh), kid(sh, 'size')
        big.append((a0[0], a0[1], a0[0] + float(sz[1]), a0[1] + float(sz[2])))
    for tb in kids(t, 'text_box'):              # bordered text panels (spec sheets)
        st = kid(tb, 'stroke')
        wd = kid(st, 'width') if st else None
        if wd and float(wd[1]) >= 0:
            a0, sz = at(tb), kid(tb, 'size')
            if float(sz[1]) * float(sz[2]) > 200:
                big.append((a0[0], a0[1], a0[0] + float(sz[1]), a0[1] + float(sz[2])))
    if len(big) >= 2 and W > H:
        x1, y1, x2, y2 = min(b[0] for b in big), min(b[1] for b in big), max(b[2] for b in big), max(b[3] for b in big)
        if abs((x1 + x2) / 2 - W / 2) > 15:
            R.add('INFO', 'layout', 'block of boxes is off-centre left-right (margins %.0f / %.0f mm): rebalance' % (x1, W - x2), (x1, y1))
        y1 = min([y1] + [b[1] for b, ty in rects if (b[2] - b[0]) * (b[3] - b[1]) > 200])
        if y1 > 35:
            R.add('INFO', 'layout', 'first row starts %.0f mm from the top: anchor it about 18-20 mm down' % y1, (x1, y1))

    for k in ('label', 'hierarchical_label', 'global_label'):
        for l in kids(t, k):
            a = at(l)
            pt = (round(a[0], 2), round(a[1], 2))
            if pt in pin_at:
                R.add('INFO', 'pin-stub', '%s "%s" sits directly on %s; put it on a short wire stub' % (
                    k, l[1], '/'.join('%s.%s' % rn for rn in pin_at[pt])), pt)

    # ---- overlaps
    seen = set()
    for i, (a, oa, wa) in enumerate(texts):
        for b, ob, wb in texts[i + 1:]:
            if oa == ob and oa not in ('text', 'label', 'text_box', 'global_label', 'hierarchical_label'):
                continue
            if wa == wb and oa != ob:
                continue
            if overlap(a, b):
                key = (wa, wb)
                if key not in seen:
                    seen.add(key)
                    R.add('WARN', 'overlap', 'text "%s" overlaps "%s"' % (wa, wb), (round(a[0], 2), round(a[1], 2)))
        for bb, ref in bodies:
            if oa == ref or oa in ('text_box',):
                continue
            if overlap(a, bb, 0.35):
                R.add('WARN', 'overlap', 'text "%s" over the body of %s' % (wa, ref), (round(a[0], 2), round(a[1], 2)))

    # ---- nothing crosses a sheet symbol: wires, buses, texts, labels and part bodies stay off it
    for sh in kids(t, 'sheet'):
        a0, sz = at(sh), kid(sh, 'size')
        sb = (a0[0] + 0.05, a0[1] + 0.05, a0[0] + float(sz[1]) - 0.05, a0[1] + float(sz[2]) - 0.05)
        nm = next((p[2] for p in kids(sh, 'property') if p[1] in ('Sheetname', 'Sheet name')), 'sheet')
        for k in ('wire', 'bus', 'polyline'):
            for w in kids(t, k):
                pts = [(float(q[1]), float(q[2])) for q in kids(kid(w, 'pts'), 'xy')]
                for p, q in zip(pts, pts[1:]):
                    lo = (min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1]))
                    if lo[0] < sb[2] and lo[2] > sb[0] and lo[1] < sb[3] and lo[3] > sb[1]:
                        R.add('WARN', 'sheet-cross', '%s crosses sheet symbol "%s"' % (k, nm), p)
                        break
        tb = (sb[0] + 1.27, sb[1] + 1.27, sb[2] - 1.27, sb[3] - 1.27)     # text widths are estimates
        for bb, owner, what in texts:
            if overlap(bb, tb):
                R.add('WARN', 'sheet-cross', 'text "%s" over sheet symbol "%s"' % (what, nm), (round(bb[0], 2), round(bb[1], 2)))
        for bb, ref in bodies:
            if overlap(bb, sb):
                R.add('WARN', 'sheet-cross', '%s over sheet symbol "%s"' % (ref, nm), (round(bb[0], 2), round(bb[1], 2)))

    # ---- every local label sits on (is underlined by) a wire or bus at least as long as its text
    US = []
    for k in ('wire', 'bus'):
        for w in kids(t, k):
            pts = [(round(float(q[1]), 2), round(float(q[2]), 2)) for q in kids(kid(w, 'pts'), 'xy')]
            US += list(zip(pts, pts[1:]))
    for lb in kids(t, 'label'):
        a0 = at(lb)
        x, y = round(a0[0], 2), round(a0[1], 2)
        ang = int(round(a0[2] if len(a0) > 2 else 0)) % 360
        dx, dy = {0: (1, 0), 180: (-1, 0), 90: (0, -1), 270: (0, 1)}.get(ang, (1, 0))
        need = len(re.sub(r'~\{|\}|\{', '', lb[1])) * fsize(lb) * CHAR_W
        # collinear wire/bus pieces on the label's line, merged, walked from the anchor along the text
        if dy == 0:
            iv = sorted((min(p[0], q[0]), max(p[0], q[0])) for p, q in US if p[1] == q[1] == y and p[0] != q[0])
            c = x
        else:
            iv = sorted((min(p[1], q[1]), max(p[1], q[1])) for p, q in US if p[0] == q[0] == x and p[1] != q[1])
            c = y
        sgn = dx if dy == 0 else dy
        reach, moved = c, True
        while moved:
            moved = False
            for lo, hi in iv:
                if sgn > 0 and lo <= reach + 1e-6 < hi:
                    reach, moved = hi, True
                if sgn < 0 and hi >= reach - 1e-6 > lo:
                    reach, moved = lo, True
        run = abs(reach - c)
        if run < 0.7 * need:
            R.add('WARN', 'label-underline', 'label "%s" is not underlined by its wire (%.1f of ~%.0f mm): run the wire the full length of the text'
                  % (lb[1], run, need), (x, y))

    # ---- nothing crosses the title block (boxes, texts, part bodies, wires)
    tbb = (TB[0] + 0.05, TB[1] + 0.05, W - FR, H - FR)
    for bb, ty in rects:
        if overlap(bb, tbb):
            R.add('WARN', 'page', 'box (%.1f, %.1f)-(%.1f, %.1f) runs into the title block (starts at x %.1f, y %.1f)'
                  % (bb + (TB[0], TB[1])), (bb[0], bb[1]))
    for bb, owner, what in texts:
        if overlap(bb, (tbb[0] + 0.5, tbb[1] + 0.5, tbb[2], tbb[3])):
            R.add('WARN', 'page', 'text "%s" runs into the title block' % what, (round(bb[0], 2), round(bb[1], 2)))
    for bb, ref in bodies:
        if overlap(bb, tbb):
            R.add('WARN', 'page', '%s sits in the title block' % ref, (round(bb[0], 2), round(bb[1], 2)))
    for p, q in WS:
        lo = (min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1]))
        if lo[0] < tbb[2] and lo[2] > tbb[0] and lo[1] < tbb[3] and lo[3] > tbb[1]:
            R.add('WARN', 'page', 'wire runs into the title block', p)

    # ---- sections: parts outside boxes
    if not has_sheets and rects:
        outside = []
        for bb, ref in bodies:
            cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
            if not any(b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b, ty in rects):
                outside.append(ref)
        if outside:
            R.add('WARN', 'section', 'parts outside every section box: ' + ', '.join(sorted(set(outside))[:20]))
    elif not has_sheets and len(bodies) > 6:
        R.add('WARN', 'section', 'sheet has %d parts but no section boxes' % len(bodies))
    if has_sheets and bodies:
        other = [r for bb, r in bodies if not re.match(r'(H|MH|J|P|NT|LOGO|FID)\d', r)]
        if other:
            R.add('INFO', 'hierarchy', 'root/hierarchy sheet also holds circuitry: ' + ', '.join(other[:12]))
    return R


def files_for(arg):
    if os.path.isdir(arg):
        fs = glob.glob(os.path.join(arg, '**', '*.kicad_sch'), recursive=True)
        return sorted(set(os.path.normpath(f) for f in fs if not os.path.basename(f).startswith('_autosave')))
    if arg.endswith('.kicad_pro'):
        return files_for(os.path.dirname(os.path.abspath(arg)))
    return [arg]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args:
        print(__doc__)
        sys.exit(2)
    files = []
    for a in args:
        for f in files_for(a):
            if '-bak' not in f and '/.history' not in f and f not in files:
                files.append(f)
    reps = [lint(f) for f in files]
    if '--json' in sys.argv:
        print(json.dumps([{'file': r.fn, 'items': r.items} for r in reps], indent=1))
    else:
        tot = Counter()
        for r in reps:
            c = Counter(i['sev'] for i in r.items)
            tot.update(c)
            print('\n## %s  (%d error, %d warn, %d info)' % (r.fn if os.path.relpath(r.fn).startswith('../..') else os.path.relpath(r.fn), c['ERROR'], c['WARN'], c['INFO']))
            by = defaultdict(list)
            for i in r.items:
                if '--quiet' in sys.argv and i['sev'] == 'INFO':
                    continue
                by[(i['sev'], i['rule'])].append(i)
            for (sev, rule), its in sorted(by.items(), key=lambda k: ['ERROR', 'WARN', 'INFO'].index(k[0][0])):
                print('- %s [%s] x%d' % (sev, rule, len(its)))
                for i in its[:8]:
                    print('    %s%s' % (i['msg'], ' @ (%s, %s)' % tuple(round(v, 2) for v in i['at']) if i['at'] else ''))
                if len(its) > 8:
                    print('    ... %d more' % (len(its) - 8))
        print('\nTOTAL: %d error, %d warn, %d info over %d sheet(s)' % (tot['ERROR'], tot['WARN'], tot['INFO'], len(reps)))
    sys.exit(1 if any(i['sev'] == 'ERROR' for r in reps for i in r.items) else 0)


if __name__ == '__main__':
    main()
