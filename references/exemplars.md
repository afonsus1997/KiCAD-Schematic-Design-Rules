# Exemplar sheets

These are real hand-drawn sheets that show the house style at its best. Renders of most of them are in `docs/images/` next to this skill.

- **Before drawing** something similar, open the matching image and copy its arrangement: box grid, spacing, field offsets.
- **If the user has the source projects locally,** ask where they are and render the real sheet with `scripts/render.py`.

| What to copy | Image | Sheet | Why |
|---|---|---|---|
| Root / block diagram | `docs/images/example-root-block-diagram.png` | Nebulosa Digital board, root | Power and IO on the left, uC centre, FPGA/AFE right, pins wired pin to pin, mounting holes bottom-left. |
| Child sheet with Sheet Ports + section grid | `docs/images/example-sheet-ports-and-sections.png` | Nebulosa Digital, *FPGA System* | Newest style. Solid Sheet Ports box, struct buses, dense tiled sections, config notes column. |
| IC power unit + bypass ladder | `docs/images/example-ic-power-bypass.png` | Nebulosa Digital, *uC Power* | Per-rail cap rows, `at pin N` callouts, L-shaped box around notes. |
| Per-rail decoupling boxes | `docs/images/example-rail-decoupling.png` | Eth-Stamp-H, *RTL8370N Power* | `<RAIL> Decoupling` boxes, one supply symbol and one ground symbol per row, ERC power-flag corner. |
| Analog reference / buffer | `docs/images/example-analog-vref.png` | Nebulosa ADC2, *Vref* | Clean op-amp layout, feedback above, lint-clean. |
| Connectors, Ethernet, struct buses | `docs/images/example-connectors.png` | GPIO module MB, *Backpanel* | Connector pin columns, struct buses, box grid. |
| PCB spec sheet | `docs/images/example-pcb-specs.png` | Eth-Stamp-H, *PCB Specs* | Stackup, impedance table, routing rules and power/thermal in text boxes. |
| Regulator tiles at identical pitch (**anti-pattern titles**) | `docs/images/antipattern-copy-paste-titles.png` | Nebulosa Power, *Power Regulation* | Good LDO tiling and notes, but every box is titled "AVCC5V Regulator". **Don't** copy that. |
| A cleaned-up regulator section | `docs/images/before-after-ldo-after.png` | Matrix backplane, *Power* | A script-placed LDO redrawn in house style. |
| Regulator subtitles, multi-level hierarchy | none | PDP-L (2025), *Power: PS & PL* | 2×2 regulator grid with "Power supply / Enabled by / PG" subtitles under each title. |
| Signal conditioning, nested sub-boxes | none | Cardinal640 proxy board (2025), *Signal Conditioning* | Repeated LVDS drivers stacked on a pitch, dotted sub-boxes inside a section. |

## Style evolution

How Afonso's style changed over time, so you can tell which version is current:

- **2024 hobby boards:**
  - small dashed boxes, sparse pages;
  - `+5V`-style rails;
  - few notes.
- **2025 boards** (uPGRADE, PDP-L, Cardinal640):
  - full sectioning, Sheet Ports box, struct buses;
  - regulator subtitles;
  - `VCC5V0`-style rails;
  - some solid boxes.
- **2026 INSTRIX boards** (current):
  - dashed boxes with bold 1.905 titles and a solid Sheet Ports box;
  - MPN + LCSC on every part;
  - Tolerance/Voltage shown;
  - `<PART> Notes:` blocks, spec sheets, net classes by pattern;
  - `VCC3V3`/`AVCC_5V` rails, `_RAW` suffix, net ties between ground domains.
