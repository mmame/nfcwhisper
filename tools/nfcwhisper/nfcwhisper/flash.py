"""Firmware update without the BOOTSEL button: the BOOTSEL command (or, if the firmware does not answer, the 1200 baud touch of the Pico SDK) reboots the RP2040 into its
ROM bootloader, the UF2 file is copied to the RPI-RP2 drive, the device restarts with the new firmware. Also contains a small .bin -> .uf2 converter (the SDK build here has no picotool)."""
import os
import struct
import sys
import time
from typing import Callable, Optional

from .device import Device, DeviceError, find_ports

BOOT_LABEL = "RPI-RP2"
FLASH_BASE = 0x10000000
RP2040_FAMILY = 0xE48BFF56          # the ROM bootloader silently ignores blocks of another family (checked against `picotool uf2 convert`)
_MAGIC0, _MAGIC1, _MAGIC_END = 0x0A324655, 0x9E5D5157, 0x0AB16F30


def bin_to_uf2(data: bytes, base: int = FLASH_BASE, family: int = RP2040_FAMILY) -> bytes:
    """Wraps a raw flash image (what `objcopy -O binary` writes, linked at `base`) into UF2 blocks of 256 bytes."""
    chunks = [data[i:i + 256] for i in range(0, len(data), 256)]
    out = bytearray()
    for n, c in enumerate(chunks):
        out += struct.pack("<IIIIIIII", _MAGIC0, _MAGIC1, 0x00002000, base + 256 * n, 256, n, len(chunks), family)
        out += c.ljust(476, b"\x00") + struct.pack("<I", _MAGIC_END)
    return bytes(out)


def uf2_check(uf2: bytes) -> int:
    """Number of blocks if `uf2` is a well formed UF2 file for the RP2040, else ValueError."""
    if len(uf2) == 0 or len(uf2) % 512:
        raise ValueError("not a UF2 file (size is not a multiple of 512)")
    for i in range(0, len(uf2), 512):
        m0, m1, flags, _addr, _size, _no, _total, fam = struct.unpack_from("<IIIIIIII", uf2, i)
        if (m0, m1) != (_MAGIC0, _MAGIC1) or struct.unpack_from("<I", uf2, i + 508)[0] != _MAGIC_END:
            raise ValueError("bad UF2 magic in block %d" % (i // 512))
        if (flags & 0x2000) and fam != RP2040_FAMILY:
            raise ValueError("UF2 family 0x%08X is not the RP2040" % fam)
    return len(uf2) // 512


def find_boot_drive() -> Optional[str]:
    """Root of the mounted RPI-RP2 volume, or None."""
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        mask = k.GetLogicalDrives()
        for i in range(26):
            if mask & (1 << i):
                root = "%s:\\" % chr(65 + i)
                label = ctypes.create_unicode_buffer(261)
                if k.GetVolumeInformationW(root, label, 261, None, None, None, None, 0) and label.value == BOOT_LABEL:
                    return root
        return None
    for base in ("/Volumes", "/media", "/run/media", "/mnt"):
        if not os.path.isdir(base):
            continue
        for p in [os.path.join(base, BOOT_LABEL)] + [os.path.join(base, u, BOOT_LABEL) for u in os.listdir(base)]:
            if os.path.isfile(os.path.join(p, "INFO_UF2.TXT")):
                return p
    return None


def _wait(cond: Callable[[], object], timeout: float, step: float = 0.1):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        r = cond()
        if r:
            return r
        time.sleep(step)
    return None


def touch_1200(port: str):
    """The Pico SDK reboots into the bootloader when the host sets the CDC baud rate to 1200 (handled in the USB interrupt, so it works even while the main loop is busy)."""
    import serial
    s = serial.Serial(port, 1200)
    time.sleep(0.1)
    s.close()


def enter_bootloader(port: Optional[str] = None, timeout: float = 15.0, log=print) -> str:
    """Puts the device into the bootloader and returns the drive root. Already in the bootloader: returns at once."""
    d = find_boot_drive()
    if d:
        return d
    ports = [port] if port else find_ports()
    if not ports:
        raise DeviceError("neither an NFCwhisper nor an %s drive found (is it connected? does it run other firmware?)" % BOOT_LABEL)
    try:
        dev = Device.open(ports[0])
        try:
            dev.bootsel()
            log("BOOTSEL command acknowledged")
        finally:
            dev.close()
    except DeviceError as e:
        log("BOOTSEL command failed (%s), trying the 1200 baud touch" % e)
        touch_1200(ports[0])
    d = _wait(find_boot_drive, timeout)
    if not d:
        raise DeviceError("no %s drive after %.0f s" % (BOOT_LABEL, timeout))
    return d


def flash(image: str, port: Optional[str] = None, log=print, boot_timeout: float = 15.0, run_timeout: float = 15.0) -> bool:
    """Loads a .uf2 (or a raw .bin linked at 0x10000000) into the RP2040 and waits until the new firmware shows up as an NFCwhisper port. Returns True if it did."""
    with open(image, "rb") as f:
        raw = f.read()
    uf2 = raw if image.lower().endswith(".uf2") else bin_to_uf2(raw)
    log("image: %s, %d UF2 blocks" % (image, uf2_check(uf2)))
    drive = enter_bootloader(port, boot_timeout, log)
    log("bootloader at %s" % drive)
    try:
        with open(os.path.join(drive, "firmware.uf2"), "wb") as f:
            f.write(uf2)
    except OSError as e:                             # the bootloader reboots itself after the last block, so the volume may vanish while the file is being closed
        if find_boot_drive():
            raise DeviceError("writing to %s failed: %s" % (drive, e))
    log("written, waiting for the bootloader to reboot")
    if not _wait(lambda: not find_boot_drive(), boot_timeout):
        raise DeviceError("the bootloader at %s did not restart after the copy: it did not accept the image (family id, address range?)" % drive)
    ports = _wait(lambda: find_ports(), run_timeout)
    if ports:
        log("device back on %s" % ", ".join(ports))
        return True
    log("no NFCwhisper port after %.0f s (the image may not be an NFCwhisper firmware)" % run_timeout)
    return False
