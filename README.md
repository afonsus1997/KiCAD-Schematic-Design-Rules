# KiCAD Schematic Design Rules

These are the schematic drafting rules of **Afonso Muralha / INSTRIX**, packaged as a **Claude Code skill**. With them Claude can **make, view and evaluate** KiCad schematics that look hand-drawn, not script-generated.

> **The paramount goal is a readable, unambiguous schematic.** A reader should understand the circuit at a glance and be able to read every connection only one way. Every rule here (grid, boxes, orientations, field offsets) serves that goal, and where a rule would hurt readability, readability wins. For example, supplies point up and grounds point down by default, but a power symbol is rotated when that reads better.

The skill has four parts:

- **Rules:** `references/style-guide.md`, measured from Afonso's own schematics.
- **An editing library:** `scripts/kicad_sch.py`, for safe text edits of `.kicad_sch` files.
- **A renderer:** `scripts/render.py`, so Claude actually looks at what it drew.
- **A linter, a verifier and a rubric:** `scripts/sch_lint.py`, `scripts/verify.sh` and `references/evaluation-rubric.md`, to judge a sheet the way a reviewer would.

![A sheet cleaned up by Claude with this skill](docs/images/before-after-power-after.png)

---

## Where the rules come from

The rules were derived from **278 unique schematic sheets** (about 60 projects, 2024–2026), in two ways:

- **Measured:** `scripts/style_stats.py` counted text sizes, label styles, field offsets, power-net names, footprints, box strokes, title insets, box gaps and capacitor pitch.
- **Reviewed by eye:** about 180 rendered sheets.

The newest INSTRIX boards (Nebulosa, GPIO module, Eth-Stamp, Matrix backplane) set the standard. Defects found in the corpus are documented as things *not* to copy.

Some of the measured numbers:

| What | Value | Corpus |
|---|---|---|
| Paper | A4 landscape | 269 / 278 sheets |
| Label and field text size | 1.27 mm | > 99 % |
| Section titles | 1.905 mm, **bold** | 527 / 527 |
| Title inset inside its box | (+2.794, +4.064) mm | most common |
| Gap between section boxes | 3.81 mm | most common |
| Decoupling cap pitch | 10.16–12.7 mm | most common |
| Symbols / labels on the 1.27 mm grid | 99.7 % / 99.3 % | |
| Passive symbols | `R_Small_US`, `C_Small` | about 65 % of R/C |
| Visible third field | Voltage (C), Tolerance (R) | 1172 / 918 parts |
| Mandatory hidden fields | `MANUFACTURER_PART_NUMBER`, `LCSC` on every BOM part | |
| Label style | UPPER_SNAKE, `~{ACTIVE_LOW}`, `NAME{ALIAS}` buses | about 95 % |
| Wire between a power symbol and a passive pin | 1.27 mm (one grid unit), never direct | 396 vs 35 direct |

---

## The style in pictures

All of these are Afonso's hand-drawn sheets.

### Root sheet: a left-to-right block diagram
Sheet symbols are wired pin to pin: power and IO on the left, processor in the middle, front-ends on the right. Mounting holes go bottom-left.

![Root sheet as block diagram](docs/images/example-root-block-diagram.png)

### Sections in a grid, with a solid "Sheet Ports" box
Every circuit sits in a dashed box with a bold Title-Case title. The boxes tile the page with 3.81 mm gaps. All hierarchical labels live in one solid **Sheet Ports** box, each paired with a local label. Struct buses (`FPGA_JTAG{JTAG}`) break out with 45° entries, and a column of design notes runs down the right.

![Sheet Ports box and section grid](docs/images/example-sheet-ports-and-sections.png)

### IC power: bypass ladders per rail
Same-name supply pins are tied together to one power symbol. Each rail gets a row of vertical caps between a rail wire and a ground wire, with `at pin N` callouts.

![IC power unit with bypass rows](docs/images/example-ic-power-bypass.png)

### One decoupling box per rail, plus an ERC-flag corner
Boxes are titled `<RAIL> Decoupling`. Supplies point up and grounds point down: that is the default, and a power symbol may be rotated where it reads better. PWR_FLAGs are collected in one labelled corner.

![Per-rail decoupling boxes](docs/images/example-rail-decoupling.png)

### Analog: clean op-amp layout
The feedback network sits above the amplifier. Reference, Value and Tolerance/Voltage are stacked beside every passive.

![Voltage reference and buffer](docs/images/example-analog-vref.png)

### Never pin to pin, never side-on
A net never lands directly on a pin. Between a power or ground symbol and a capacitor or resistor pin there is always at least **one grid unit (1.27 mm) of wire**, and the same goes between two parts' pins or a test point and a pin. That is how almost every passive in the sheets above is connected.

A pin also never connects directly to a wire running across it. A passive leaves along its own axis on a wire of at least one grid unit: a vertical resistor or capacitor reaches a horizontal rail through a short vertical stub, never by sitting on the rail. No pin ever lands in the middle of a wire. IC pins may turn a corner at their end, and test points are dots on a wire by design. Only 4 of 129 recent hand-made sheets break this.

### Connectors and buses
Connectors are drawn as pin columns with short stubs to local labels. Paired power and ground pins are tied together. Every unused pin gets a no-connect X.

![Back-panel connectors](docs/images/example-connectors.png)

### A spec sheet for impedance-controlled boards
It carries the stackup, the impedance and net-class table, the routing rules and the power/thermal budget.

![PCB specs sheet](docs/images/example-pcb-specs.png)

### What *not* to copy
These are real defects from the corpus, and the linter flags them:

- Copy-pasted section titles: every LDO box below is titled "AVCC5V Regulator".
- Items off the page.
- Ground symbols turned sideways with no readability reason.
- Field text on symbol bodies.

![Anti-pattern: copy-pasted section titles](docs/images/antipattern-copy-paste-titles.png)

---

## Before / after

The **Power sheet of the Matrix backplane**, before and after a cleanup Claude did with this skill. Every net stayed the same and ERC did not change. The style linter went from 7 warnings to 0.

The U19 LDO had been added by a script: no section box, text on text, fields on bodies, and a note running over the next box.

| Before | After |
|---|---|
| ![LDO before](docs/images/before-after-ldo-before.png) | ![LDO after](docs/images/before-after-ldo-after.png) |

The whole sheet: the LDO now has its own **3V3_ISNS Regulator** box in the section grid. The C11, R9, R10 and R11 fields no longer overlap U3, and the notes no longer collide with anything.

**Before**
![Power sheet before](docs/images/before-after-power-before.png)

**After**
![Power sheet after](docs/images/before-after-power-after.png)

---

## Repository layout

```
KiCAD-Schematic-Design-Rules/
├── SKILL.md                      skill entry point (MAKE / VIEW / EVALUATE workflows + core rules)
├── README.md                     this file
├── references/
│   ├── style-guide.md            the full rules, with measured numbers
│   ├── editing-kicad-files.md    how to edit .kicad_sch safely; every trap seen in practice
│   ├── evaluation-rubric.md      9-category, 0-3 scoring rubric for reviews
│   └── exemplars.md              the best hand-made sheets to copy, per circuit type
├── scripts/
│   ├── kicad_sch.py              editing library (Sheet, section, resistor, capacitor, supply, gnd, label, ...)
│   ├── render.py                 sheets -> PNG with the drawing frame, --crop (mm), --grid, --no-frame
│   ├── verify.sh                 ERC (+ delta vs baseline) + netlist load + style lint
│   ├── sch_lint.py               house-style linter
│   └── style_stats.py            corpus statistics (re-derive the rules)
└── docs/images/                  README pictures
```

## Install

The repository root is the skill folder. Clone it into your Claude Code skills folder:

```bash
git clone git@github.com:afonsus1997/KiCAD-Schematic-Design-Rules.git ~/.claude/skills/kicad-schematic-style
# or, from an existing checkout:
ln -s "$(pwd)" ~/.claude/skills/kicad-schematic-style
```

To scope it to one project only, put it, or a symlink to it, in that project's `.claude/skills/kicad-schematic-style`.

### Requirements

- KiCad 9 or 10 (`kicad-cli`), tested with 10.0.8 files (format version 20260306).
- `rsvg-convert` (librsvg).
- Python 3.8+, with Pillow only for `render.py --crop/--grid`. Everything else uses the standard library only.
- Optional:
  - `easyeda2kicad`, for importing LCSC parts;
  - your own symbol libraries: list their folders in `KICAD_EXTRA_SYMBOL_DIRS` (`:`-separated). `kicad_sch.py` looks there for symbols after the project and before the KiCad stock libraries.

## Use

### With Claude
Ask in plain words; the skill triggers on schematic work. For example:

- "Add a 3V3 LDO section to power.kicad_sch."
- "Clean this sheet up so it looks hand-made."
- "Review the schematic before fab."
- "Render the Management sheet."

Claude follows `SKILL.md`:

1. **Lock check, backup, baseline ERC.**
2. **Plan the layout** on the 1.27 mm grid.
3. **Edit by script.**
4. **Verify:** ERC delta, netlist assertions and lint.
5. **Look:** render and read the PNG.
6. **Report.**

### By hand

```bash
S=~/.claude/skills/kicad-schematic-style/scripts

# look at a project (every sheet), one sheet, or a region in mm with a 10 mm grid
python3 $S/render.py path/to/project -o /tmp/r
python3 $S/render.py path/to/project --sheet Power --crop 60,40,200,120 --grid

# electrical + style check (pass an earlier erc.rpt to see the delta)
$S/verify.sh path/to/project [old_erc.rpt]

# style lint only (exit 1 on ERROR; --quiet hides INFO; --json for tools)
python3 $S/sch_lint.py path/to/project --quiet

# re-measure the style from a set of projects
python3 $S/style_stats.py path/to/projects another/path --top 10
```

### Editing library

```python
import sys, os; sys.path.insert(0, os.path.expanduser('~/.claude/skills/kicad-schematic-style/scripts'))
from kicad_sch import *

sh = Sheet('path/to/project/sch/sensing.kicad_sch')       # refuses if KiCad has it open; backs it up
a  = section('VBUS Sense', 20.32, 17.78, 85.09, 58.42)     # dashed box + bold 1.905 title
a += sh.supply('VBUS_RAW', 40.64, 30.48)                  # R1 top pin; symbol lands 1.27 mm above
a += sh.resistor('R1', 40.64, 33.02, '100k', mpn='0402WGF1003TCE', lcsc='C25741')
a += wire(40.64, 35.56, 40.64, 40.64)                     # R1 bottom pin down to the node
a += junction(40.64, 40.64) + wire(40.64, 40.64, 58.42, 40.64)
a += wire(40.64, 40.64, 40.64, 43.18)                     # 1.27 mm+ vertical stub: R2 never touches
a += sh.resistor('R2', 40.64, 45.72, '33k', mpn='0402WGF3302TCE', lcsc='C25779')  # the horizontal wire
a += sh.gnd('GND', 40.64, 48.26)                          # pin coordinate: adds the 1.27 mm stub
a += label('VBUS_SENSE', 58.42, 40.64, 0)
sh.insert(a)
sh.save()
```

Then run `verify.sh` and `render.py`, and look at the result.

## What the linter checks

| Severity | Checks |
|---|---|
| ERROR | Item off the 1.27 grid. Item outside the page or the drawing frame. Duplicate section title on one sheet. |
| WARN | Label not underlined by its wire (wire shorter than the text, or text pointing away). Wire, bus, text or part crossing a sheet symbol. Anything inside the title block. Missing or misnamed `MANUFACTURER_PART_NUMBER` / `LCSC` on a BOM part. Passive pin joining a wire side-on, or any pin landing mid-wire. Power symbol, test point or part directly on a pin (no wire). Non-house text size. Section title not bold or outside a box. Missing Sheet Ports box. Global labels. Upside-down power symbol. Diagonal wire. Placeholder value. Missing footprint. Text overlapping text or a symbol body. Parts outside every section box. Sheet with many parts and no boxes. |
| INFO | Wire crossings and 4-way junctions (avoid unless they read better). Unbalanced page (box block off-centre, first row too low). Rotated or mirrored IC. Missing Description. Label sitting directly on a pin. Hidden Tolerance/Voltage. Sideways power symbols. Non-UPPER_SNAKE labels. Title inset differs. Circuitry on the root sheet. |

Text sizes are estimated from KiCad's stroke-font metrics, so confirm overlap findings on the render. Electrical problems (dangling wires, unconnected pins, merged nets) are ERC's job; `verify.sh` runs both.

## Maintaining

- **When the style changes**, update `references/style-guide.md`. For numbers, re-run `style_stats.py` on the newest projects.
- **When a new exemplar appears**, add it to `references/exemplars.md` and, if it is worth showing, to this README.
- **When a new editing trap is found**, add it to `references/editing-kicad-files.md`. Every entry there exists because the trap happened once.
