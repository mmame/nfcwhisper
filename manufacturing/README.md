# Manufacturing files

- `RFIdSniffer_BOM.csv`: current BOM (UTF-8) generated from the EasyEDA schematic (AG10KL144 version, 44 lines, 125 parts).
- The Gerber zip in this folder is **stale**: it comes from the old unrouted placement and must not be ordered. Re-create it after
  *Update PCB*, placement and routing.
- U10 (AMS1117-2.5, C347221) supplies VCCA, the analog supply of the FPGA PLLs (2.375..2.625 V per the AGM datasheet, Table 3-2).
