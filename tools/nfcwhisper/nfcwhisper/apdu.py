"""APDU decoding: splits a command APDU into CLA INS P1 P2 Lc data Le (ISO/IEC 7816-4, short and extended length) and names the command, the status word and well known applications.
Tables from ISO/IEC 7816-4, EMV, the NXP DESFire native command set (wrapped, CLA 0x90) and the NFC Forum type 4 tag specification. Names are best effort: the same INS can mean different
things in other applications; the output marks what it is sure about (ISO / EMV / DESFire wrapped)."""
from dataclasses import dataclass
from typing import Optional

# ISO/IEC 7816-4 instruction codes (CLA 00..0F, 80..8F, ...)
ISO_INS = {
    0x04: "DEACTIVATE FILE", 0x0C: "ERASE RECORD(S)", 0x0E: "ERASE BINARY", 0x0F: "ERASE BINARY", 0x10: "PERFORM SCQL OPERATION", 0x12: "PERFORM TRANSACTION OPERATION",
    0x14: "PERFORM USER OPERATION", 0x20: "VERIFY", 0x21: "VERIFY", 0x22: "MANAGE SECURITY ENVIRONMENT", 0x24: "CHANGE REFERENCE DATA", 0x26: "DISABLE VERIFICATION REQUIREMENT",
    0x28: "ENABLE VERIFICATION REQUIREMENT", 0x2A: "PERFORM SECURITY OPERATION", 0x2C: "RESET RETRY COUNTER", 0x44: "ACTIVATE FILE", 0x46: "GENERATE ASYMMETRIC KEY PAIR",
    0x70: "MANAGE CHANNEL", 0x82: "EXTERNAL / MUTUAL AUTHENTICATE", 0x84: "GET CHALLENGE", 0x86: "GENERAL AUTHENTICATE", 0x87: "GENERAL AUTHENTICATE", 0x88: "INTERNAL AUTHENTICATE",
    0xA0: "SEARCH BINARY", 0xA1: "SEARCH BINARY", 0xA2: "SEARCH RECORD", 0xA4: "SELECT", 0xB0: "READ BINARY", 0xB1: "READ BINARY", 0xB2: "READ RECORD(S)", 0xB3: "READ RECORD(S)",
    0xC0: "GET RESPONSE", 0xC2: "ENVELOPE", 0xC3: "ENVELOPE", 0xCA: "GET DATA", 0xCB: "GET DATA", 0xD0: "WRITE BINARY", 0xD1: "WRITE BINARY", 0xD2: "WRITE RECORD", 0xD6: "UPDATE BINARY",
    0xD7: "UPDATE BINARY", 0xDA: "PUT DATA", 0xDB: "PUT DATA", 0xDC: "UPDATE RECORD", 0xDD: "UPDATE RECORD", 0xE0: "CREATE FILE", 0xE2: "APPEND RECORD", 0xE4: "DELETE FILE",
    0xE6: "TERMINATE DF", 0xE8: "TERMINATE EF", 0xFE: "TERMINATE CARD USAGE",
}
# EMV (CLA 80 / 84 and the ISO commands above), only the ones that differ from ISO
EMV_INS = {0xA8: "GET PROCESSING OPTIONS", 0xAE: "GENERATE APPLICATION CRYPTOGRAM", 0x1E: "APPLICATION BLOCK", 0x18: "APPLICATION UNBLOCK", 0x16: "CARD BLOCK", 0x24: "PIN CHANGE / UNBLOCK",
           0xCA: "GET DATA", 0xB2: "READ RECORD", 0x82: "EXTERNAL AUTHENTICATE", 0x88: "INTERNAL AUTHENTICATE", 0x84: "GET CHALLENGE", 0x20: "VERIFY"}
# NXP DESFire native commands wrapped in ISO 7816 APDUs (CLA 90)
DESFIRE_INS = {
    0x0A: "Authenticate (legacy DES)", 0x1A: "AuthenticateISO", 0xAA: "AuthenticateAES", 0x71: "AuthenticateEV2First", 0x77: "AuthenticateEV2NonFirst", 0xC4: "ChangeKey",
    0x45: "GetKeySettings", 0x54: "ChangeKeySettings", 0x64: "GetKeyVersion", 0xCA: "CreateApplication", 0xDA: "DeleteApplication", 0x6A: "GetApplicationIDs", 0x6E: "GetDFNames",
    0x5A: "SelectApplication", 0xFC: "FormatPICC", 0x60: "GetVersion", 0x51: "GetCardUID", 0x6F: "GetFileIDs", 0xF5: "GetFileSettings", 0x5F: "ChangeFileSettings",
    0xCD: "CreateStdDataFile", 0xCB: "CreateBackupDataFile", 0xCC: "CreateValueFile", 0xC1: "CreateLinearRecordFile", 0xC0: "CreateCyclicRecordFile", 0xDF: "DeleteFile",
    0xBD: "ReadData", 0x3D: "WriteData", 0x6C: "GetValue", 0x0C: "Credit", 0xDC: "Debit", 0x1C: "LimitedCredit", 0xBB: "ReadRecords", 0x3B: "WriteRecord", 0xEB: "ClearRecordFile",
    0xC7: "CommitTransaction", 0xA7: "AbortTransaction", 0xAF: "AdditionalFrame", 0x5C: "SetConfiguration", 0x47: "GetFreeMemory",
}

AIDS = {
    "A0000000031010": "Visa credit / debit", "A0000000032010": "Visa Electron", "A0000000033010": "Visa Interlink", "A0000000038010": "Visa Plus",
    "A0000000041010": "Mastercard credit / debit", "A0000000042203": "Mastercard US Maestro", "A0000000043060": "Maestro", "A0000000046000": "Cirrus",
    "A000000025": "American Express", "A0000000250000": "American Express", "A0000001523010": "Discover / Diners Club", "A0000001524010": "Discover",
    "A0000000651010": "JCB", "A000000333010101": "UnionPay debit", "A000000333010102": "UnionPay credit", "A00000042201": "V PAY", "A0000001544442": "Banrisul",
    "A00000015153504341534800": "GlobalPlatform", "A000000151000000": "GlobalPlatform card manager", "A0000000620001": "Java Card",
    "D2760000850101": "NFC Forum type 4 tag (NDEF tag application)", "D2760000850100": "NFC Forum type 4 tag (version 1)", "D276000085": "NFC Forum",
    "A00000039600000000": "DESFire / Mifare Classic emulation", "F0010203040506": "Android HCE test AID", "A0000002471001": "ICAO eMRTD (passport)",
    "A0000002472001": "ICAO eMRTD LDS2", "A0000000308000": "PIV", "A000000308000010000100": "PIV application",
}
AID_TEXT = {
    "325041592E5359532E4444463031": "PPSE (2PAY.SYS.DDF01, contactless payment directory)",
    "315041592E5359532E4444463031": "PSE (1PAY.SYS.DDF01, contact payment directory)",
}
NFC_FILES = {"E103": "capability container (CC)", "E104": "NDEF file", "3F00": "master file (MF)", "2F00": "EF.DIR", "2F01": "EF.ATR"}

SW_EXACT = {
    0x9000: "OK", 0x6200: "no information (warning)", 0x6281: "part of returned data may be corrupted", 0x6282: "end of file reached before Le bytes", 0x6283: "selected file invalidated",
    0x6284: "FCI not formatted", 0x6300: "verification failed", 0x6400: "execution error (state unchanged)", 0x6500: "memory failure", 0x6700: "wrong length",
    0x6800: "function in CLA not supported", 0x6881: "logical channel not supported", 0x6882: "secure messaging not supported", 0x6900: "command not allowed",
    0x6981: "command incompatible with file structure", 0x6982: "security status not satisfied", 0x6983: "authentication method blocked", 0x6984: "referenced data invalidated",
    0x6985: "conditions of use not satisfied", 0x6986: "command not allowed (no current EF)", 0x6987: "expected secure messaging data objects missing", 0x6988: "secure messaging data objects incorrect",
    0x6A00: "no information (wrong parameters)", 0x6A80: "incorrect data in the command", 0x6A81: "function not supported / card locked", 0x6A82: "file or application not found",
    0x6A83: "record not found", 0x6A84: "not enough memory space in the file", 0x6A85: "Lc inconsistent with TLV structure", 0x6A86: "incorrect P1 P2", 0x6A87: "Lc inconsistent with P1 P2",
    0x6A88: "referenced data not found", 0x6A89: "file already exists", 0x6A8A: "DF name already exists", 0x6B00: "wrong parameters P1 P2", 0x6D00: "INS not supported", 0x6E00: "CLA not supported",
    0x6F00: "no precise diagnosis", 0x9100: "OK (DESFire)", 0x91AF: "additional frame follows (DESFire)",
}
DESFIRE_SW = {0x0C: "no changes", 0x0E: "out of EEPROM", 0x1C: "illegal command code", 0x1E: "integrity error", 0x40: "no such key", 0x7E: "length error", 0x9D: "permission denied",
              0x9E: "parameter error", 0xA0: "application not found", 0xA1: "application integrity error", 0xAE: "authentication error", 0xAF: "additional frame", 0xBE: "boundary error",
              0xC1: "PICC integrity error", 0xCA: "command aborted", 0xCD: "PICC disabled", 0xCE: "count error", 0xDE: "duplicate error", 0xEE: "EEPROM error", 0xF0: "file not found", 0xF1: "file integrity error"}


def status_word_text(sw1: int, sw2: int) -> str:
    sw = (sw1 << 8) | sw2
    if sw in SW_EXACT:
        return SW_EXACT[sw]
    if sw1 == 0x61:
        return "%d more bytes available (GET RESPONSE)" % (sw2 or 256)
    if sw1 == 0x6C:
        return "wrong Le, correct Le = %d" % (sw2 or 256)
    if sw1 == 0x63 and (sw2 & 0xF0) == 0xC0:
        return "verification failed, %d tries left" % (sw2 & 0x0F)
    if sw1 == 0x62:
        return "warning, state of non-volatile memory unchanged"
    if sw1 == 0x63:
        return "warning, state of non-volatile memory changed"
    if sw1 == 0x64:
        return "execution error, state unchanged"
    if sw1 == 0x65:
        return "execution error, state changed"
    if sw1 == 0x68:
        return "function in CLA not supported"
    if sw1 == 0x69:
        return "command not allowed"
    if sw1 == 0x6A:
        return "wrong parameters"
    if sw1 == 0x91 and sw2 in DESFIRE_SW:
        return "%s (DESFire)" % DESFIRE_SW[sw2]
    if sw1 == 0x90:
        return "OK (proprietary %02X)" % sw2
    return "unknown status"


@dataclass
class CommandApdu:
    cla: int
    ins: int
    p1: int
    p2: int
    data: bytes
    le: Optional[int]
    case: str            # '1', '2', '3', '4', '2E', '3E', '4E' or '?' if the length does not fit any case
    raw: bytes

    @property
    def name(self) -> str:
        return command_name(self)


def parse_command(a: bytes) -> CommandApdu:
    """Splits a command APDU. A length that fits no case is returned as case '?' with the bytes after the header as data."""
    if len(a) < 4:
        return CommandApdu(a[0] if a else 0, a[1] if len(a) > 1 else 0, 0, 0, a[2:], None, "?", a)
    cla, ins, p1, p2 = a[:4]
    rest = a[4:]
    n = len(rest)
    if n == 0:
        return CommandApdu(cla, ins, p1, p2, b"", None, "1", a)
    if n == 1:
        return CommandApdu(cla, ins, p1, p2, b"", rest[0] or 256, "2", a)
    if rest[0] != 0:
        lc = rest[0]
        if n == 1 + lc:
            return CommandApdu(cla, ins, p1, p2, rest[1:], None, "3", a)
        if n == 2 + lc:
            return CommandApdu(cla, ins, p1, p2, rest[1:1 + lc], rest[1 + lc] or 256, "4", a)
    elif n >= 3:
        lc = (rest[1] << 8) | rest[2]
        if n == 3:
            return CommandApdu(cla, ins, p1, p2, b"", lc or 65536, "2E", a)
        if lc and n == 3 + lc:
            return CommandApdu(cla, ins, p1, p2, rest[3:], None, "3E", a)
        if lc and n == 5 + lc:
            le = (rest[3 + lc] << 8) | rest[4 + lc]
            return CommandApdu(cla, ins, p1, p2, rest[3:3 + lc], le or 65536, "4E", a)
    return CommandApdu(cla, ins, p1, p2, rest, None, "?", a)


def command_name(c: CommandApdu) -> str:
    if c.cla == 0x90 and c.ins in DESFIRE_INS:
        return DESFIRE_INS[c.ins] + " (DESFire wrapped)"
    if (c.cla & 0xF0) in (0x80, 0x90) and c.ins in EMV_INS and c.cla in (0x80, 0x84):
        return EMV_INS[c.ins] + " (EMV)"
    if c.ins in ISO_INS:
        return ISO_INS[c.ins]
    return "INS %02X" % c.ins


def _aid_name(aid: bytes) -> str:
    h = aid.hex().upper()
    if h in AID_TEXT:
        return AID_TEXT[h]
    if h in AIDS:
        return AIDS[h]
    for k in sorted(AIDS, key=len, reverse=True):          # an AID may be longer than the registered RID / PIX prefix
        if h.startswith(k) and len(k) >= 10:
            return AIDS[k]
    return ""


def describe_command(c: CommandApdu) -> str:
    """One line: command name, the important parameters, the data."""
    s = c.name
    p = ""
    if c.ins == 0xA4:
        modes = {0x00: "by file ID (MF, DF or EF)", 0x01: "child DF", 0x02: "EF under the current DF", 0x03: "parent DF", 0x04: "by DF name (AID)", 0x08: "path from the MF", 0x09: "path from the current DF"}
        p = " " + modes.get(c.p1, "P1=%02X" % c.p1)
        if c.data:
            if c.p1 == 0x04:
                nm = _aid_name(c.data)
                try:
                    txt = c.data.decode("ascii")
                    if not txt.isprintable():
                        txt = ""
                except UnicodeDecodeError:
                    txt = ""
                p += " AID %s%s" % (c.data.hex().upper(), (" = " + nm) if nm else ((" ('%s')" % txt) if txt else ""))
            else:
                nm = NFC_FILES.get(c.data.hex().upper(), "")
                p += " %s%s" % (c.data.hex().upper(), (" = " + nm) if nm else "")
        fcp = {0x00: "return FCI", 0x04: "return FCP", 0x08: "return FMD", 0x0C: "no response data"}.get(c.p2 & 0x0C)
        if fcp:
            p += ", " + fcp
    elif c.ins in (0xB0, 0xB1) and c.case in ("2", "2E") and not c.p1 & 0x80:
        p = " offset %d" % (((c.p1 & 0x7F) << 8) | c.p2)
    elif c.ins in (0xB0, 0xB1) and c.p1 & 0x80:
        p = " short EF %d offset %d" % (c.p1 & 0x1F, c.p2)
    elif c.ins in (0xD6, 0xD0, 0xD7, 0xD1) and not c.p1 & 0x80:
        p = " offset %d" % (((c.p1 & 0x7F) << 8) | c.p2)
    elif c.ins == 0xB2:
        p = " record %d, %s" % (c.p1, "SFI %d" % (c.p2 >> 3) if c.p2 >> 3 else "current EF") if c.cla in (0x00, 0x80) else ""
    elif c.ins == 0xCA and c.cla in (0x00, 0x80):
        p = " tag %02X%02X" % (c.p1, c.p2)
    elif c.ins == 0x20:
        p = " reference %02X" % c.p2
    parts = [s + p]
    if c.data and not (c.ins == 0xA4 and c.p1 == 0x04):
        parts.append("data %s" % c.data.hex(" ").upper() if len(c.data) <= 32 else "data (%d bytes) %s ..." % (len(c.data), c.data[:32].hex(" ").upper()))
    if c.le is not None:
        parts.append("Le=%d" % c.le)
    if c.case == "?":
        parts.append("(length does not fit an ISO 7816-4 case)")
    return ", ".join(parts)


def describe_response(cmd: Optional[CommandApdu], rapdu: bytes) -> str:
    if len(rapdu) < 2:
        return "R-APDU too short: %s" % rapdu.hex(" ").upper()
    sw1, sw2 = rapdu[-2], rapdu[-1]
    data = rapdu[:-2]
    t = "SW=%02X%02X %s" % (sw1, sw2, status_word_text(sw1, sw2))
    if data:
        t = "%d bytes data %s, %s" % (len(data), data.hex(" ").upper() if len(data) <= 32 else data[:32].hex(" ").upper() + " ...", t)
    return t
