# Tools

Tools to use the NFCwhisper:

* `nfcwhisper/` - host tool: Python package and command line for the binary USB protocol (sniffing with APDU decoding, PCAP export for Wireshark,
  card emulation, firmware update). See `nfcwhisper/README.md` and `docs/usb-protocol.md`.

## Where to run what

`nfcwhisper/` is the project folder (with `pyproject.toml`, `README.md`, `tests/`); `nfcwhisper/nfcwhisper/` inside it is the Python package
(what `import nfcwhisper` loads). The doubled name is the usual Python layout. All commands start in the **outer** folder `tools/nfcwhisper/`;
you never need to go into the inner one.

Install once (then the command `nfcwhisper` works from any folder):

    cd tools/nfcwhisper
    pip install .            # or: pip install -e .  (development: code changes take effect without reinstalling)
    nfcwhisper info
    nfcwhisper sniff --apdu  # tap the card; stops by itself once the card has been removed

Without installing (only from the outer folder, elsewhere Python reports "No module named nfcwhisper"):

    cd tools/nfcwhisper
    python -m nfcwhisper sniff --apdu

Tests:

    cd tools/nfcwhisper
    python -m unittest discover -s tests

The scripts that built the schematic and the PCB (EasyEDA) are in `hardware/eda-scripts/`.
