# Evaluation rubric

Use this rubric to review a sheet or a whole project.

**What matters most:** is the sheet readable and unambiguous? A sheet that follows every style rule but can be misread fails the review. A sheet that bends a rule so it reads better passes.

1. Run `scripts/sch_lint.py`, `scripts/verify.sh` and `scripts/render.py`.
2. **Look at every rendered sheet.**
3. Score each category 0–3:
   - 0 = absent or broken;
   - 1 = rough;
   - 2 = house style with lapses;
   - 3 = exemplar quality.

Report the scores, then the findings ordered by severity. Each finding gives the sheet, the item (ref/label/coords) and a concrete fix.

| # | Category | 3 looks like | Typical lapses |
|---|---|---|---|
| 1 | **Electrical integrity** | ERC clean apart from understood/waived items. No dangling wires, stray labels or 1-node nets. No unintended merges (hidden power pins). | Label next to but not on a wire; deleted part leaves wires behind; `multiple_net_names` |
| 2 | **Hierarchy** | Root sheet is a left→right block diagram, pins wired, inputs left / outputs right. Functional Title-Case sheet names, `sch/snake_case` files. Repeated circuits use one file. | Pinless sheets + global labels; circuitry on the root |
| 3 | **Sections and page layout** | Blocks distributed with care: centred left-right, rows/columns with shared edges, even density, reading order. Every circuit in a dashed box with a unique bold 1.905 Title-Case title at (2.794, 4.064). Boxes tile a grid with 3.81 gaps. Solid "Sheet Ports" box. | Copy-pasted titles; parts outside boxes; one tiny block in an empty page |
| 4 | **Flow and placement** | Left→right signal flow. Supplies up, grounds down by default (rotated only where that reads better), a local ground per part. Regulators in datasheet order. Decoupling rows. Repeated blocks on an exact pitch. | Sideways ground; long ground wires; crossing wires; zig-zag flow |
| 5 | **Connectivity style** | No avoidable crossings or 4-way junctions; labels in columns, each underlined by its wire for the full text length. Nothing crosses a sheet symbol, the frame or the title block. Nothing lands directly on a pin (≥ 1.27 mm wire); every pin leaves along its axis, never side-on to a wire. Wires inside sections. Local labels on stubs between sections. Hierarchical labels only in Sheet Ports. Struct buses `X{ALIAS}` with 45° entries. NC on every unused pin. Junction on every T. | Power symbol or part stuck on a pin; global labels; labels on pins; diagonal wires; missing NC |
| 6 | **Naming** | UPPER_SNAKE signals, `~{}` active low, `_P/_N` pairs. Rails `VCC3V3`/`AVCC_5V`/`_RAW`, one form per project. Distinct grounds joined only by net ties. | `VCC5V` + `VCC5V0`; lower-case nets; unnamed nets between sections |
| 7 | **Part data** | ICs upright and unmirrored; Description filled. R_Small_US/C_Small, 0402 default. Ref/Value + Tolerance (R) / Voltage (C) visible, stacked beside the part. `MANUFACTURER_PART_NUMBER` + `LCSC` filled on every BOM part (mandatory). Real values or `TBD`. DNP flag, not deletion. | Hidden tolerance/voltage; missing LCSC; `xxxV`; wrong field names |
| 8 | **Legibility** | No text on text, text on bodies or text on wires. Everything on the 1.27 grid and inside the page frame. All text 1.27 except titles. | Fields over bodies; off-page images; 1.0/1.1 mm text |
| 9 | **Annotation** | `<PART> Notes:` blocks with datasheet refs, equations with the chosen result, placement rules, matching parts. Spec sheet with stackup/impedance where relevant. ERC power-flag corner. | No rationale for values; stale notes that contradict the circuit |

**Design checkpoints** (report, don't score): external connectors without ESD protection; fast IO without series resistors; rails or control nets without test points.

**Overall:** the sum out of 27.

- **≥ 24** = exemplar.
- **18–23** = good, with clean-ups.
- **< 18** = needs rework before review or fab.

## Reviewing changes you made yourself

Hold your own edits to the same bar, and look for the usual signs that a script placed the parts:

- items clumped together, or stacked at the same coordinates;
- ground symbols pointing up, or power symbols rotated with no readability gain;
- fields still at the symbol origin;
- new parts outside every section box;
- references that skip numbers or don't follow the existing order on repeated sheets;
- notes that still describe the state before the edit.
