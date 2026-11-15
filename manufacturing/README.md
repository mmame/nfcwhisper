# Manufacturing files

Exported from EasyEDA Pro on 2026-11-15 (PCB with a clean EasyEDA DRC). **Nothing was ordered or assembled; check everything before ordering.**

| File | Content |
|---|---|
| `RFIdSniffer_Gerber.zip` | Gerber export of EasyEDA (4 copper layers `GTL`, `G1`, `G2`, `GBL`, silkscreen, solder mask, paste, outline, drills `PTH`/`NPTH`/via, flying probe file). The DRC does not rebuild pours: rebuild them (Shift+B) and save before exporting again |
| `RFIdSniffer_BOM.csv` | BOM (UTF-8) in the form of the EasyEDA export, 43 positions, 140 designators |
| `RFIdSniffer_CPL.csv` | placement file in the JLCPCB format (Designator, Mid X, Mid Y, Layer, Rotation) for the parts of the BOM, from the EasyEDA export |
| `DesignRules_RFIdSniffer_4L.json` | exported design rules (4 layers, vias >= 0.3 mm) |

Not placed (not in BOM and CPL): `AE1` (the PCB coil, copper only), `R22` (damping resistor across the antenna, do not place), `C58` (optional compensation capacitor at the gain stage, do not place).
In the PCB file `AE1` still carries the BOM flag "yes" until the next *Update PCB from schematic*; the BOM and CPL in this folder already leave it out.

Open points before an order: JLCPCB assembly of the AGM AG10KL144 (C133763 / C9900008472) and of the Extended parts is not clarified, the dielectric values of the stack-up were not reviewed, the pours must be rebuilt before exporting
(the DRC does not do it), analog values are first guesses (see `docs/design-notes.md`), U10 (AMS1117-2.5, C347221) supplies VCCA of the FPGA PLLs (2.375..2.625 V per the AGM datasheet, Table 3-2).
