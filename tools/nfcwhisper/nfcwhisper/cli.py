"""Command line tool: nfcwhisper ports | info | status | sniff | decode | emulate | reg"""
import argparse
import json
import sys
import time

from . import protocol as P
from .device import Device, DeviceError, find_ports
from .pcap import PcapWriter
from .iso14443 import Analyzer, Exchange, Note


def _hex(s: str) -> bytes:
    try:
        return bytes.fromhex(s.replace(" ", "").replace(":", ""))
    except ValueError:
        raise argparse.ArgumentTypeError("not a hex string: %r" % s)


def _open(args) -> Device:
    d = Device.open(args.port)
    d.info()
    return d


def cmd_ports(args):
    ports = find_ports()
    for p in ports:
        print(p)
    if not ports:
        print("no NFCwhisper found")
    return 0 if ports else 1


def cmd_info(args):
    with _open(args) as d:
        i = d.info_cache
        print("protocol %d, firmware %d.%d, FPGA id 0x%02x gateware version %d, board id %s" % (i.protocol_version, i.firmware_version[0], i.firmware_version[1], i.fpga_id, i.fpga_version, i.board_id))
        print("features:", ", ".join(i.feature_names))
        for ev in d.events_q:
            if isinstance(ev, P.Text):
                print("device:", ev.text)
    return 0


def cmd_status(args):
    with _open(args) as d:
        s = d.status()
        print("state %s, mode %d, flags 0x%x, gain index %d (%s), FIFO %d, overflows %d, frames %d" % (("idle", "sniffing", "emulating")[s.state], s.mode, s.flags, s.gain, "auto" if s.agc else "fixed", s.fifo_level, s.overflows, s.frames))
        print("protocol detection flags 0x%02x, type A evidence %d, type B evidence %d, gain lines seen by the FPGA %d, clip %d, RSSI %d" % (s.protocol_flags, s.a_evidence, s.b_evidence, s.gain_lines, s.clip, s.rssi))
    return 0


def cmd_sniff(args):
    pcap = PcapWriter(args.pcap) if args.pcap else None
    out = open(args.jsonl, "w") if args.jsonl else None
    an = Analyzer() if (args.annotate or args.apdu or args.jsonl) else None
    n = 0
    try:
        with _open(args) as d:
            d.start(args.mode, args.gain, os2=args.os2 or args.os3, os3=args.os3, detune=args.detune)
            print("sniffing, mode %s; Ctrl+C to stop" % args.mode, file=sys.stderr)
            try:
                for ev in d.events(args.duration):
                    if isinstance(ev, P.FrameEvent):
                        n += 1
                        items = an.feed(ev) if an else []
                        note = next((i for i in items if isinstance(i, Note)), None)
                        exchanges = [i for i in items if isinstance(i, Exchange)]
                        if args.apdu:
                            for ex in exchanges:
                                print(ex)
                        else:
                            print(note if (args.annotate and note) else ev)
                        if pcap:
                            pcap.frame(ev)
                        if out:
                            rec = {"t": ev.t, "time_us": ev.time_us, "dir": "R" if ev.reader else "T", "type": "B" if ev.type_b else "A", "flags": ev.flags, "nbits": ev.nbits, "data": ev.data.hex()}
                            if note:
                                rec["layer"], rec["note"] = note.layer, note.text
                            out.write(json.dumps(rec) + "\n")
                            for ex in exchanges:
                                out.write(json.dumps(dict(ex.to_dict(), kind="apdu")) + "\n")
                    elif isinstance(ev, P.Overflow):
                        print("!! FIFO overflow #%d: frames were lost" % ev.count, file=sys.stderr)
                    elif isinstance(ev, P.GainEvent):
                        print("-- gain index %d (agc %s, rssi %d)" % (ev.gain, "on" if ev.agc else "off", ev.rssi), file=sys.stderr)
                    elif isinstance(ev, P.Text):
                        print("device:", ev.text, file=sys.stderr)
            except KeyboardInterrupt:
                pass
            d.stop()
    finally:
        if pcap:
            pcap.close()
        if out:
            out.close()
    print("%d frames" % n, file=sys.stderr)
    return 0


def cmd_decode(args):
    """Annotates a JSON lines file written by `sniff --jsonl` (or any file with the same fields): frames and APDUs."""
    an = Analyzer()
    nf = ne = 0
    with open(args.file) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r.get("kind") == "apdu" or "data" not in r:
                continue
            ev = P.FrameEvent(r["t"], r["dir"] == "R", r["type"] == "B", r["flags"], r["nbits"], bytes.fromhex(r["data"]))
            nf += 1
            for it in an.feed(ev):
                if isinstance(it, Note):
                    if not args.apdu:
                        print(it)
                else:
                    ne += 1
                    if args.apdu:
                        print(it)
    print("%d frames, %d APDU exchanges" % (nf, ne), file=sys.stderr)
    return 0


def cmd_emulate(args):
    uid = args.uid
    resp = args.response
    with _open(args) as d:
        d.emu_start(uid, args.atqa, args.sak)
        print("emulating UID %s, waiting for a reader (Ctrl+C to stop); every C-APDU is answered with %s" % (uid.hex(), resp.hex()), file=sys.stderr)
        try:
            for ev in d.events(args.duration):
                if isinstance(ev, P.EmuApdu):
                    print("C-APDU", ev.apdu.hex(" "))
                    d.emu_respond(resp)
                    print("R-APDU", resp.hex(" "))
                elif isinstance(ev, P.EmuState):
                    print("--", ev.name)
                elif isinstance(ev, P.Text):
                    print("device:", ev.text, file=sys.stderr)
        except KeyboardInterrupt:
            pass
        d.emu_stop()
    return 0


def cmd_reg(args):
    with _open(args) as d:
        if args.value is None:
            print("0x%02x" % d.reg_read(args.address))
        else:
            d.reg_write(args.address, args.value)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="nfcwhisper", description="NFCwhisper host tool (ISO 14443 sniffer and card emulator)")
    ap.add_argument("--port", help="serial port (default: search for the NFCwhisper by its USB ID)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ports", help="list NFCwhisper devices").set_defaults(fn=cmd_ports)
    sub.add_parser("info", help="protocol, firmware and FPGA versions").set_defaults(fn=cmd_info)
    sub.add_parser("status", help="state of the device").set_defaults(fn=cmd_status)
    sn = sub.add_parser("sniff", help="listen to a reader and a card, print the frames, optionally write PCAP / JSON lines")
    sn.add_argument("--mode", choices=sorted(P.MODES), default="a", help="a, b, dual (both at the same time), auto (dual with automatic choice of the tag side)")
    sn.add_argument("--gain", default="auto", help="auto or an index 0..3 (x2, x1, x4.3, x11)")
    sn.add_argument("--os2", action="store_true", help="ADC at 27.12 MS/s, two samples averaged")
    sn.add_argument("--os3", action="store_true", help="experimental: ADC at 40.68 MS/s, three samples averaged (above the datasheet maximum)")
    sn.add_argument("--detune", action="store_true", help="connect the switched tuning capacitor")
    sn.add_argument("--duration", type=float, help="seconds (default: until Ctrl+C)")
    sn.add_argument("--pcap", help="write a PCAP file for Wireshark (ISO 14443 link type)")
    sn.add_argument("--jsonl", help="write one JSON object per frame (with the annotation) and per APDU exchange")
    sn.add_argument("--annotate", action="store_true", help="explain every frame (ISO 14443-3 / -4: REQA, ATQA, SELECT, RATS, ISO-DEP blocks, ...)")
    sn.add_argument("--apdu", action="store_true", help="print only the complete APDU exchanges (reassembled from the ISO-DEP blocks, commands and status words named)")
    sn.set_defaults(fn=cmd_sniff)
    dc = sub.add_parser("decode", help="annotate a recorded JSON lines file (sniff --jsonl)")
    dc.add_argument("file")
    dc.add_argument("--apdu", action="store_true", help="print only the APDU exchanges")
    dc.set_defaults(fn=cmd_decode)
    em = sub.add_parser("emulate", help="emulate a type A card (ISO-DEP); a simple responder answers every C-APDU")
    em.add_argument("uid", type=_hex, help="UID, 4 or 7 bytes in hex")
    em.add_argument("--atqa", type=lambda s: int(s, 16), default=0, help="ATQA as sent on the air, low byte first (hex, default: by UID length)")
    em.add_argument("--sak", type=lambda s: int(s, 16), default=0x20, help="SAK (hex, default 20)")
    em.add_argument("--response", type=_hex, default=bytes.fromhex("9000"), help="R-APDU for every command (hex, default 9000)")
    em.add_argument("--duration", type=float, help="seconds (default: until Ctrl+C)")
    em.set_defaults(fn=cmd_emulate)
    rg = sub.add_parser("reg", help="read or write an FPGA register (debug)")
    rg.add_argument("address", type=lambda s: int(s, 0))
    rg.add_argument("value", type=lambda s: int(s, 0), nargs="?")
    rg.set_defaults(fn=cmd_reg)
    args = ap.parse_args(argv)
    if args.cmd == "sniff" and args.os3 and not args.os2:
        args.os2 = True
    try:
        return args.fn(args)
    except DeviceError as e:
        print("error:", e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
