# Manufacturing files

Exported from EasyEDA Pro (layout of 2026-11-15 with the switched antenna capacitor, EasyEDA DRC clean). **Nothing was ordered or assembled; check everything before ordering.**

| File | Content |
|---|---|
| `NFCwhisper_Gerber.zip` | Gerber export of EasyEDA (4 copper layers `GTL`, `G1`, `G2`, `GBL`, silkscreen, solder mask, paste, outline, drills `PTH`/`NPTH`/via, flying probe file). The DRC does not rebuild pours: rebuild them (Shift+B) and save before exporting again |
| `NFCwhisper_BOM.csv` | BOM (UTF-8, comma separated) from the EasyEDA export, 44 positions, 147 designators; the JLCPCB class and the footprint names come from the part properties |
| `NFCwhisper_CPL.csv` | placement file in the JLCPCB format (Designator, Mid X, Mid Y, Layer, Rotation) for the 147 parts of the BOM, from the EasyEDA export |
| `DesignRules_NFCwhisper_4L.json` | exported design rules (4 layers, vias >= 0.3 mm) |

Not placed (not in BOM and CPL): `AE1` (the PCB coil, copper only), `R22` (damping resistor across the antenna, do not place), `C58` (optional compensation capacitor at the gain stage, do not place), `C44` (trim capacitor on the antenna, not fitted: the antenna is tuned by `C43` 6.8 pF and the switched capacitor `C76`, see `docs/card-emulation.md`).
New since the first export: the switched tuning capacitor (`C76`, `Q3`, `Q4`, `R55`, `R56`, `R57`), `C74`/`C75` (these two were missing in the placement file of the first export), `C43` is 6.8 pF; the load modulator parts were moved in the layout.
Extended parts (JLCPCB charges a fee per extended part number, to be checked at the order), 16 positions: C43/C76 6.8pF (C1576); C48 3.3pF (C1565); D1 SRV05-4 (C7420376); D3/D4/D5/D6/D7/D8 BAT54WS (C5251553); F1 JK-nSMD050-30 (C720075); U2 AMS1117-1.2 (C347218); U3 RP2040 (C2040); U4 W25Q16JVSSIQ (C131025); U5 AG10KL144 (C133763); U6 MS9280 (C1509021); U7 COS2353SR (C2685365); U8 LMV7219M5X/NOPB (C283912); U9 74HC4052M/TR (C507179); U10 AMS1117-2.5 (C347221); USB1 TYPE-C 16PIN 2MD(073) (C2765186); Y1 13.56MHz (C295517).

Open points before an order: JLCPCB assembly of the AGM AG10KL144 (C133763 / C9900008472) and of the Extended parts is not clarified, the dielectric values of the stack-up were not reviewed, the pours must be rebuilt before exporting
(the DRC does not do it), analog values are first guesses (see `docs/design-notes.md`), U10 (AMS1117-2.5, C347221) supplies VCCA of the FPGA PLLs (2.375..2.625 V per the AGM datasheet, Table 3-2).
