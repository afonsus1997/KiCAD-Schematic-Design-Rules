# Schematic style guide (Afonso Muralha / INSTRIX house style)

This guide was derived from Afonso's own projects:

- **Corpus:** 278 unique `.kicad_sch` sheets from about 60 of Afonso's projects (2024–2026).
  - The numbers come from `scripts/style_stats.py` over all of them.
  - About 180 rendered sheets were also reviewed by eye.
- **Newest style:** INSTRIX boards from 2026 (Nebulosa-Digital, GPIO-MB, ADC2, Eth-Stamp-H). Older projects (Spin.Works / uPGRADE / PDP-L, 2024-25) show where the style came from.
- **Conflicts:** when the two disagree, follow the newest style.

## 0. The paramount goal

**A schematic must be readable and unambiguous.** A reader should understand the circuit at a glance, and be able to read each connection only one way. Every rule below is a means to that end.

- **Readability wins.** If following a rule would make a part of the sheet harder to read, break the rule there.
- **Typical ambiguities to remove:**
  - a power symbol, label or test point that could belong to two pins;
  - a wire that passes through a pin end or a junction;
  - a junction dot hidden under text;
  - a crossing that looks like a T;
  - a value without a unit;
  - two names for one net;
  - text that could belong to two parts.
- **Always judge on the render, not the file.** The rendered sheet is what people read.

Rule strength:

- **MUST**: always seen in the polished sheets.
- **SHOULD**: the strong default.
- **MAY**: accepted variants.

---

## 1. Page and project

| Item | Rule |
|---|---|
| Paper | **A4** landscape (269/278 sheets). Use portrait A4 only for long repeated stacks (8× RJ45, line-driver ladders). Use A3 only for imported vendor reference designs. |
| Drawing sheet | The project's embedded `worksheet.kicad_wks`. Never draw your own title block. |
| Title block | `title` = sheet name in Title Case (`MCU - Power`, `RTL8370N System`). `date` is ISO `YYYY-MM-DD`. `rev` is `V1.0`/`1.0`. `comment 1` = `Engineer: Afonso Muralha`. |
| Text size | **Everything 1.27 mm**: labels, fields, notes and pins (99.8 % of all text). The only other size is 1.905 for section titles. |
| Grid | 1.27 mm (50 mil). Symbol origins, wire ends and labels are 100 % on grid in his sheets. |
| Project settings | `label_size_ratio 0.375`, `text_offset_ratio 0.15`, `junction_size_choice 3`, inter-sheet refs off. |
| Bus aliases | Defined in the project (`SPI`, `I2C`, `UART`, `JTAG`, `QSPI`, `USB2`, `USB3`, `ETH`/`ETH_100B_T`, `SD`, `FPGA_SERIAL_PGM`, ...). |
| Net classes | By pattern on net names (`*ETH.*` → `ETH 100Ohm`, `*USB2*` → `USB 90Ohm`, a `Power` class), never by hand per net. |

## 2. Hierarchy

- **Root sheet = block diagram.** It holds only:
  - sheet symbols;
  - mounting holes (H1..Hn, bottom-left; pin no-connected or to the chassis/ground net);
  - the board-to-board / main connector if there is one.
- **Signal flow on the root** goes **left to right**: power and input connectors on the left, processor in the middle, front-ends and outputs on the right.
  - Sheet pins are wired pin to pin with straight horizontal wires.
  - Inputs go on the left edge of a sheet symbol, outputs on the right.
  - Group pins by function with a blank pin-pitch between groups.
- **Sheets that need no wiring** (Power Regulation, PCB Specs, Fabrication Notes) are parked in a corner without pins.
- **Sheet names** are Title Case and functional: `uC System`, `FPGA IO0`, `Power Input`, `RTL8370N Ports 4 & 5`, `Output Protection BK0`. Older projects used `Category: Item` (`Comms: Ethernet`).
- **Sheet files** go in `sch/` with snake_case names (`sch/uc_power.kicad_sch`, `sch/fpga_system.kicad_sch`).
- **Big ICs** (MCU, FPGA, switch) are split by function into sub-sheets `<IC> Power`, `<IC> System`, `<IC> IO0/IO1`, and into **symbol units** named by function (Port A, Power, System / Clock).
- **Repeated circuits** (channels, cells, banks) are **one file instantiated N times**, stacked on an exact pitch, with instance names `Module 0..6`, `BK0..BK3`, `Cell1..`.
- **A spec sheet** (`PCB Specs` / `Fabrication Notes`) is added on boards with impedance control. It carries:
  - the stackup;
  - impedance and net-class tables;
  - routing rules;
  - the power/thermal budget.

## 3. Sheet layout: sections

Every circuit on a child sheet lives in a **section box**.

- **Box style:** a `rectangle` with stroke `width 0`, **`type dash`**, fill none, and the default (blue) colour.
- **Title:** free `text`, **1.905 mm, bold**, Title Case, inside the box. Its anchor is at **(+2.794, +4.064) mm** from the box's top-left corner.
- **Title wording:** names the function or the rail.
  - Examples: `3V3 Regulator`, `Hot-Swap Controller`, `Main XTAL`, `BOOT/RST`, `VCCINT Bypass`, `AVDDH Decoupling`, `USB Protection`, `Backplane Connector`, `ERC power flags`.
  - Rail-decoupling boxes are titled `<RAIL> Decoupling` or `<RAIL> Bypass`.
- **Unique titles.** Never leave a copy-pasted title (this is the most common defect in the corpus: three boxes all called "AVCC5V Regulator").
- **Tiling:**
  - Boxes tile the page in a grid of rows and columns.
  - **The gap between neighbouring boxes is 3.81 mm.** Boxes in one row share top and bottom edges.
- **Distribute the blocks on the page with care.** The page should look composed, not dumped. Measured on 44 sheets:
  - **Balanced left to right:** the block of boxes is centred between the left and right frame edges (median centre 148.6 mm on the 297 mm A4 width). Left and right margins are about equal.
  - **Anchored top-left:** the first row starts about 18–20 mm from the top and left edges. The title block stays clear; the bottom margin is larger (median about 49 mm).
  - **Rows and columns:** boxes in a row share top and bottom edges, and boxes in a column share left and right edges. Size boxes to their content plus a comfortable border, then stretch neighbours so the edges line up. No ragged staircases.
  - **Reading order:** place blocks in signal or power order: inputs and sources top-left, outputs bottom-right, support circuits (decoupling, ERC flags, notes) at the end.
  - **Even density:** spread the blocks so no corner is crammed while another is empty. Use the free space as margin around boxes, not as one big hole. Typical coverage is 20–50 % of the usable page. A lightly filled sheet is fine if the blocks are balanced; don't stretch circuits to fill it.
  - **One idea per sheet:** if a sheet overflows, split it into another sheet instead of shrinking the gaps.
- **Sheet Ports box:** on every child sheet with hierarchical labels.
  - It is a **solid** rectangle titled `Sheet Ports`, in the top-left (or bottom-left) corner.
  - It holds every hierarchical label. Each one sits on a short wire stub with the **matching local label** on the other end. Buses come first in the left column, single nets in the next column(s).
  - The circuit sections then use **only local labels**.
- **Nothing outside boxes** except the Sheet Ports box itself, and nothing outside the page frame. That includes pasted images: they must fit inside the frame.
- **Nothing crosses the sheet's own elements.** No wire, bus, label, text, box, image or part may cross or overlap:
  - the drawing frame: its **inner** border, 12 mm in from the paper edge (10 mm margin + the 2 mm coordinate ribbon). On A4 landscape everything stays within x 12–285, y 12–198;
  - the title block. The house INSTRIX title block (logo + fields) is wider than KiCad's default: on A4 landscape it covers **x 166–285, y 173.5–198**, so nothing below y 173.5 may reach past x 166. The checker reads the real size from the project's worksheet;
  - a hierarchical sheet symbol. Wires meet a sheet symbol only at its pins; route around it, never through it, and keep labels and notes off its body.
- **Dotted sub-boxes** (`type dot`) are allowed inside a section, for an optional sub-circuit or a bracket around a DNP option.

## 4. Placement and signal flow

- **Left to right:** inputs on the left, outputs on the right, on both the schematic and the sheet symbols.
- **Power and ground symbols:**
  - **Supply symbols point up**, name above. **Ground symbols point down**, name below. This is the default, not a law: rotate a power symbol when that makes the sheet easier to read. Examples:
    - grounds lying sideways at both ends of a horizontal net tie;
    - paired power/ground pins along a connector pin column;
    - a supply entering a crowded IC from the side.
  - Never rotate one just to make it fit. Upside-down symbols (a ground pointing up) almost never read better.
  - Negative analog rails (`AVCC_-5V`) may use a down-pointing arrow.
  - Each local ground connection gets **its own ground symbol** right under the part, on a **1.27 mm wire** (see §5, *Never pin to pin*). Don't draw long ground wires across the section.
- **Regulator section** in datasheet order, left to right:
  - VIN rail, then input caps, then a TP on the input, then the IC, then the inductor/divider, then output caps and a TP on the output, then the VOUT rail.
  - EN/UV dividers and feedback networks hang below the IC.
  - The PG pull-up goes to the side, with a TP.
  - A subtitle or note under the title may give: supplied rails / EN source / PG destination.
- **Decoupling:**
  - Caps **vertical**, in a **horizontal row**, between a top rail wire and a bottom ground wire, with **one** supply symbol and **one** ground symbol for the row.
  - Pitch 10.16–12.7 mm. Values descend left to right (bulk first, then 1 µF, then 100 nF).
  - Optionally add a small text `at pin 16` next to the cap that belongs to a specific pin.
  - A few caps beside a small IC may instead each have their own supply and ground symbols, in a row next to the IC.
- **ICs:**
  - **Upright and unmirrored** (262 of 265 ICs), so pin names read normally. Rotate or mirror only passives, diodes and transistors.
  - Value = full MPN, Reference above the body.
  - The IC power unit is drawn on its own: same-name supply pins are tied by one vertical wire to one supply symbol, and grounds the same way below.
  - **Every unused pin gets a no-connect X.**
- **Op-amps:**
  - Triangle points right.
  - The feedback R sits directly above the amplifier. The optional feedback C (often DNP, value `TBD`) sits one row higher.
  - The power unit (V+/V−) is a separate small block with its own 100 nF caps.
- **Connectors:**
  - A vertical pin column. Signals leave on short stubs to local labels.
  - Paired power/ground pins are tied by a short vertical wire with junction dots to one power symbol.
  - Unused pins and MP pins get no-connect X.
  - A matching-cable or mating-part note goes under it (`FPC Cable: C54350122`).
- **Repeated blocks** (channels, LEDs, RJ45, LDOs) are tiled at an **identical pitch with identical label and field offsets**.

## 5. Connectivity

| Item | Rule |
|---|---|
| Inside a section | Wires, 90° bends only, **junction dot on every T**. |
| **Avoid wire crossings** | 95 of 129 sheets have none. When two nets would cross, route around or use a pair of local labels. Cross only where the alternative is worse (e.g. a single crossing that keeps a differential pair or a feedback loop visually intact). A crossing never carries a junction dot. |
| **Avoid 4-way junctions** | 1489 T-junctions vs 93 four-way (6 %). A 4-way dot can be misread as a crossing. Split it into two T-junctions one grid step apart, unless that makes the drawing harder to follow (dense connector ties, bus breakouts). |
| **Labels in columns** | 80 % of labels share their x with at least two others. Extend the stubs so a section's labels line up in one column (typical stubs 15–19 mm, 19.05 most common) at the section's edge, left- or right-justified as one group. |
| **Pins leave along their axis** | A pin never connects directly to a wire running across it. **Passives** (R, C, L, D, ferrites, fuses): the wire at each pin continues in the pin's own direction for at least one grid unit (1.27 mm). A vertical cap on a horizontal rail hangs 1.27 mm below it on a vertical stub, with the junction on the rail, never with its pin end on the rail. **Any part:** a pin end never lands in the middle of a wire (a T on the pin). An IC pin may turn a corner right at its end, because the pin line is already the stub. Test points are dots on a wire by design. Measured: violations in only 4 of 129 recent sheets. |
| **Labels are underlined by their wire** | Every local label sits at the **free end** of a wire, and that wire runs under the **whole length of the text**, so the label reads as connected at a glance. The text points back along the wire toward the connection, never away from it into empty space. Measured: 2929 of 2941 hand-drawn labels (99.6 %). A label hanging off the end of a short stub, or with its text pointing away from the wire, is wrong: flip it and lengthen the stub (about 1.27 mm per character, rounded up to the grid). Hierarchical and global labels connect at their flag instead. |
| **Never pin to pin** | A net never lands directly on a pin. Between a power/ground symbol and a pin, between two part pins, and between a test point and a pin there is always **at least one grid unit (1.27 mm) of wire**. 1.27 mm is the usual stub (396 of the measured power→passive connections; 2.54 mm in 62, direct only in 35). |
| Between sections, same sheet | **Local labels** on short wire stubs: 2.54–10 mm from the pin, label at the free end. Avoid putting a label directly on a pin. |
| Between sheets | Hierarchical labels (only inside the Sheet Ports box) and sheet pins. |
| Global labels | **Avoid.** They are only found in old sheets, with the note "too many sheet ports is boring". New work uses hierarchy. |
| Label orientation | Horizontal (angle 0 / 180) on 95 % of labels. Use vertical labels only on vertical stubs when space is tight. |
| Buses | Vectors `NAME[0..7]`. Struct/alias buses `NAME{ALIAS}` with members `NAME.MEMBER` (`USB3.TX_P`, `LCD_SPI.SCK`). **45° bus entries**, each with its member label, aligned in a column. Never use a bus line as a signal wire. Diff pairs can't go into one bus with other diff pairs if the pair properties must be kept (backplane note). |
| No-connects | On every unused IC, connector, sheet-symbol and mounting-hole pin. |
| PWR_FLAG | One labelled corner box/text `ERC power flags` on the power or management sheet, one flag per externally fed net. Don't scatter them. |

### Net naming

- **Signals:** `UPPER_SNAKE_CASE` (95 %).
  - Active low uses KiCad overbar syntax: `~{RESET}`, `USB3_~{EN}`, `SPI.~{CS}`.
  - Differential pairs end in `_P`/`_N`.
  - Indexed signals end in `_0.._7`.
  - Per-instance prefixes: `BK2_`, `P0_`, `ETH0.`.
- **Positive rails:** `VCC<V>V<frac>` (`VCC3V3`, `VCC1V8`, `VCC5V`, `VCC24V`).
  - `_RAW` = unregulated/unfiltered input (`VCC24V_RAW`, `AVCC_15V_RAW`).
  - Domain prefixes: `AVCC_5V`, `AVCC_-5V`, `FPGA_3V3`, `WCH_VDD`, `VCC3V3_D` (isolated digital side).
  - Pick one form per project. Never mix `VCC5V` and `VCC5V0` in a project.
- **Grounds:** `GND`.
  - Separate returns get distinct names: `DGND`, `PWR_GND`, `SIG_GND`, `ISENSE_REF`, `I+/GND` (floating analog island).
  - They join only through `NetTie_2` parts (NT1, NT2) with a note saying where to place them.
- **Power symbols:** stock `power:GND` (ground) and `power:VCC` / `power:VBUS` / `power:+24V` (supplies), with the **Value renamed to the net name**.
  - A power symbol's Value *is* the global net name.
  - Hidden `power_in` pins on a part also create global nets. Make them `passive`, or name them like the real rail.

## 6. Parts and fields

| Part | Symbol | Default footprint | Visible text |
|---|---|---|---|
| Resistor | `Device:R_Small_US` (`R_US` acceptable) | `R_0402_1005Metric` (0603 for power/HV, 2512 shunts) | Ref, Value, **Tolerance** (`1%`) |
| Capacitor | `Device:C_Small` (`C` acceptable) | `C_0402_1005Metric` (0603/0805/1206/1210 by voltage/value) | Ref, Value, **Voltage** (`16V`, `100V`) |
| Inductor / ferrite | `Device:L_Small` / `L` | per part | Ref, Value (`600Ω@100MHz` for beads) |
| LED | `Device:LED` | `LED_0603_1608Metric` | Ref, colour (`RED`) |
| Test point | `Connector:TestPoint_Small` | per board | Ref (`TP7`) |
| Mounting hole | `Mechanical:MountingHole_Pad_MP` | Instrix_Mounting_Holes | Ref |
| Net tie | `Device:NetTie_2` | per tie | Ref |

- **Field placement:**
  - Vertical passive: fields stacked on one side.
    - Reference at (+2.032, −1.27), Value at (+2.032, +0.762), Tolerance/Voltage at (+2.032, +2.794), left-justified.
    - Mirror to the left side (right-justified) when the right side is busy.
    - Variants seen in his sheets: (+2.54, ±1.27) and (+3.81, −1.27/+0.76).
  - Horizontal passive: Reference and Value centred above the body. The third field goes below or above the value.
  - Field text never overlaps a body, a pin, a wire or another field.
- **Mandatory BOM fields: `MANUFACTURER_PART_NUMBER` and `LCSC`.**
  - Every part that goes in the BOM carries both, hidden and **filled in**. That includes passives, ICs, connectors and DNP parts.
  - Not needed on non-BOM items: power symbols, PWR_FLAGs, net ties, mounting holes, test pads, solder jumpers, fiducials and logos.
  - `MANUFACTURER_PART_NUMBER`: the full orderable manufacturer part number (`0402WGF1002TCE`, `CL05B104KO5NNNC`, `TPS16630PWPR`).
  - `LCSC`: the LCSC/JLCPCB part number, `Cxxxxx` (`C25744`). The board is assembled from it.
  - The names are exactly these. Never `MPN`, `LCSC Part`, `Manufacturer_part_no` or other variants: BOM export depends on them.
  - Never invent a number. If the part is not chosen yet, use the best real candidate and say so, or leave the field empty and report it as an open item.
- **Other hidden fields on every BOM part:** `Footprint` and a **filled `Description`** (90 % of parts), plus `Datasheet` where useful (only 13 % have one: optional). Caps may also carry `Dielectric` (`X7R`).
- **Value formats:**
  - R: `10k`, `4.7k`, `49.9k`, `1M`, `0`, `22`, `8m`.
  - C: `100nF`, `4.7uF`, `22pF` (always with the unit and the `F`).
  - ICs: full orderable MPN (`TPS16630PWPR`).
  - Use `TBD` for an unchosen value. Never leave `xxxV` placeholders.
- **DNP:** keep the part, set KiCad `dnp yes` (red X, greyed out). Used for options (0 Ω straps, optional feedback C).
- **Custom parts** go into the matching `<Org>_<Category>` symbol/footprint library of the organisation (`Instrix_Power_Management`, `Instrix_Resistor.pretty`, ...).
  - Import with `easyeda2kicad --lcsc_id=Cxxxx --full`, then clean the symbol: pins on the 2.54 grid, inputs left, outputs right, power top, GND bottom.
  - Use the KiCad stock footprint when an equivalent exists.

## 7. Annotations

- **Notes:** plain `text` or a borderless `text_box`, 1.27 mm, not bold, inside the section they describe (usually bottom-left of the box) or in a free column at the right edge.
- **Format:** a header line `<PART> Notes:` / `Datasheet notes:` / `Notes about controlled impedance:`, followed by `- ` bullets.
- **Content** is engineering, not prose:
  - datasheet requirements with section/table/figure numbers;
  - design equations with the chosen result (`ILIM = 1.18 × RILIM^−1.072 → 7.5 kΩ ≈ 150 mA`, `Vout = 1.173 × (1 + R1/R2) = 3.31 V`);
  - strap and boot meanings;
  - placement rules (`Place at management connector and last module connector`, `As close as possible to 16, 17`);
  - matching connector/cable part numbers;
  - short TODOs (`replace with TMUX6112`).
- **Tables:** KiCad `table` objects, or space-aligned text (truth tables, pinouts, stackups).
- **Images:** datasheet snippets are allowed if they are small, inside a section and inside the page. No dark-theme screenshots or plots.
- **Tone:** short, direct and technical.

## 7b. Design conventions (circuit habits seen across his boards)

These are engineering habits, not drawing rules. Follow them by default and say so when deviating.

- **Series resistors (22 Ω) on fast MCU/FPGA IO lines** that leave the chip or cross the board: the third most used resistor value (47 uses, almost all on uC/FPGA IO sheets).
- **Options are drawn, not deleted:** solder jumpers (`JP`, 38 used) for straps and configuration, 0 Ω links marked DNP (28) for build variants. The unused alternative stays on the schematic with `dnp yes`.
- **Test points on every rail and on key control/status nets:** VIN/VOUT of each regulator, enables, power-good, reset, clocks (162 TPs, about 1.3 per sheet).
- **Review checkpoint, ESD at connectors:** he uses TPD1E10B06, BAT54S and SMAJ/SMBJ parts, but not on every connector (5 of 51 connector sheets). In a review, flag every external connector without protection and ask whether that is intended.

## 8. What "bad" looks like (the defects seen in the corpus, don't repeat them)

- Copy-pasted section titles not renamed.
- Blocks dumped in one corner, ragged box edges, or an unbalanced page.
- Wires crossing where labels would read better; 4-way junction dots.
- Objects off the page or outside every box.
- Field text over a symbol body. Mirrored op-amps with clashing pin text.
- Power symbols rotated for no readability reason (e.g. grounds pointing up). Long ground wires instead of a local ground symbol.
- Root sheet mixing circuitry with sheet symbols. Pinless sheet symbols wired with global labels.
- `VCC5V` vs `VCC5V0` in one project. Hidden power pins that silently merge nets.
- Power symbols, test points or other parts stuck directly on a pin with no wire between.
- Dangling wires, stray labels, labels left over after deleting a part, bus lines used as wires.
- Placeholder values (`xxxV`), and missing LCSC/MPN on BOM parts.
