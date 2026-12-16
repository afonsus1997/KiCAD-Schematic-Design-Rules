"""
kicad_sch.py - small, dependency-free helpers for editing KiCad 9/10 .kicad_sch files
as text, in the house style described in ../references/style-guide.md.

Typical use (from an edit script):

    import sys; sys.path.insert(0, '<skill>/scripts')
    from kicad_sch import *

    sh = Sheet('/path/proj/sch/power.kicad_sch')          # checks for a KiCad lock, backs up
    P = sh.paths()                                          # instance paths of this sheet (1 for a
                                                            # normal sheet, N for a repeated sheet)
    sh.add_lib('Device:R_Small_US')                         # embed lib symbol (from this project,
                                                            # $KICAD_EXTRA_SYMBOL_DIRS or stock KiCad libs)
    a  = sh.resistor('R12', 101.6, 76.2, '10k', paths=P, mpn='0402WGF1002TCE', lcsc='C25744')
    a += sh.gnd('GND', 101.6, 78.74)                        # (x, y) = the PIN; symbol sits 1.27 below
                                                            # on a 1.27 mm wire (house rule)
    a += wire(101.6, 71.12, 101.6, 73.66) + label('~{RESET}', 101.6, 71.12, 90)
    sh.insert(a)
    sh.save()

Every coordinate is in mm, on the 1.27 mm grid. Rotation is 0/90/180/270.
Nothing here touches the netlist logic: run kicad-cli ERC/netlist after every edit
(see scripts/verify.sh) and look at the render (scripts/render.py).
"""
import glob
import os
import math
import re
import shutil
import sys
import time
import uuid

U = lambda: str(uuid.uuid4())
# stock KiCad symbols: $KICADn_SYMBOL_DIR if set, else the usual install folders
KICAD_SYM_DIRS = [os.environ[k] for k in sorted(os.environ) if re.match(r'KICAD\d*_SYMBOL_DIR$', k)] + \
    ['/usr/share/kicad/symbols', '/usr/local/share/kicad/symbols',
     '/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols', r'C:\Program Files\KiCad\share\kicad\symbols']
# your own symbol libraries (searched before the stock ones): KICAD_EXTRA_SYMBOL_DIRS=dir1:dir2
EXTRA_SYM_DIRS = [d for d in os.environ.get('KICAD_EXTRA_SYMBOL_DIRS', '').split(os.pathsep) if d]
BOM_FIELDS = ('MANUFACTURER_PART_NUMBER', 'LCSC')   # mandatory on every BOM part, exact names
STUB = 1.27   # house rule: never land a power symbol / net directly on a pin - 1 grid unit of wire
GRID = 1.27


# --------------------------------------------------------------------------- basics
def fmt(v):
    return ('%.4f' % v).rstrip('0').rstrip('.')


def snap(v, g=GRID):
    return round(round(v / g) * g, 4)


def on_grid(v, g=GRID):
    return abs(v / g - round(v / g)) < 1e-3


def esc(v):
    return str(v).replace('\\"', '"').replace('"', '\\"')


def block_at(s, start):
    """index just past the s-expression that starts at s[start] == '('"""
    d = 0
    instr = False
    j = start
    n = len(s)
    while j < n:
        c = s[j]
        if instr:
            if c == '\\':
                j += 1
            elif c == '"':
                instr = False
        elif c == '"':
            instr = True
        elif c == '(':
            d += 1
        elif c == ')':
            d -= 1
            if d == 0:
                return j + 1
        j += 1
    raise ValueError('unbalanced s-expression')


def check_lock(folder):
    """KiCad writes ~<name>.lck next to open files. Editing while open = lost edits."""
    locks = [f for f in os.listdir(folder) if f.endswith('.lck')]
    sub = os.path.join(folder, 'sch')
    if os.path.isdir(sub):
        locks += ['sch/' + f for f in os.listdir(sub) if f.endswith('.lck')]
    return locks


# --------------------------------------------------------------------------- primitives
def prop(name, val, x, y, hide=False, just=None, ang=0, size=1.27):
    t = '\t\t(property "%s" "%s"\n\t\t\t(at %s %s %s)\n' % (name, esc(val), fmt(x), fmt(y), fmt(ang))
    if hide:
        t += '\t\t\t(hide yes)\n'
    t += ('\t\t\t(show_name no)\n\t\t\t(do_not_autoplace no)\n\t\t\t(effects\n\t\t\t\t(font\n'
          '\t\t\t\t\t(size %s %s)\n\t\t\t\t)\n') % (fmt(size), fmt(size))
    if just:
        t += '\t\t\t\t(justify %s)\n' % just
    return t + '\t\t\t)\n\t\t)\n'


def wire(x1, y1, x2, y2):
    return ('\n\t(wire\n\t\t(pts\n\t\t\t(xy %s %s) (xy %s %s)\n\t\t)\n\t\t(stroke\n\t\t\t(width 0)\n'
            '\t\t\t(type default)\n\t\t)\n\t\t(uuid "%s")\n\t)') % (fmt(x1), fmt(y1), fmt(x2), fmt(y2), U())


def polyline_wire(*pts):
    """chain of orthogonal wires through the given (x, y) points"""
    return ''.join(wire(*pts[i], *pts[i + 1]) for i in range(len(pts) - 1))


def junction(x, y):
    return '\n\t(junction\n\t\t(at %s %s)\n\t\t(diameter 0)\n\t\t(color 0 0 0 0)\n\t\t(uuid "%s")\n\t)' % (fmt(x), fmt(y), U())


def nc(x, y):
    return '\n\t(no_connect\n\t\t(at %s %s)\n\t\t(uuid "%s")\n\t)' % (fmt(x), fmt(y), U())


LABEL_JUST = {0: 'left bottom', 90: 'left bottom', 180: 'right bottom', 270: 'right bottom'}


def label(name, x, y, ang=0):
    """Local net label. ang 0: text runs right of the point (label at the LEFT end of a wire
    going right is wrong - put it on the free end). 180: text runs left. 90: up. 270: down.
    House style: horizontal labels (0/180) unless the wire is vertical and space is tight."""
    return ('\n\t(label "%s"\n\t\t(at %s %s %d)\n\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1.27 1.27)\n'
            '\t\t\t)\n\t\t\t(justify %s)\n\t\t)\n\t\t(uuid "%s")\n\t)') % (esc(name), fmt(x), fmt(y), ang, LABEL_JUST[ang], U())


def label_stub(name, x, y, side, length=None):
    """House-style label: a wire from the connection point (x, y) out to `side`
    ('left', 'right', 'up', 'down') long enough to underline the whole text, with the label at
    the wire's free end and its text pointing back along the wire. Returns wire + label."""
    n = len(re.sub(r'~\{|\}|\{', '', name))
    L = length or max(5.08, math.ceil((n * 1.27 + 1.27) / GRID) * GRID)
    dx, dy, ang = {'left': (-1, 0, 0), 'right': (1, 0, 180), 'up': (0, -1, 270), 'down': (0, 1, 90)}[side]
    ex, ey = snap(x + dx * L), snap(y + dy * L)
    return wire(ex, ey, x, y) + label(name, ex, ey, ang)


def hlabel(name, x, y, ang=0, shape='input'):
    """Hierarchical label (sheet port). ang 0 = flag points left, text to the right (port on the
    LEFT edge of the drawing); 180 = port on the RIGHT edge."""
    j = 'left' if ang in (0, 90) else 'right'
    return ('\n\t(hierarchical_label "%s"\n\t\t(shape %s)\n\t\t(at %s %s %d)\n\t\t(effects\n\t\t\t(font\n'
            '\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n\t\t\t(justify %s)\n\t\t)\n\t\t(uuid "%s")\n\t)') % (
        esc(name), shape, fmt(x), fmt(y), ang, j, U())


def text(t, x, y, size=1.27, bold=False):
    """Free text. Section titles: size=1.905, bold=True. Notes: 1.27 plain."""
    return ('\n\t(text "%s"\n\t\t(exclude_from_sim no)\n\t\t(at %s %s 0)\n\t\t(effects\n\t\t\t(font\n'
            '\t\t\t\t(size %s %s)\n%s\t\t\t)\n\t\t\t(justify left bottom)\n\t\t)\n\t\t(uuid "%s")\n\t)') % (
        esc(t).replace('\n', '\\n'), fmt(x), fmt(y), fmt(size), fmt(size), '\t\t\t\t(bold yes)\n' if bold else '', U())


def text_box(t, x, y, w, h, size=1.27):
    """Notes box (no visible border, like the hand-made sheets)."""
    return ('\n\t(text_box "%s"\n\t\t(exclude_from_sim no)\n\t\t(at %s %s 0)\n\t\t(size %s %s)\n\t\t(margins 0.9525 0.9525 0.9525 0.9525)\n'
            '\t\t(stroke\n\t\t\t(width -0.0001)\n\t\t\t(type solid)\n\t\t)\n\t\t(fill\n\t\t\t(type none)\n\t\t)\n'
            '\t\t(effects\n\t\t\t(font\n\t\t\t\t(size %s %s)\n\t\t\t)\n\t\t\t(justify left top)\n\t\t)\n\t\t(uuid "%s")\n\t)') % (
        esc(t).replace('\n', '\\n'), fmt(x), fmt(y), fmt(w), fmt(h), fmt(size), fmt(size), U())


def section(title, x1, y1, x2, y2, solid=False):
    """Section box + bold 1.905 title inset (2.794, 4.064) at the top-left, the house section style.
    Dashed for circuit sections; solid=True only for the "Sheet Ports" box. Gap between boxes 3.81."""
    r = ('\n\t(rectangle\n\t\t(start %s %s)\n\t\t(end %s %s)\n\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type %s)\n'
         '\t\t)\n\t\t(fill\n\t\t\t(type none)\n\t\t)\n\t\t(uuid "%s")\n\t)') % (
        fmt(x1), fmt(y1), fmt(x2), fmt(y2), 'solid' if solid else 'dash', U())
    return r + text(title, x1 + 2.794, y1 + 4.064, 1.905, True)


# --------------------------------------------------------------------------- the sheet
class Sheet:
    def __init__(self, path, project=None, backup=True, force=False):
        self.path = os.path.abspath(path)
        folder = os.path.dirname(self.path)
        proj_dir = folder
        while proj_dir != '/' and not glob.glob(os.path.join(proj_dir, '*.kicad_pro')):
            proj_dir = os.path.dirname(proj_dir)
        self.proj_dir = proj_dir
        pro = glob.glob(os.path.join(proj_dir, '*.kicad_pro'))
        self.project = project or (os.path.basename(pro[0])[:-10] if pro else None)
        locks = check_lock(proj_dir)
        if locks and not force:
            raise SystemExit('KiCad has this project open (%s). Close it first.' % ', '.join(locks))
        self.s = open(self.path).read()
        if backup:
            bdir = os.path.join(os.environ.get('TMPDIR', '/tmp'), 'kicad-sch-backups')
            os.makedirs(bdir, exist_ok=True)
            self.backup = os.path.join(bdir, '%s.%d' % (os.path.basename(self.path), int(time.time())))
            shutil.copy(self.path, self.backup)

    # ---- instance paths ----------------------------------------------------------
    def paths(self):
        """Instance paths used by the existing symbols, in first-seen order.
        A repeated sheet returns one path per instance: give a new symbol one reference
        per path (e.g. R20..R26), in the SAME order the existing parts use."""
        seen = []
        for p in re.findall(r'\(path "([^"]+)"\s*\(reference "', self.s):
            if p not in seen:
                seen.append(p)
        return seen

    def ref_order(self, ref):
        """[(path, reference)] of an existing symbol - copy its order for new parts."""
        a, b = self.symblock(ref)
        return re.findall(r'\(path "([^"]+)"\s*\(reference "([^"]+)"\)', self.s[a:b])

    def instances(self, pairs):
        t = '\t\t(instances\n\t\t\t(project "%s"\n' % self.project
        for p, r in pairs:
            t += '\t\t\t\t(path "%s"\n\t\t\t\t\t(reference "%s")\n\t\t\t\t\t(unit 1)\n\t\t\t\t)\n' % (p, r)
        return t + '\t\t\t)\n\t\t)\n'

    def _pairs(self, ref, paths):
        paths = paths or self.paths()[:1]
        if isinstance(ref, (list, tuple)):
            assert len(ref) == len(paths), 'one reference per instance path'
            return list(zip(paths, ref))
        if len(paths) > 1:
            raise ValueError('repeated sheet: pass one reference per path, e.g. ["R20", ..., "R26"]')
        return [(paths[0], ref)]

    # ---- symbols ------------------------------------------------------------------
    def symbol(self, lib, x, y, ref, value, rot=0, paths=None, pins=None, fields=None, fp='', desc='',
               ds='~', extra=(), dnp=False, bom=True, board=True, mirror=None, uid=None):
        """fields: name -> (x, y, justify, angle, hide). Unlisted fields are hidden at the origin."""
        fields = fields or {}
        pairs = self._pairs(ref, paths)
        if pins is None:
            pins = self.lib_pins(lib)
        t = '\n\t(symbol\n\t\t(lib_id "%s")\n\t\t(at %s %s %d)\n' % (lib, fmt(x), fmt(y), rot)
        if mirror:
            t += '\t\t(mirror %s)\n' % mirror
        t += ('\t\t(unit 1)\n\t\t(body_style 1)\n\t\t(exclude_from_sim no)\n\t\t(in_bom %s)\n\t\t(on_board %s)\n'
              '\t\t(in_pos_files %s)\n\t\t(dnp %s)\n\t\t(uuid "%s")\n') % (
            'yes' if bom else 'no', 'yes' if board else 'no', 'yes' if board else 'no', 'yes' if dnp else 'no', uid or U())

        def pp(name, val):
            px, py, just, ang, hide = fields.get(name, (x, y, None, 0, True))
            return prop(name, val, px, py, hide, just, ang)
        t += pp('Reference', pairs[0][1]) + pp('Value', value) + pp('Footprint', fp) + pp('Datasheet', ds) + pp('Description', desc)
        extra = list(extra)
        if bom and not pairs[0][1].startswith('#'):
            # mandatory BOM fields: always present (hidden), warn when left empty
            have = dict(extra)
            for f in BOM_FIELDS:
                if f not in have:
                    extra.append((f, ''))
                if not str(have.get(f, '')).strip():
                    print('kicad_sch: WARNING %s has no %s (mandatory on every BOM part)' % (pairs[0][1], f), file=sys.stderr)
        for n, v in extra:
            t += pp(n, v)
        for p in pins:
            t += '\t\t(pin "%s"\n\t\t\t(uuid "%s")\n\t\t)\n' % (p, U())
        return t + self.instances(pairs) + '\t)'

    def passive(self, kind, ref, x, y, value, rot=0, paths=None, fp=None, mpn='', lcsc='', tol=None,
                volt=None, dielectric=None, desc='', side='right', dnp=False):
        """R / C in the house style: R_Small_US / C_Small, vertical by default, Reference + Value
        + Tolerance (R) or Voltage (C) visible, stacked on one side 2.032 mm off the body."""
        lib = {'R': 'Device:R_Small_US', 'C': 'Device:C_Small', 'L': 'Device:L_Small'}[kind]
        fp = fp or {'R': 'Resistor_SMD:R_0402_1005Metric', 'C': 'Capacitor_SMD:C_0402_1005Metric',
                    'L': 'Inductor_SMD:L_0402_1005Metric'}[kind]
        third = ('Tolerance', tol or '1%') if kind == 'R' else ('Voltage', volt) if kind == 'C' and volt else None
        if rot in (0, 180):
            dx = 2.032 if side == 'right' else -2.032
            j = 'left' if side == 'right' else 'right'
            f = {'Reference': (x + dx, y - 1.27, j, 0, False), 'Value': (x + dx, y + 0.762, j, 0, False)}
            if third:
                f[third[0]] = (x + dx, y + 2.794, j, 0, False)
        else:   # horizontal part: texts above, centred
            f = {'Reference': (x, y - 3.81, None, 0, False), 'Value': (x, y - 2.032, None, 0, False)}
            if third:
                f[third[0]] = (x, y + 2.794, None, 0, False)
        extra = []
        if third:
            extra.append(third)
        if dielectric:
            extra.append(('Dielectric', dielectric))
        extra += [('MANUFACTURER_PART_NUMBER', mpn), ('LCSC', lcsc)]
        self.add_lib(lib)
        return self.symbol(lib, x, y, ref, value, rot, paths, ['1', '2'], f, fp, desc, extra=extra, dnp=dnp)

    def resistor(self, ref, x, y, value, **kw):
        return self.passive('R', ref, x, y, value, **kw)

    def capacitor(self, ref, x, y, value, volt='16V', **kw):
        return self.passive('C', ref, x, y, value, volt=volt, **kw)

    def _project_text(self):
        t = self.s
        for f in glob.glob(os.path.join(self.proj_dir, '**', '*.kicad_sch'), recursive=True):
            if os.path.abspath(f) != self.path:
                t += open(f).read()
        return t

    def _pwr_refs(self, n):
        used = [int(m) for m in re.findall(r'\(reference "#PWR0*(\d+)"\)', self._project_text())]
        start = getattr(self, '_next_pwr', max(used + [0]) + 1)
        self._next_pwr = start + n
        return ['#PWR%04d' % (start + i) for i in range(n)]

    def power(self, lib, val, x, y, rot, vpos, paths=None):
        self.add_lib(lib)
        paths = paths or self.paths()[:1]
        refs = self._pwr_refs(len(paths))
        return self.symbol(lib, x, y, refs if len(paths) > 1 else refs[0], val, rot, paths, ['1'],
                           {'Reference': (x, y, None, 0, True), 'Value': (vpos[0], vpos[1], None, 0, False)},
                           desc='Power symbol creates a global label with name "%s"' % val)

    def gnd(self, val, x, y, paths=None, stub=STUB):
        """Ground arrow pointing DOWN, name under it. (x, y) is the part pin (or wire end) it
        serves: the symbol goes `stub` mm below it, joined by a wire - a net never lands
        directly on a pin. stub=0 only when attaching to the end of an existing longer wire."""
        w = wire(x, y, x, y + stub) if stub else ''
        return w + self.power('power:GND', val, x, y + stub, 0, (x, y + stub + 5.08), paths)

    def supply(self, val, x, y, paths=None, lib='power:VCC', stub=STUB):
        """Supply arrow pointing UP, name above it. (x, y) is the part pin it serves: the symbol
        goes `stub` mm above it on a wire (see gnd)."""
        w = wire(x, y - stub, x, y) if stub else ''
        return w + self.power(lib, val, x, y - stub, 0, (x, y - stub - 5.08), paths)

    def pwr_flag(self, x, y, rot=0, paths=None):
        self.add_lib('power:PWR_FLAG')
        paths = paths or self.paths()[:1]
        used = [int(m) for m in re.findall(r'\(reference "#FLG0*(\d+)"\)', self._project_text())]
        n = max(used + [0]) + 1
        return self.symbol('power:PWR_FLAG', x, y, '#FLG%02d' % n, 'PWR_FLAG', rot, paths, ['1'],
                           desc='Special symbol for telling ERC where power comes from')

    # ---- library symbols ------------------------------------------------------------
    def lib_block(self, name):
        k = self.s.find('(lib_symbols')
        return self.s[k:block_at(self.s, k)]

    def lib_pins(self, name):
        b = self._find_lib(name)
        return sorted(set(re.findall(r'\(number "([^"]+)"', b)), key=lambda p: (len(p), p))

    def _find_lib(self, name):
        lb = self.lib_block(name)
        i = lb.find('(symbol "%s"' % name)
        if i >= 0:
            return lb[i:block_at(lb, i)]
        return self._external_lib(name)

    def _external_lib(self, name):
        libname, sym = name.split(':', 1)
        # 1) another sheet of the same project
        for f in glob.glob(os.path.join(self.proj_dir, '**', '*.kicad_sch'), recursive=True):
            t = open(f).read()
            i = t.find('\t\t(symbol "%s"' % name)
            if i >= 0:
                return t[i + 2:block_at(t, i + 2)]
        # 2) library files
        for d in EXTRA_SYM_DIRS + KICAD_SYM_DIRS:
            f = os.path.join(d, libname + '.kicad_sym')
            if os.path.exists(f):
                t = open(f).read()
                i = t.find('\t(symbol "%s"' % sym)
                if i >= 0:
                    b = t[i + 1:block_at(t, i + 1)]
                    b = b.replace('(symbol "%s"' % sym, '(symbol "%s"' % name, 1)
                    return '\n'.join(('\t' + l) if k else l for k, l in enumerate(b.split('\n')))
        raise KeyError('library symbol not found: ' + name)

    def add_lib(self, name):
        k = self.s.find('(lib_symbols')
        e = block_at(self.s, k)
        if '(symbol "%s"' % name in self.s[k:e]:
            return
        block = self._external_lib(name)
        if self.s[k:e].strip() == '(lib_symbols)':
            self.s = self.s[:k] + '(lib_symbols\n\t\t' + block + '\n\t)' + self.s[e:]
        else:
            self.s = self.s[:e - 1] + '\t' + block + '\n\t' + self.s[e - 1:]

    # ---- editing existing items --------------------------------------------------------
    def symblock(self, ref):
        for m in re.finditer(r'\n\t\(symbol\n\t\t\(lib_id "[^"]+"\)', self.s):
            a = m.start() + 1
            b = block_at(self.s, a)
            blk = self.s[a:b]
            if re.search(r'\(property "Reference" "%s"\n' % re.escape(ref), blk) or \
               re.search(r'\(reference "%s"\)' % re.escape(ref), blk):
                return a, b
        raise KeyError(ref)

    def delete(self, ref):
        a, b = self.symblock(ref)
        self.s = self.s[:a - 1] + self.s[b:]

    def set_field(self, ref, name, val=None, at=None, just='keep', hide=None, ang=0):
        a, b = self.symblock(ref)
        blk = self.s[a:b]
        m = re.search(r'\t\t\(property "%s" "((?:[^"\\]|\\.)*)"\n.*?\n\t\t\)\n' % re.escape(name), blk, re.S)
        if m:
            old = m.group(0)
            v = m.group(1).replace('\\"', '"') if val is None else val
            oat = re.search(r'\(at ([-\d.]+) ([-\d.]+) ([-\d.]+)\)', old)
            x, y = (float(oat.group(1)), float(oat.group(2))) if at is None else at
            h = ('(hide yes)' in old) if hide is None else hide
            j = re.search(r'\(justify ([^)]*)\)', old)
            jj = (j.group(1) if j else None) if just == 'keep' else just
            blk = blk.replace(old, prop(name, v, x, y, h, jj, ang), 1)
        else:
            x, y = map(float, re.search(r'\(at ([-\d.]+) ([-\d.]+)', blk).groups()) if at is None else at
            new = prop(name, val or '', x, y, True if hide is None else hide, None if just == 'keep' else just, ang)
            k = blk.find('\t\t(pin ')
            blk = blk[:k] + new + blk[k:]
        self.s = self.s[:a] + blk + self.s[b:]

    def move(self, ref, x, y, rot=None):
        """move a symbol; visible fields keep their offset, hidden ones follow the origin"""
        a, b = self.symblock(ref)
        blk = self.s[a:b]
        m = re.search(r'\(at ([-\d.]+) ([-\d.]+) ([-\d.]+)\)', blk)
        ox, oy = float(m.group(1)), float(m.group(2))
        r = m.group(3) if rot is None else str(rot)
        blk = blk[:m.start()] + '(at %s %s %s)' % (fmt(x), fmt(y), r) + blk[m.end():]

        def fld(mm):
            body = mm.group(0)
            q = re.search(r'\(at ([-\d.]+) ([-\d.]+) ([-\d.]+)\)', body)
            nx, ny = float(q.group(1)) + x - ox, float(q.group(2)) + y - oy
            return body[:q.start()] + '(at %s %s %s)' % (fmt(nx), fmt(ny), q.group(3)) + body[q.end():]
        blk = re.sub(r'\t\t\(property "[^"]*" "(?:[^"\\]|\\.)*"\n.*?\n\t\t\)\n', fld, blk, flags=re.S)
        self.s = self.s[:a] + blk + self.s[b:]

    def find_wires(self, x1, y1, x2, y2):
        out = []
        for a, b in [((x1, y1), (x2, y2)), ((x2, y2), (x1, y1))]:
            pat = re.compile(r'\n\t\(wire\n\t\t\(pts\n\t\t\t\(xy %s %s\) \(xy %s %s\)\n\t\t\).*?\n\t\)' %
                             tuple(re.escape(fmt(v)) for v in (*a, *b)), re.S)
            out += list(pat.finditer(self.s))
        return out

    def delete_wire(self, x1, y1, x2, y2):
        ms = self.find_wires(x1, y1, x2, y2)
        assert len(ms) == 1, ('wire', x1, y1, x2, y2, len(ms))
        self.s = self.s[:ms[0].start()] + self.s[ms[0].end():]

    def delete_at(self, kind, x, y):
        """delete a junction / no_connect / label at an exact point"""
        pat = re.compile(r'\n\t\(%s(?: "[^"]*")?\n(?:\t\t[^\n]*\n)*?\t\t\(at %s %s[ )].*?\n\t\)' %
                         (kind, re.escape(fmt(x)), re.escape(fmt(y))), re.S)
        ms = list(pat.finditer(self.s))
        assert len(ms) == 1, (kind, x, y, len(ms))
        self.s = self.s[:ms[0].start()] + self.s[ms[0].end():]

    # ---- write ------------------------------------------------------------------------
    def insert(self, txt):
        for anchor in ('\n\t(sheet_instances', '\n\t(embedded_fonts'):
            i = self.s.rfind(anchor)
            if i >= 0:
                break
        else:
            i = self.s.rstrip().rfind('\n)')
        self.s = self.s[:i] + txt + self.s[i:]

    def shift_region(self, x1, y1, x2, y2, dx, dy, skip=()):
        """Move everything anchored inside the rectangle (x1,y1)-(x2,y2) by (dx, dy): parts with
        their fields, labels, texts, junctions, no-connects, boxes, sheet symbols. Wire, bus and
        polyline points inside the region move; points outside stay, so wires that leave the
        region stretch (keep dx or dy zero for those, or they turn diagonal). `skip` = substrings
        identifying blocks to leave alone. Use it to rebalance a page: move boxes, not parts."""
        assert on_grid(dx) and on_grid(dy), 'shift by multiples of the 1.27 mm grid'
        inside = lambda x, y: x1 - 1e-6 <= x <= x2 + 1e-6 and y1 - 1e-6 <= y <= y2 + 1e-6
        mv = lambda m: '(%s %s %s' % (m.group(1), fmt(round(float(m.group(2)) + dx, 4)), fmt(round(float(m.group(3)) + dy, 4)))
        movable = ('symbol', 'label', 'hierarchical_label', 'global_label', 'text', 'text_box', 'junction',
                   'no_connect', 'bus_entry', 'rectangle', 'sheet', 'image', 'table')
        out, i, moved = [], 0, 0
        for m in re.finditer(r'\n\t\((\w+)', self.s):
            if m.start() < i:
                continue
            k = m.start() + 2
            end = block_at(self.s, k)
            kind, blk = m.group(1), self.s[k:end]
            if any(t in blk for t in skip):
                continue
            new = None
            if kind in ('wire', 'bus', 'polyline'):
                def pt(mm):
                    x, y = float(mm.group(1)), float(mm.group(2))
                    if inside(x, y):
                        return '(xy %s %s)' % (fmt(round(x + dx, 4)), fmt(round(y + dy, 4)))
                    return mm.group(0)
                new = re.sub(r'\(xy ([-\d.]+) ([-\d.]+)\)', pt, blk)
            elif kind in movable:
                a0 = re.search(r'\((at|start) ([-\d.]+) ([-\d.]+)', blk)
                if a0 and inside(float(a0.group(2)), float(a0.group(3))):
                    new = re.sub(r'\((at|start|end|xy) ([-\d.]+) ([-\d.]+)', mv, blk)
            if new is not None and new != blk:
                out.append((k, end, new))
                moved += 1
            i = end
        for k, end, new in reversed(out):
            self.s = self.s[:k] + new + self.s[end:]
        return moved

    def save(self):
        block_at(self.s, self.s.find('('))       # balanced?
        if check_lock(self.proj_dir):
            raise SystemExit('KiCad opened the project meanwhile - not saving')
        open(self.path, 'w').write(self.s)
        return self.path


if __name__ == '__main__':
    print(__doc__)
    if len(sys.argv) > 1:
        sh = Sheet(sys.argv[1], backup=False, force=True)
        print('project:', sh.project)
        print('instance paths:', *sh.paths(), sep='\n  ')
