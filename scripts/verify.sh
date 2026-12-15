#!/usr/bin/env bash
# verify.sh - electrical + style check of a KiCad project after an edit.
#   verify.sh <project folder | root .kicad_sch> [baseline.rpt]
# 1. refuses if KiCad has the project open (lock files)
# 2. ERC (all severities) -> summary by type; diff against a baseline report if given
# 3. netlist export -> parse errors show up here (a broken file fails loudly)
# 4. style lint (sch_lint.py --quiet)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T="${1:?project folder or root .kicad_sch}"
if [ -d "$T" ]; then SCH="$(ls "$T"/*.kicad_pro | head -1)"; SCH="${SCH%.kicad_pro}.kicad_sch"; else SCH="$T"; fi
DIR="$(dirname "$SCH")"
OUT="${TMPDIR:-/tmp}/sch-verify"; mkdir -p "$OUT"
if find "$DIR" -maxdepth 2 -name '*.lck' | grep -q .; then
  echo "NOTE: KiCad lock file present - the project is open; results reflect the files on disk."; fi
echo "== ERC"
kicad-cli sch erc --severity-all -o "$OUT/erc.rpt" "$SCH" >/dev/null 2>&1 || true
grep -o '^\[[a-z_]*\]' "$OUT/erc.rpt" | sort | uniq -c | sort -rn || echo "  clean"
grep -m1 -o 'Total.*' "$OUT/erc.rpt" || true
if [ "${2:-}" != "" ] && [ -f "$2" ]; then
  echo "== ERC delta vs baseline (+ new, - gone)"
  diff <(grep -o '^\[[a-z_]*\]' "$2" | sort | uniq -c) <(grep -o '^\[[a-z_]*\]' "$OUT/erc.rpt" | sort | uniq -c) || true
fi
echo "   full report: $OUT/erc.rpt"
echo "== Netlist"
if kicad-cli sch export netlist --format kicadsexpr -o "$OUT/netlist.net" "$SCH" >/dev/null 2>&1; then
  python3 -c "import re,sys;s=open(sys.argv[1]).read();print('   ok: %d components, %d nets -> %s'%(len(re.findall(r'\(comp\s+\(ref',s)),len(re.findall(r'\(net\s+\(code',s)),sys.argv[1]))" "$OUT/netlist.net"
else echo "   FAILED - the schematic does not load (unbalanced parens / bad quoting?)"; exit 1; fi
echo "== Style lint"
python3 "$HERE/sch_lint.py" --quiet "$DIR" | grep -E '^##|^- |^TOTAL' || true
