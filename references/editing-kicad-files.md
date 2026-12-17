# Editing `.kicad_sch` files safely (KiCad 9/10, file version 2025xxxx+)

Claude edits schematics as text through Python scripts that use `scripts/kicad_sch.py`.

- The format is easy to break in ways that load fine but are electrically wrong.
- Every rule below comes from a real incident.

## Before touching a file

1. **Is KiCad open?** Look for `~*.lck` files in the project folder and in `sch/`.
   - If there is one, KiCad will overwrite your edit on its next save, or will show a stale copy.
   - Ask the user to close the project, and do a dry run on a copy in the meantime.
   - `Sheet()` refuses to open a locked project unless you pass `force=True`.
2. **Re-read the current file.** The user edits by hand between turns, so never reuse coordinates from an earlier turn.
3. **Back up.** `Sheet()` copies the file to `$TMPDIR/kicad-sch-backups/` on open. Say where the backup is when you report.
4. **Baseline:** run `scripts/verify.sh <project>` once before editing. Keep `erc.rpt` and pass it as the baseline afterwards.

## Structure facts

- **Units and grid:** units are mm, y points down, and everything sits on the 1.27 grid (`snap()`). Use `fmt()` for numbers: KiCad writes `101.6`, not `101.60`.
- **Embedded library symbols:** every placed symbol needs its library symbol embedded in `(lib_symbols ...)` under the exact `lib_id`.
  - `Sheet.add_lib('Lib:Name')` copies it from:
    1. another sheet of the project, then
    2. the folders in `$KICAD_EXTRA_SYMBOL_DIRS` (your own libraries, `:`-separated), then
    3. the stock KiCad symbols (`$KICADn_SYMBOL_DIR` or the install folder).
  - An empty `(lib_symbols)` must be expanded, not appended to.
- **Instances:** every symbol carries `(instances (project "<name>" (path "/<root-uuid>/<sheet-uuid>..." (reference "R12") (unit 1))))`.
  - **Repeated sheet** (one file used N times): one `path` per instance, each with its own reference.
  - Get the paths from `Sheet.paths()`.
  - Copy the reference order of an existing part with `Sheet.ref_order('C112')`. KiCad's annotation order is often not the sheet order (e.g. M0, M2, M3 … M1), and new parts must follow the order the existing parts use.
  - **Per-instance values are impossible.** Parts that differ per instance (slot-ID resistors, addresses) belong on the parent sheet, at the sheet pin.
- **Power symbols:**
  - A power symbol's **Value is a global net name**. Renaming the Value renames or merges the net.
  - References are `#PWRnnnn` and `#FLGnn`. Take the next free number across the **whole project**: `_pwr_refs` only sees one file, so check the other sheets too.
- **Hidden `power_in` pins** on a symbol (stacked VCC/GND pins of modules) create **implicit global nets** named after the pin.
  - This silently merges, for example, `VCC24V` into a rail through U1.
  - Make them `passive` in the embedded copy (and in the library), or check the netlist for unexpected net names.

## Writing items

- **Quotes:** escape `"` in every property value (`esc()` does this). One unescaped `"` in a Description makes KiCad drop **everything after it in the file**.
  - The file still "loads", with half the parts missing.
  - Always check the netlist component count after an edit.
- **Labels** are connected only at their anchor point, which must coincide with a wire end or a pin end.
  - Justify by angle: 0 → `left bottom`, 180 → `right bottom`, 90 → `left bottom`, 270 → `right bottom`.
  - Text runs away from the anchor: right, left, up, down.
  - Put the label on the **free end** of a stub so its text runs away from the part.
- **Wires:** one item per straight segment.
  - To put a T on an existing wire, **split the wire** at the point (or end a new wire exactly on it) **and add a junction**.
  - A wire end in the middle of another wire without a junction does not connect. ERC reports it as an unconnected wire endpoint.
- **Junctions:** at every T. Never at a plain corner. KiCad joins a wire end or pin that lands on a wire even without a dot, so ERC and the netlist stay clean while the sheet reads as unconnected. Watch for: a pull-up dropping onto a line, a part with bridged pin pairs (tactile switch 1/2 and 3/4) wired through one pin to the next, and a power symbol and PWR_FLAG stacked on a wire end. The linter reports `junction-missing` (WARN), `junction-stray` and `wire-zero` (zero-length wires that scripts leave behind; delete them).
- **Pins leave along their axis:** never place a part so its pin end lands on a wire running across the pin (a vertical C on a horizontal rail). Leave 1.27 mm and draw the stub along the pin direction. The linter reports it as `pin-axis`.
- **Never pin to pin:** a power symbol, label, test point or other part never sits directly on a pin. `Sheet.gnd()` / `Sheet.supply()` take the *pin* coordinate and add the 1.27 mm wire themselves (`stub=STUB`). For other parts, draw the wire. The linter reports violations as `pin-stub`.
- **Deleting a part:** also delete its wires, labels, junctions and no-connects, then re-run ERC. Dangling wires and stray labels are what get left behind.
- **Moving a part:** `Sheet.move()` keeps visible fields at their offset and makes hidden fields follow the origin.
- **Rotated symbols:**
  - The displayed angle of a field is field-angle + symbol rotation.
  - For a part at rot 90/270, give the field `ang=90` to keep the text horizontal.
  - Always check the render.
- **Diode orientation:** at rot 90 the cathode is at the bottom (the lower y); at rot 270 the cathode is at the top. Verify with the netlist (`D.1` = K for `Device:D*`).
- **Text with newlines:** in the file, a newline inside text is written as the two characters `\n`. `text()`/`text_box()` convert real newlines.
- **Insert position:** new items go before `(sheet_instances` / `(embedded_fonts`. `Sheet.insert()` handles this.

## After every edit (do not skip)

1. `scripts/verify.sh <project> <baseline erc.rpt>`:
   - ERC delta: no new `unconnected_wire_endpoint`, `wire_dangling`, `multiple_net_names`, `pin_not_connected` or `endpoint_off_grid`;
   - netlist loads, with the component count as expected;
   - lint.
2. **Netlist assertions:** grep the exported netlist for the nets you meant to create.
   - Example: `SLOT_POS_0` must have 2 nodes (`J1.b10`, `R115.1`). A label that misses its wire shows up as a 1-node net.
3. **Look at it:** `scripts/render.py <project> --sheet "<Sheet name>" --crop x1,y1,x2,y2`, then read the PNG. Check for overlapping text, fields on bodies, labels running into parts, items outside boxes, and ground symbols pointing the right way.
   - Lint finds some of these. The render finds the rest.
4. Iterate until clean, then report: what changed, ERC before → after, what is left and why.

## Libraries

- **Missing part:**
  1. Try KiCad stock first.
  2. Otherwise run `easyeda2kicad --lcsc_id=Cxxxx --full` into a scratch folder.
  3. Clean the symbol (2.54 grid pins; inputs left, outputs right; power top, GND bottom; hidden EP pin passive and stacked).
  4. Add it to the matching `<Org>_<Category>.kicad_sym` of your own symbol library, with Footprint, Datasheet, Description, MANUFACTURER_PART_NUMBER and LCSC filled in.
- **Footprints:**
  - Prefer the KiCad stock footprint when it is the same package.
  - Custom footprints go to the matching `<Org>_<Category>.pretty` of your own footprint library, based on a stock footprint where possible (e.g. `R_2512_6332Metric_Kelvin`).
- **Never commit** library or project changes unless the user asks.

## Rebalancing a page

- `Sheet.shift_region(x1, y1, x2, y2, dx, dy, skip=())` moves everything anchored inside the rectangle by a multiple of the 1.27 mm grid: parts with their fields, labels, texts, junctions, no-connects, boxes and sheet symbols. Wire points inside move; points outside stay.
- Move boxes, not parts. Pick regions that hold a whole box, and shift in an order that never drops one box onto another box's old area before that box has moved.
- To grow a box instead, `skip` its rectangle and title, shift the contents, then rewrite the rectangle's `start`/`end`.
- After any shift, confirm the netlist is identical (same node sets per net) and render the page.

## Labels

- Use `label_stub(name, x, y, side)` from the connection point: it draws a wire long enough to underline the whole name (about 1.27 mm per character, on the grid) and puts the label at the wire's free end with the text pointing back toward the connection.
- Angles: label at the left end of a wire = 0; right end = 180; top end of a vertical wire = 270 (text runs down); bottom end = 90 (text runs up).
- A wire end with nothing on it is a dangling end in ERC, so the label always goes on the **free** end, never at the connection with the wire sticking out past it.

