# Bitstreams (AGM AG10KL144, gateware version 6, 3251 of 10960 LUTs)

| File | Size | Use |
|---|---|---|
| `top_sniffer_slave.rbf` | 335064 bytes | passive serial configuration by the RP2040 at power-up (`firmware/app/fpga_config.c`, embedded by `rbf2c.py`); bit-reversed copy of the `.bin` (`generate_binary -slave ... -reverse`) |
| `top_sniffer.bin` | 335064 bytes | raw bitstream of Supra (`bitgen normal`) |
| `top_sniffer_sram.prg` | 1987522 bytes | Supra programmer script (`bitgen sram`) for loading the SRAM over JTAG on the bench (volatile); not tried on hardware |

**The bitstream must not be compressed.** The AG10K guide (item 14) states that the AG10K does not support compressed bitstreams in PS mode. Supra writes a compressed bitstream by default
(for a minimal test design 36357 bytes, for this design 106793 bytes, both depend on the design); with `set_global_assignment -name ON_CHIP_BITSTREAM_DECOMPRESSION OFF`
(file `gateware/supra/top_sniffer.asf`, copied by `run_supra.sh`) the size is fixed at 335064 bytes. The files before 2026-11-15 (106793 bytes) were compressed and would not have configured the chip in PS mode.
Place and route (gateware version 6, with protocol detector and dual mode): 3251 of 10960 LUTs (29 %), 1666 registers, Fmax 42 to 43 MHz at the 13.57 MHz constraint, 106 to 108 MHz in the 81.4 MHz domain (the router result varies from run to run).
