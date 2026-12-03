# EDA scripts (build record of the board design)

All scripts were used against a running EasyEDA Pro with the "Run API Gateway" extension (bridge on port 49620).
They are kept as a record; paths and document UUIDs are specific to the original project.

* **Do not re-run `spec4.js`, `spec5.js`, `spec6.js` on the finished pages** (they delete and re-create parts; page 4 carries manual additions R53, C58, R54 and the nets `VMID_BUF`, `+3V3A`; the routed PCB depends on the part identities).
* `layout/` - `eng.js` is the schematic layout helper; `specN.js` describe one page each (positions, links, net names).
  Concatenate `eng.js + specN.js + "return await run(spec);"` and POST it to `/execute`.
* `placement/` - `place.py <dir-with-pgeo.json> <seed> <iterations>` writes `place_out_<seed>.json`;
  `apply_placement.js` moves the PCB components accordingly (replace `__P__` with the JSON).
* `coil/` - `coil.py` (inductance model), `gen_coil.py` (geometry), `coil2.json` (result).
* `pcb/`, `schematic_blocks/` - earlier one-off build scripts.
* `make_block_diagram.py` - block diagram for the docs.

The host tool of the finished device is in `tools/nfcwhisper/`.
