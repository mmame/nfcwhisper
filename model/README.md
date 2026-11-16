# Python reference model

Behavioural model of the signal chain (synthetic ISO 14443 envelope -> peak detector -> AC coupling -> gain around VMID -> 10-bit ADC)
and of the Proxmark3-style type-A detector, used to choose thresholds/gain and to generate vectors for the Verilog test benches.

* `rfsim.py` - own generator (modified Miller with 100 % ASK pauses, OOK 847.5 kHz subcarrier replies) and analog/ADC model.
* `pm3_a_ref.py` - Python port of the structure of the Proxmark3 type-A sniffer detector (comparison only, derived from a GPL-3.0 source,
  licensing route open).
* `run_a_test.py [m]` - smoke test, prints the tick match for gains 1/2/4.3/11 (`m` = tag modulation depth, default 0.03).

* `iq_a.py` - own tag detector: I/Q correlation with the 847.5 kHz subcarrier over 16 samples, threshold = idle mean + 6 sigma
  (calibrated on the first 240 idle samples).
* `sweep_a.py` - sweep of modulation depth x gain, PM3-style vs. I/Q detector.
* `tagb.py`, `run_b_test.py` - type B tag path: BPSK generator (with sample-clock offset in ppm) and an I/Q demodulator per ETU with
  fixed or decision-directed reference phase; prints BER.
* `readerb.py`, `run_b_reader.py` - type B reader path: NRZ-L 10 % ASK generator (shaped edges) and an edge-based detector with
  automatic threshold; prints ETU errors over depth, gain and noise.
* `tagb2.py`, `run_b_tag2.py`, `gen_vectors_bt.py`, `gen_vectors_bm.py` - ISO-like type B tag frame generator (SOF 10+2 etu, bytes with start/stop, EOF) and the integer
  model of the gateware demodulator `tag_b_demod` (burst reference, SOF search, per-ETU decisions, `hold` input); vector generators for the Verilog testbenches.
* `directrf.py`, `directrf_seeds.py` - comparison of three receive chains at RF level behind the same type B tag decoder: diode peak detector (present hardware idea),
  direct sampling (N bit ADC at 19.7 MHz, jitter, digital I/Q mixing) and a 1-bit comparator with white dither (best case). Same RF signal for all (carrier, load modulation, band-limited noise).
* `directrf_cheap.py` - the cheap direct-sampling chain (fs = 18.08 MS/s, fs/4 mixer, integer I/Q) against the detector chain.
* `directrf_os.py` - oversampling study for a 10 bit ADC (fs 18 to 35 MS/s, analytic carrier, FIR or integrate-and-dump, float or square-wave mixer).
* `tagb_track.py`, `run_track.py` - fixed reference vs. decision-directed tracking vs. differential detection for sample-clock offsets (the gateware uses the differential variant).

Run with `python run_a_test.py 0.03` from this folder (NumPy required). Not done yet: tag-side ETU/SOF synchronisation (the BPSK test assumes known alignment), a combined A+B stream test, plots.

* `proto_detect_model.py` - cycle-exact model of `gateware/rtl/proto_detect.v` (type A pause and type B start of frame evidence, state) and the vector generator of `gateware/sim/tb_proto_detect.v`.
* `gen_vectors_mix.py` - a type A session followed by a type B session through one modelled chain (consistent idle baselines) and the expected type B edge words of the B session (`readerb_hw` on the B part); vectors of `tb_top_dual.v -DDUAL_MIX`.
* `coil_loading.py` - three coupled series resonant loops (reader antenna, this board, an ISO card): how much the board loads and detunes a reader field and what it does to a card behind it, for several tank tunings (assumed component values, relative results only; see `docs/card-emulation.md`, "Loading of the reader field").
* `os2x_test.py` - does 2 x 13.56 MS/s with averaging of pairs help the MS9280 (detector chain, ADC noise 0.7 LSB vs. 2.9 LSB from the datasheet SNR, analog noise held for both samples)? Type A tag tick match and type B tag BER over modulation depth; result in `docs/firmware-plan.md` 8.9.
