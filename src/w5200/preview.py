"""Decode the LG W5200's built-in Mountains wallpaper (Горы)."""

from PIL import Image

from .loader import Firmware

# Thumb 0x011C51E0 indexes a 128x80 wallpaper bank with a 0xA00 stride.
# Its PC-relative pointer at payload offset 0x1C551C identifies the bank.
BANK_POINTER = 0x1C551C
BANK_ADDRESS = 0x0131432C
MOUNTAINS_INDEX = 3


def capture_preview(firmware):
    rom = Firmware(firmware)
    if rom.data[BANK_POINTER:BANK_POINTER + 4] != BANK_ADDRESS.to_bytes(4, 'little'):
        return None
    width, height = 128, 80
    extent = width * height // 4
    start = BANK_ADDRESS - rom.base + MOUNTAINS_INDEX * extent
    pixels = rom.data[start:start + extent]
    if len(pixels) != extent:
        return None
    # Each byte encodes four vertical pixels, from the least significant pair.
    samples = bytes(255 - 85 * ((pixels[y // 4 * width + x] >> (2 * (y % 4))) & 3)
                    for y in range(height) for x in range(width))
    return Image.frombytes('L', (width, height), samples), 'lg-blue'
