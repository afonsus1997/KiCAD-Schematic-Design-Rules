#!/usr/bin/env python3
"""
render.py - render KiCad schematic sheets to PNG so Claude (or you) can LOOK at them.

    render.py <project.kicad_sch|.kicad_pro|folder> [-o OUTDIR] [--sheet NAME] [--width 3000]
              [--crop x1,y1,x2,y2] [--grid] [--no-frame]

- Exports every sheet of the hierarchy (one PNG per sheet instance) with kicad-cli,
  with the drawing frame and title block (so crossings of the frame show), on white.
  --no-frame hides them.
- --sheet: keep only PNGs whose name contains NAME (e.g. "Power", "Module 0").
- --crop: also write <name>_crop.png for a region given in mm (page coordinates, as in
  the .kicad_sch file) - use it to inspect one section at full resolution.
- --grid: overlay a 10 mm grid with mm labels, to read coordinates off the picture.
Prints the PNG paths. Read them with the Read tool (images) before judging a layout.
Needs: kicad-cli, rsvg-convert, python3-PIL (for --crop/--grid).
"""
import argparse
import glob
import os
import re
import subprocess
import sys
import tempfile

PAPER = {'A4': (297, 210), 'A3': (420, 297), 'A2': (594, 420), 'A5': (210, 148), 'A': (279.4, 215.9), 'B': (431.8, 279.4)}


def root_of(p):
    p = os.path.abspath(p)
    if os.path.isdir(p):
        pro = glob.glob(os.path.join(p, '*.kicad_pro'))
        if not pro:
            sys.exit('no .kicad_pro in ' + p)
        p = pro[0]
    if p.endswith('.kicad_pro'):
        p = p[:-4] + '_sch'
    return p


def page_mm(svg):
    t = open(svg).read(2000)
    m = re.search(r'width="([\d.]+)mm" height="([\d.]+)mm"', t)
    return (float(m.group(1)), float(m.group(2))) if m else (297, 210)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('target')
    ap.add_argument('-o', '--out', default=None)
    ap.add_argument('--sheet', default=None)
    ap.add_argument('--width', type=int, default=3000)
    ap.add_argument('--crop', default=None)
    ap.add_argument('--grid', action='store_true')
    ap.add_argument('--no-frame', action='store_true', help='hide the drawing frame and title block')
    a = ap.parse_args()
    sch = root_of(a.target)
    out = a.out or tempfile.mkdtemp(prefix='sch-render-')
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, '*.svg')):
        os.remove(f)
    cmd = ['kicad-cli', 'sch', 'export', 'svg'] + (['--exclude-drawing-sheet'] if a.no_frame else []) + ['-o', out, sch]
    r = subprocess.run(cmd,
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr or r.stdout)
    pngs = []
    for svg in sorted(glob.glob(os.path.join(out, '*.svg'))):
        if a.sheet and a.sheet.lower() not in os.path.basename(svg).lower():
            os.remove(svg)
            continue
        w_mm, h_mm = page_mm(svg)
        png = svg[:-4] + '.png'
        subprocess.run(['rsvg-convert', '-w', str(a.width), '-b', 'white', svg, '-o', png], check=True)
        os.remove(svg)
        pngs.append(png)
        if a.crop or a.grid:
            from PIL import Image, ImageDraw
            im = Image.open(png).convert('RGB')
            k = im.size[0] / w_mm
            if a.grid:
                d = ImageDraw.Draw(im)
                for x in range(0, int(w_mm) + 1, 10):
                    d.line([(x * k, 0), (x * k, im.size[1])], fill=(255, 170, 170), width=1)
                    d.text((x * k + 2, 2), str(x), fill=(200, 0, 0))
                for y in range(0, int(h_mm) + 1, 10):
                    d.line([(0, y * k), (im.size[0], y * k)], fill=(255, 170, 170), width=1)
                    d.text((2, y * k + 2), str(y), fill=(200, 0, 0))
                im.save(png)
            if a.crop:
                x1, y1, x2, y2 = map(float, a.crop.split(','))
                c = im.crop((int(x1 * k), int(y1 * k), int(x2 * k), int(y2 * k)))
                if c.size[0] < 1400:
                    f = 1400 / c.size[0]
                    c = c.resize((1400, int(c.size[1] * f)))
                cp = png[:-4] + '_crop.png'
                c.save(cp)
                pngs.append(cp)
    print('\n'.join(pngs))


if __name__ == '__main__':
    main()
