# Routing rules (PCB, 4 layers, JLCPCB)

Status: routed, EasyEDA DRC clean (2026-12-03). The rules below were written before routing (2026-11-14) and were used for it.

## Stack-up and layer use

4 layers, 1.6 mm, FR-4, 1 oz outer / 0.5 oz inner (JLCPCB standard 4-layer, prepreg 7628, impedance control not ordered).

| Layer | Use |
|---|---|
| L1 (top) | signals, mainly **horizontal**, GND pour in the free areas |
| L2 (Inner1) | **+3V3 plane**, local islands for +1V2_F, +2V5, +1V1 where needed |
| L3 (Inner2) | **solid GND**, no signals at all |
| L4 (bottom) | signals, mainly **vertical**, GND pour in the free areas |

GND pins and +3V3 pins connect by a via to L3 / L2; they need no routing. Stitch the L1/L4 GND pours to L3 with vias.
**Coil zone** (x < 3465 mil, y 79..2047 mil): no copper pour, no vias, no tracks on any layer except the coil itself
(see "Manual steps").

## JLCPCB limits used (jlcpcb.com/capabilities/pcb-capabilities, read 2026-11-14, multilayer column)

| Item | JLCPCB | Used here |
|---|---|---|
| Track / space, 1 oz | 0.09 / 0.09 mm (3.5 mil) | min 0.127 mm, default 0.2 mm (rule preset: min 0.127, spacing 0.152) |
| Via hole / diameter | 0.15 / 0.25 mm; **extra cost** for hole 0.1/0.15 mm and for hole 0.2/0.25 mm with diameter < 0.45 mm | **hole >= 0.3 mm, diameter >= 0.5 mm**, default 0.3 / 0.6 mm |
| Via hole to track | 0.2 mm | 0.25 mm |
| PTH annular ring | >= 0.15 mm (0.20 mm recommended) | 0.2 mm |
| SMD pad to pad | 0.15 mm | 0.152 mm |
| Copper to board edge | >= 0.2 mm | 0.3 mm |
| Solder mask bridge | 0.10 mm (green) | keep the 0.5 mm LQFP-144 pads as designed |

The active rule preset in EasyEDA is "JLCPCB Capability (Two Layers Board)": its via limits (hole 0.3 / outer 0.5 mm, default 0.305 / 0.61) already
match the wish "via hole not below 0.3 mm". The API refuses to write rule configurations (returns false), so the per-class widths below
are set by hand.

## Net classes (created in the PCB by `hardware/eda-scripts/layout/routing_setup.js`)

| Class | Nets | Track | Notes |
|---|---|---|---|
| POWER | +3V3, +1V2, +1V2_F, +1V1, +2V5, VBUS, VBUS_RAW, F1_OUT | 0.4 mm (min 0.25) | via to the planes at every IC pin; capacitor pad -> pin as short as possible |
| ANALOG_SENSITIVE | ANT_P, FIELD_IN, FIELD_CMP, DET_A, DET_OUT, OPA_INP, OPA_INN, OPA_OUT, VMID, VMID_D, ADC_AIN, ADC_VREF, ADC_REFTF, ADC_REFBF | 0.2 mm, spacing >= 0.25 mm | short, no vias if possible, no digital track next to or crossing it, GND (L3) directly below, route on L1 |
| ANALOG_SLOW | RSSI, GAIN_X0..3, GAIN_A, GAIN_B | 0.2 mm | uncritical |
| USB | USB_DP, USB_DM, RP_DP, RP_DM | pair: 0.25 mm / spacing 0.152 mm (about 90 ohm on the 7628 prepreg, estimate, check in the JLCPCB impedance calculator if it matters) | full speed 12 Mbit/s: keep both nets equal length (now within 2 mm), together, no stubs |
| ADC_BUS | ADC_D0..9, ADC_OTR, ADC_CLK | 0.15 mm | stay on L4 / L1 away from the ADC analog pins (U6 pins 18..27 face the coil side) |
| FPGA_SPI | FPGA_SCK, FPGA_CS, FPGA_MOSI, FPGA_MISO, FPGA_IRQ | 0.15 mm | 8 MHz, no special care |
| CLOCKS | CLK_13M56, OSC_OUT, FIELD_CLK, XIN, XOUT, XTAL_B | 0.15 mm | FIELD_CLK: leave U8 downwards (y > 1300), never along DET_A / DET_OUT / OPA_INP; crystal nets short with GND around |
| FPGA_CONFIG | FPGA_DCLK, FPGA_DATA0, FPGA_NCONFIG, FPGA_NSTATUS, FPGA_CONF_DONE | 0.15 mm | 10 MHz |

Differential pairs: `USB_D` (USB_DP / USB_DM) and `USB_D_RP` (RP_DP / RP_DM).

## Routing habits (owner's rules of thumb)

* **Each GND pad gets a via** (to the L3 GND plane), placed right next to the pad.
* **Each +3V3 supply pad gets a via** (to the L2 plane). Other rails (+1V2_F, +2V5, +1V1) use short wide tracks to their local island.
* **Long traces:** a preferred direction per signal layer, L1 horizontal and L4 vertical. At a direction change a via is placed and the
  track continues on the other signal layer.
* **Do not apply the direction rule** to fast, differential or sensitive signals (USB pair, ANALOG_SENSITIVE, CLOCKS, ADC_BUS), unless it does
  no harm: keep these short, direct and on one layer where possible.
* **Supply routes are generous:** wide tracks (POWER class 0.4 mm and more) and either larger vias (for example 0.4 mm hole / 0.8 mm pad)
  or several vias in parallel.

## Manual steps in EasyEDA (the API could not do these)

1. Done 2026-11-14: `manufacturing/DesignRules_NFCwhisper_4L.json` imported (Design > Design Rules > Import); it holds the rule items `analog`, `digital`, `power`, via hole >= 0.3 mm. The items are assigned to the net classes (ANALOG_SENSITIVE: Track and Safe Spacing `analog`; ANALOG_SLOW: Track `analog`; POWER: Track `power`; ADC_BUS, FPGA_SPI, CLOCKS, FPGA_CONFIG: Track `digital`; USB: default / differential pair rule).
2. Region rule on all layers for the coil zone: draw a rectangle (x 70..3440 mil, y 60..2066 mil) as "Constraint region" with no components, vias,
   tracks, fills and copper pour, including the inner layers.
3. Layer manager: inner layers 1 and 2 as signal layers with copper pour (L2 +3V3, L3 GND), because power islands are needed.
4. Order options (JLCPCB): 4 layers, 1.6 mm, stack-up JLC04161H-7628 (standard), via 0.3 mm hole option, no impedance control.

## Order of work

1. Route ANT_P / detector / op-amp / ADC input first (analog chain), then the ADC bus, the FPGA SPI, the USB pair, the clocks.
2. Then the power islands on L2, the GND pours on L1 / L4, the via stitching.
3. DRC with the JLCPCB preset, 3D check, Gerber export, new BOM / CPL.
