"""The OT-715 startup picture, stored as vertical packed LCD pixels."""

from PIL import Image

# The first bitmap of the startup animation in the BF51G resource image.
STARTUP_PICTURE = 0x120062


def capture_preview(firmware):
    if firmware.stat().st_size != 0x600000:
        return None
    width, height = 100, 150
    page_stride = width * 2
    extent = ((height + 7) // 8) * page_stride
    with firmware.open('rb') as stream:
        stream.seek(STARTUP_PICTURE - 1)
        header = stream.read(3)
        pixels = stream.read(extent)
    if header != bytes((1, width, height)) or len(pixels) != extent:
        return None
    samples = bytearray()
    for y in range(height):
        page, row = divmod(y, 8)
        byte_in_column = 1 - row // 4
        shift = 6 - 2 * (row % 4)
        samples.extend(255 - 85 * ((pixels[page * page_stride + x * 2 + byte_in_column] >> shift) & 3)
                       for x in range(width))
    return Image.frombytes('L', (width, height), bytes(samples)), 'ot715-blue'
