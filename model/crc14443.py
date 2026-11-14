"""CRC_A and CRC_B of ISO/IEC 14443-3 (bitwise reference)."""


def crc_a(data):
    crc = 0x6363
    for b in data:
        b ^= crc & 0xFF
        b = (b ^ (b << 4)) & 0xFF
        crc = ((crc >> 8) ^ (b << 8) ^ (b << 3) ^ (b >> 4)) & 0xFFFF
    return crc


def crc_b(data):
    crc = 0xFFFF
    for b in data:
        b ^= crc & 0xFF
        b = (b ^ (b << 4)) & 0xFF
        crc = ((crc >> 8) ^ (b << 8) ^ (b << 3) ^ (b >> 4)) & 0xFFFF
    return (~crc) & 0xFFFF


def append_a(data): c = crc_a(data); return list(data) + [c & 0xFF, c >> 8]
def append_b(data): c = crc_b(data); return list(data) + [c & 0xFF, c >> 8]


if __name__ == "__main__":
    # well known examples: CRC_A(50 00) = 57 CD (HLTA), CRC_B(05 00 00) = 71 FF (REQB, AFI 0, no extension, 1 slot)
    print("%04x %04x" % (crc_a([0x50, 0x00]), crc_b([0x05, 0x00, 0x00])))
