# Manufacturing files

Exported from EasyEDA Pro on 2026-12-03 (Gerbers, BOM, placement; EasyEDA DRC clean, 0 errors, 2026-12-03; 667 vias). Layout changes since the first export: switched antenna capacitor, gain select lines to the FPGA through R58 / R59, low-pass C9 / C10 / R11, lowest gain step R25 4.7 k || C77 47 pF. **This export (with the changes of 2026-12-03) was not ordered yet; check everything before ordering.**

| File | Content |
|---|---|
| `NFCwhisper_Gerber.zip` | Gerber export of EasyEDA (4 copper layers `GTL`, `G1`, `G2`, `GBL`, silkscreen, solder mask, paste, outline, drills `PTH`/`NPTH`/via, flying probe file). The DRC does not rebuild pours: rebuild them (Shift+B) and save before exporting again |
| `BOM_Board1_PCB1_2026-12-03.xlsx` | BOM as exported by EasyEDA (JLCPCB format: Quantity, Comment, Designator, Footprint, Value, manufacturer part, LCSC part), 47 positions, 153 designators |
| `PickAndPlace_PCB1_2026_12_03.xlsx` | placement file as exported by EasyEDA (Designator, Mid X/Y, Layer, Rotation, ...), 157 parts: the 153 of the BOM plus the 4 not placed parts below (no LCSC part in the BOM, so JLCPCB does not place them) |
| `DesignRules_NFCwhisper_4L.json` | exported design rules (4 layers, vias >= 0.3 mm) |

Not placed (not in the BOM): `AE1` (the PCB coil, copper only), `R22` (damping resistor across the antenna, do not place), `C58` (optional compensation capacitor at the gain stage, do not place), `C44` (trim capacitor on the antenna, not fitted: the antenna is tuned by `C43` 6.8 pF and the switched capacitor `C76`, see `docs/card-emulation.md`). Note: the files of this export still contain `C43`; the prototype was tested without it on 2026-12-05 (slightly better sniffing, emulation unchanged), so `C43` is to be removed (DNP) in the next export.
GND via stitching: a grid of 2.54 mm x 2.54 mm (100 mil), 0.3 mm drill, is part of the 667 vias of this export (312 of the vias have a neighbour at exactly 2.54 mm in the drill file); there is no copper and no GND via inside the area of the PCB coil (the stitching starts at x = 88 mm, the coil pads are at x = 80 and 83 mm).
Latest change (2026-12-03): `R25` 0 ohm -> 4.7 k (C25900) with the new `C77` 47 pF (C1567) in parallel: the lowest gain step is x1.47 and no longer oscillates (`docs/agc.md`); R25 / R26 moved slightly.
New since the export of 2026-11-16: `C9` 22 pF, `C10` 47 pF, `R11` 1 k (low-pass), `C62` changed from 22 pF to 220 pF (C1530).
New since the export of 2026-11-15: `R58` / `R59` (1 k, `GAIN_A_F` / `GAIN_B_F` to FPGA pins 49 / 50, see `gateware/README.md`); the placement of all other parts did not change.
New since the first export: the switched tuning capacitor (`C76`, `Q3`, `Q4`, `R55`, `R56`, `R57`), `C74`/`C75` (these two were missing in the placement file of the first export), `C43` is 6.8 pF; the load modulator parts were moved in the layout.
Extended parts (JLCPCB charges a fee per extended part number, to be checked at the order), 16 positions: C43/C76 6.8pF (C1576); C48 3.3pF (C1565); D1 SRV05-4 (C7420376); D3/D4/D5/D6/D7/D8 BAT54WS (C5251553); F1 JK-nSMD050-30 (C720075); U2 AMS1117-1.2 (C347218); U3 RP2040 (C2040); U4 W25Q16JVSSIQ (C131025); U5 AG10KL144 (C133763); U6 MS9280 (C1509021); U7 COS2353SR (C2685365); U8 LMV7219M5X/NOPB (C283912); U9 74HC4052M/TR (C507179); U10 AMS1117-2.5 (C347221); USB1 TYPE-C 16PIN 2MD(073) (C2765186); Y1 13.56MHz (C295517).

Checked before this export (2026-12-03): stack-up, JLCPCB part classes, netlist (PCB updated from the schematic). Notes for a new export: the pours must be rebuilt before exporting
(the DRC does not do it); U10 (AMS1117-2.5, C347221) supplies VCCA of the FPGA PLLs (2.375..2.625 V per the AGM datasheet, Table 3-2).
