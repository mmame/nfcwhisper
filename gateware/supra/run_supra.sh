#!/bin/sh
# Synthesis (Yosys inside Supra) + place and route + bitstream for the AGM AG10KL144, command line, without the Supra GUI.
# Usage: SUPRA=<supra dir> sh run_supra.sh <work dir>      (Supra unpacked, no spaces in paths)
# Needs: ../rtl/*.v, pll1.v + pll1.ip (generate_pll pll1 -pll_type PLLV -input_freq 13.56 -output_freqs {{81.36}} -fb_mode EXT_FEEDBACK -output_phases {{0}} -output_duties {{50}}; PLLV for the AG10KL144, PLLVE for the AGRV2K, the PLL and PLLVE types crash af.exe on the AG10KL144), top_sniffer.ve (pin file: "port PIN_n"), top_sniffer.sdc. Reproduces what Supra's Migrate/Compile steps do in Native mode.
set -e
S=${SUPRA:-$HOME/tools/supra}     # default: Supra unpacked in tools/supra under the home folder
HERE=$(cd "$(dirname "$0")" && pwd)
W=${1:-./work}; mkdir -p "$W"; cd "$W"
cp "$S/etc/af_map.tcl" .
R="$HERE/../rtl"
"$S/bin/af_map.bat" -TQd -L map.log -c af_map.tcl -- "@set DESIGN top_sniffer" \
   "$R/iq_corr.v" "$R/tag_a_det.v" "$R/reader_a_det.v" "$R/reader_b_edge.v" "$R/tag_b_demod.v" "$R/agc_mon.v" "$R/proto_detect.v" "$R/stream_mux.v" "$R/event_pack.v" "$R/fifo16.v" "$R/spi_slave.v" "$R/emu_rx.v" "$R/emu_tx.v" "$R/emu_core.v" "$R/sample_cap.v" "$R/fl_sampler.v" "$R/top_sniffer.v" "$HERE/pll1.v" > map.out 2>&1
cp "$HERE/top_sniffer.ve" "$HERE/top_sniffer.sdc" "$HERE/pll1.ip" "$HERE/top_sniffer.asf" .
sed -e 's/__is_inline__/0/g; s/__is_compatible_device__/0/g; s#__project_dir__#.#g; s/__timing_derate__/1.0/g; s/__device_type__/AG10KL144/; s/__design_name__/top_sniffer/; s/__top_module__/top_sniffer/; s/__ip_files__/pll1.ip/; s/__sdc_file__/top_sniffer.sdc/; s/__ve_file__/top_sniffer.ve/; s/__atf_file__//; s/__original_vex__//; s/__original_qsf__//; s/__original_pin__//' "$S/etc/af_run.tcl" > af_run.tcl
"$S/bin/af_cmd.bat" -B --batch --mode NATIVE > pnr.out 2>&1 || { echo "place and route FAILED, see $W/pnr.out"; grep -n "^Error" pnr.out | head; exit 1; }
grep -E "Total +LUTs|Total +Registers|Fmax" pnr.out
ls *.bin 2>/dev/null
