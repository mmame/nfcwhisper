# Tools

All scripts were used against a running EasyEDA Pro with the "Run API Gateway" extension (bridge on port 49620).
They are kept as a record; paths and document UUIDs are specific to the original project.

* `layout/` - `eng.js` is the schematic layout helper; `specN.js` describe one page each (positions, links, net names).
  Concatenate `eng.js + specN.js + "return await run(spec);"` and POST it to `/execute`.
* `placement/` - `place.py <dir-with-pgeo.json> <seed> <iterations>` writes `place_out_<seed>.json`;
  `apply_placement.js` moves the PCB components accordingly (replace `__P__` with the JSON).
* `coil/` - `coil.py` (inductance model), `gen_coil.py` (geometry), `coil2.json` (result).
* `pcb/`, `schematic_blocks/` - earlier one-off build scripts.
