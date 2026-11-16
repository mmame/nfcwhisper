# Bitstreams (AGM AG10KL144, gateware version 10, 3645 of 10960 LUTs)

| File | Size | Use |
|---|---|---|
| `top_sniffer_slave.rbf` | 335064 bytes | passive serial configuration by the RP2040 at power-up (`firmware/app/fpga_config.c`, embedded by `rbf2c.py`); bit-reversed copy of the `.bin` (`generate_binary -slave ... -reverse`) |
| `top_sniffer.bin` | 335064 bytes | raw bitstream of Supra (`bitgen normal`) |
| `top_sniffer_sram.prg` | 1987522 bytes | Supra programmer script (`bitgen sram`) for loading the SRAM over JTAG on the bench (volatile); not tried on hardware |

**The bitstream must not be compressed.** The AG10K guide (item 14) states that the AG10K does not support compressed bitstreams in PS mode. Supra writes a compressed bitstream by default
(for a minimal test design 36357 bytes, for this design 106793 bytes, both depend on the design); with `set_global_assignment -name ON_CHIP_BITSTREAM_DECOMPRESSION OFF`
(file `gateware/supra/top_sniffer.asf`, copied by `run_supra.sh`) the size is fixed at 335064 bytes. The files before 2026-11-15 (106793 bytes) were compressed and would not have configured the chip in PS mode.
Place and route (gateware version 8, with protocol detector, dual mode, automatic tag side and the detune pin): 3412 of 10960 LUTs (31 %), 1717 registers, Fmax 41 to 45 MHz at the 13.57 MHz constraint, 102 to 106 MHz in the 81.4 MHz domain (the router result varies from run to run; version 7 had one run with only 87 MHz in the fast domain, 7 % above the constraint: keep an eye on it when the design grows).

Version 10 (ctrl bit 7 = ADC oversampling x2, register 14 bit 0 = x3 experimental, register 15 = gain select lines on pins 49 / 50): 3645 of 10960 LUTs (33 %), 1766 registers, Fmax 39 to 43 MHz at the 13.57 MHz constraint, 93 to 99 MHz in the 81.4 MHz domain (two place-and-route passes; the x3 scaling by 683/2048 costs about 260 LUTs).
