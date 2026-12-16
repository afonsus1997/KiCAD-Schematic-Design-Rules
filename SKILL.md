---
name: kicad-schematic-style
description: Make, view and evaluate readable, unambiguous KiCad schematics in Afonso Muralha's INSTRIX house style (dashed section boxes with bold titles, Sheet Ports box, left-to-right flow, supplies up / grounds down, R_Small_US/C_Small with Tolerance/Voltage shown, MPN+LCSC fields, UPPER_SNAKE nets, <PART> Notes blocks). Use whenever Claude adds, moves or deletes anything in a .kicad_sch file, draws a new sheet or section, renders a schematic to look at it, or reviews/grades a schematic ("check the schematic", "clean this up", "make it look like the hand-made sheets", "review before fab"). Includes a text-editing library for .kicad_sch, a style linter, a renderer and an evaluation rubric.
---

# KiCad schematics, Afonso Muralha style

The house style was measured from about 280 of Afonso's own sheets. The newest INSTRIX boards set the standard.

## The paramount goal: readable, unambiguous schematics

Every rule in this skill serves one goal: **a reader understands the circuit at a glance, and can read it only one way.** When a rule and readability conflict, readability wins. Note the deviation in a short comment if it is not obvious why.

Check every change against these questions:

- **Readable:**
  - Can someone new to the board follow the signal and power flow without hunting?
  - Is every text legible: not touching a wire, a body or another text?
- **Unambiguous:**
  - Is it obvious which pin each wire, label and power symbol belongs to?
  - Does every junction look like a junction and every crossing like a crossing?
  - Does each net have one clear name?
  - Does every value carry its unit, tolerance or voltage?

What is *not* fixed:

- **Orientations and positions follow readability.** Supplies up and grounds down is the default. Rotate a power symbol when that reads better. Examples:
  - ground symbols lying sideways at both ends of a horizontal net tie;
  - a supply entering from the side of a crowded IC.
- **Measured numbers** (pitches, offsets, insets) are the usual values, not laws.

The style below is how Afonso gets there. The aim is that a sheet Claude touched cannot be told apart from one he drew by hand:

- nothing jumbled together;
- no text on text;
- no parts outside a section box;
- references and fields placed like the rest of the sheet.

Read these when needed:

| File | When |
|---|---|
| `references/style-guide.md` | **Always**, before drawing or reviewing. These are the rules, with measured numbers. |
| `references/editing-kicad-files.md` | Before any script edit of a `.kicad_sch`. It covers the traps that silently break netlists. |
| `references/evaluation-rubric.md` | When asked to check, review or grade a schematic. |
| `references/exemplars.md` | To find a real hand-made sheet to copy the arrangement from. |

Scripts live in `scripts/` (this skill's folder):

| Script | What it does |
|---|---|
| `kicad_sch.py` | Python library to edit sheets as text: `Sheet`, `section()`, `resistor()`, `capacitor()`, `supply()`, `gnd()`, `label()`, `label_stub()` (wire + label that underlines the text), `wire()`, `text_box()`, `move()`, `set_field()`, `shift_region()` (move a whole box and its contents to rebalance a page), ... |
| `render.py` | Renders sheets to PNG (with `--crop x1,y1,x2,y2` in mm and `--grid`) so you can **look**. |
| `verify.sh` | Runs ERC (with a delta against a baseline), loads the netlist and runs the style lint. |
| `sch_lint.py` | House-style linter: grid, page, text sizes, sections and titles, Sheet Ports, naming, power orientation, fields, overlaps. |
| `style_stats.py` | Measures conventions over a corpus, to refresh the style guide. |

## Always

- **Lock check first.** If a `~*.lck` file exists in the project folder or `sch/`, KiCad is open and will overwrite your edit. Ask the user to close it; meanwhile, dry-run on a copy.
- **Re-read the file before editing.** The user edits by hand between turns.
- **Back up the file before you edit it.** `Sheet()` does this automatically. Report the backup path.
- **Never commit** unless asked.
- **Stay in scope.** Edit only what was asked. If you notice something else, list it and ask.
- **Verify after every edit:**
  1. Run `verify.sh` against the baseline ERC.
  2. Assert the nets you meant to create in the netlist.
  3. Render the area you changed and **read the PNG**.
  4. Fix and repeat until it is clean.
  5. Only then report.

## MAKE: adding or changing circuitry

1. **Understand the sheet.** Render it (`render.py <proj> --sheet "<name>" --grid`) and read the image.
   - Note the section grid, the free areas, and the field offsets and power-symbol style already in use.
   - On repeated sheets, get the instance paths (`Sheet.paths()`) and copy an existing part's reference order (`Sheet.ref_order('C112')`).
2. **Pick an exemplar** from `references/exemplars.md` for this kind of circuit (regulator, decoupling, MCU support, op-amp, connector, root sheet).
3. **Plan the layout on paper first**, in mm on the 1.27 grid, before writing any code:
   - **Section box:**
     - It sits in the page's box grid with a 3.81 mm gap to its neighbours.
     - Give it a unique Title-Case title, using `section()`.
     - If the box has to grow, grow it and move the neighbouring boxes rather than squeezing parts in.
     - **Look at the whole page afterwards:** is the block of boxes centred left-right, are row and column edges aligned, is the density even? Rebalance (move boxes, not parts) if a corner is crammed or the page leans to one side.
   - **Wiring plan:** avoid crossings and 4-way junctions (use labels or offset T-junctions); keep crossings only where they genuinely read better. Line up a section's labels in one column.
   - **Signal flow** left to right. Supplies point up above their part, grounds point down below, unless another orientation reads better.
   - **Clearances:**
     - A vertical passive needs about 8 mm to its right for Reference/Value/Tolerance.
     - Every pin gets at least 1.27 mm of wire **along its own axis** before it meets a power symbol, another pin, a test point or a perpendicular wire. A cap on a horizontal rail sits 1.27 mm below it, on a vertical stub. Give `gnd()`/`supply()` the pin coordinate: they add the stub.
     - A ground symbol plus its name needs 7.62 mm below the pin; a supply plus its name needs 7.62 mm above.
     - A label is about 1.2 mm × its number of characters long.
     - Leave at least 2.54 mm between any two texts.
   - **Decoupling** goes in a horizontal row at 10.16–12.7 mm pitch between a rail wire and a ground wire, or as caps each with their own supply/ground symbol in a row next to the IC.
   - **Between sections**, use local labels on short stubs; hierarchical labels go only in the Sheet Ports box.
   - **Fields on every part:**
     - `MANUFACTURER_PART_NUMBER` and `LCSC` are **mandatory** on every BOM part (see the core rules).
     - Tolerance on resistors and Voltage on caps visible.
     - Real values or `TBD`.
4. **Write one edit script** per sheet that uses `kicad_sch.py`. Keep it in the scratchpad, never in the project.
5. **Verify** (see Always). The edit is done only when all of these hold:
   - ERC delta: nothing new;
   - lint: no new ERROR/WARN in the area you touched;
   - the render is visually clean;
   - **read the render as a stranger would**: every connection is readable one way only.
6. **Update stale notes.** If the change makes an existing note wrong (e.g. "add caps here"), update the note.
7. **Report briefly:**
   - what changed, by reference and net;
   - ERC before → after;
   - anything left over or waived;
   - the backup paths;
   - the next step (e.g. "Update PCB from schematic").

## VIEW: looking at a schematic

- **Render** (the drawing frame and title block are drawn, so anything crossing them shows; `--no-frame` hides them): `python3 scripts/render.py <project|root.kicad_sch> [-o DIR] [--sheet NAME] [--crop x1,y1,x2,y2] [--grid]`, then use Read on the PNGs.
- **Full sheets:** use about 3000 px wide.
- **Detail:** crop a region in mm (page coordinates, the same as in the file), so the 1.27 mm text is readable.
- **Coordinates:** `--grid` overlays 10 mm lines, which lets you map what you see to coordinates in the file.
- **Repeated sheets** render once per instance; look at one of them.

## EVALUATE: reviewing a schematic

1. Run `scripts/verify.sh <project>` (ERC, netlist, lint) and `scripts/sch_lint.py <project>` for the full list.
2. Render every sheet and **look at each one**. The linter approximates text sizes, so confirm each overlap it reports on the render. Things only the eye catches:
   - flow;
   - crowding;
   - stale notes;
   - wrong ground domain;
   - placement that makes no sense.
3. Score with `references/evaluation-rubric.md` (9 categories, 0–3 each).
4. **Report:**
   - the scores;
   - findings ordered by severity, each with sheet, item and a concrete fix;
   - what you checked and could not check.
   - Don't fix anything unless asked; offer to.

For deeper electrical analysis, other skills can help if they are installed, e.g. `kicad-happy:kicad`:

- power trees;
- regulator checks;
- datasheet cross-checks;
- SPICE.

## Core rules (short form: the full list is in style-guide.md)

| Area | Rule |
|---|---|
| Paper and text | A4. All text 1.27 mm; section titles 1.905 mm **bold**. Everything on the 1.27 grid. |
| Sections | Dashed boxes, title at (+2.794, +4.064) inside, 3.81 mm gaps, unique titles, nothing outside a box, **nothing crossing the drawing frame, title block or a sheet symbol**. A solid **Sheet Ports** box holds all hierarchical labels, each with a matching local label. **Distribute the boxes with care:** block centred left-right on the page, first row 18–20 mm from top/left, shared edges per row/column, even density, blocks in reading order. |
| Root sheet | Left-to-right block diagram of sheet symbols, wired pin to pin, plus mounting holes. Files in `sch/snake_case.kicad_sch`. Repeated circuits are one file used N times. |
| Power symbols | Supplies point up, grounds point down by default; rotate them when that reads better. A local ground symbol per part. Rails `VCC3V3`, `AVCC_5V`, `_RAW`; distinct grounds joined only by NetTie with a note. An `ERC power flags` corner. |
| Wiring and labels | **Avoid crossings and 4-way junctions** (allowed only where they read better). **Labels in columns** at the section edge. **Every label is underlined by its wire**: label at the wire's free end, wire under the whole text, text pointing back toward the connection. **Pins leave along their axis**: a passive's pin never sits on a wire running across it (a vertical cap meets a horizontal rail through ≥ 1.27 mm of vertical wire), and no pin lands mid-wire as a T. **Never pin to pin**: at least 1.27 mm of wire between any pin and a power symbol, label, test point or other pin. Wires inside a section, junction on every T, 90° bends. Local labels between sections. No global labels. Struct buses `NAME{ALIAS}` with 45° entries. No-connect on every unused pin. |
| Nets | UPPER_SNAKE, `~{ACTIVE_LOW}`, `_P/_N`. |
| **BOM fields (mandatory)** | Every part that goes in the BOM (in_bom; not power symbols, flags, net ties, mounting holes, test pads, jumpers, fiducials or logos) carries two hidden fields, filled in and named exactly like this:<br>• `MANUFACTURER_PART_NUMBER`: the full orderable MPN (`0402WGF1002TCE`, `TPS16630PWPR`);<br>• `LCSC`: the LCSC/JLC part number, `Cxxxxx`.<br>No `MPN`, `LCSC Part` or other variants. DNP parts carry them too. If a number is not chosen yet, say so in the report; never invent one. |
| ICs | Upright, never mirrored. Value = MPN. Unused pins get no-connect. Every BOM part has a filled Description. |
| Passives | `R_Small_US` / `C_Small`, 0402 by default. Reference, Value, then Tolerance (R) or Voltage (C) stacked at +2.032 mm beside the part. DNP flag for options. |
| Notes | `<PART> Notes:` + `- ` bullets with datasheet refs, equations with the chosen result, placement rules. Inside the section, 1.27 mm, no border. |
| Design habits | 22 Ω series R on fast MCU/FPGA IO; options kept as JP / DNP 0 Ω; TPs on every rail and key control net. In reviews, flag connectors without ESD protection. |
