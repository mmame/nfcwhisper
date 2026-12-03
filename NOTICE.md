# Notice and credits

## Proxmark3

This project builds on the work of the **Proxmark3** project and thanks its authors:

* **Jonathan Westhues**, who created the Proxmark3 hardware and firmware,
* the Proxmark3 developers and contributors over the years (among many others Gerhard de Koning Gans,
  Roel Verdult and the Proxmark community),
* the maintainers of the **RfidResearchGroup / Iceman** fork, whose sources were the reference for
  the analysis described in `docs/firmware-plan.md` and `docs/gateware-spec.md`.

What was taken from Proxmark3, as far as the author knows: the overall architecture of the passive
ISO 14443 analysis path (antenna, envelope detector, op-amp stage, ADC, FPGA pre-processing, ARM
decoding), the idea of a 847.5 kHz subcarrier correlation for type B, and typical component
values and time constants of the analogue front end (named as such in `docs/`). The HDL, the
firmware and the circuit of this repository are written independently for a different hardware
platform (AGM AG10KL144, RP2040, MS9280). Where Proxmark3 source code is ported or adapted in the
future, the original copyright notices are kept in the respective files and the file header names the
Proxmark3 origin.

The Proxmark3 sources are published under the GNU General Public License. This repository's software
is therefore licensed under **GPL-3.0-or-later** (see `LICENSE` and `LICENSES/`), so that it is
compatible with them. Note: individual upstream files carry their own header (version 2 or later,
or version 3 or later); check the header of a file before copying it.

The Proxmark3 name and trademarks belong to their owners. This is an independent project.

## Other credits

* ISO/IEC 14443-2/-3/-4 describe the radio and protocol layers implemented here.
* AGM Micro (FPGA family AG10K, datasheets and the community AgmPill/MegaPill boards documented by xjtuecho),
  Raspberry Pi (RP2040, Pico SDK) and the other part makers named in `manufacturing/BOM_Board1_PCB1_2026-12-03.xlsx`
  (data sheets used as references only).
* The schematic and the PCB were made with EasyEDA Pro; the parts come from the LCSC/JLCPCB library.
