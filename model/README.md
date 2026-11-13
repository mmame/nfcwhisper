# Python reference model

Behavioural model of the signal chain (synthetic ISO 14443 envelope -> peak detector -> AC coupling -> gain around VMID -> 10-bit ADC)
and of the Proxmark3-style type-A detector, used to choose thresholds/gain and to generate vectors for the Verilog test benches.

* `rfsim.py` - own generator (modified Miller with 100 % ASK pauses, OOK 847.5 kHz subcarrier replies) and analog/ADC model.
* `pm3_a_ref.py` - Python port of the structure of the Proxmark3 type-A sniffer detector (comparison only, derived from a GPL-3.0 source,
  licensing route open).
* `run_a_test.py [m]` - smoke test, prints the tick match for gains 1/2/4.3/11 (`m` = tag modulation depth, default 0.03).

Run with `python run_a_test.py 0.03` from this folder (NumPy required). Not done yet: type B (10 % ASK, BPSK), I/Q correlator variant,
oscillator offset, noise sweeps, plots.
