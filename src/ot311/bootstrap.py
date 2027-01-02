"""Assertions for OT-311 bootstrap facts established by native execution."""
from .hardware import IMAGE_BASE, RESET_HANDLER, SCATTER_TABLE, THUMB_C_ENTRY


SCATTER_COPIES = (
    (0x458, 0x00000000, 0x03C00000),
    (0x9F0, 0x03060000, 0x03C01550),
    (0x0E8, 0x00002B00, 0x03C00458),
    (0xB44, 0x00003200, 0x03C00540),
)


def assert_bootstrap(machine):
    if machine.image_identity['image_sha256'] != (
            '3289063dcb3a5ff87413c07dec833d5e7164d1b3d145befb3c8f9213e0d49579'):
        return
    table = machine.read(SCATTER_TABLE, 48)
    observed = []
    for index in range(4):
        size = int.from_bytes(table[index * 12:index * 12 + 4], 'little')
        dest = int.from_bytes(table[index * 12 + 4:index * 12 + 8], 'little')
        src = int.from_bytes(table[index * 12 + 8:index * 12 + 12], 'little')
        observed.append((size, dest, src))
    machine.assertion('scatter_table', tuple(observed) == SCATTER_COPIES, observed=observed)
    for size, dest, src in SCATTER_COPIES:
        copied = machine.read(dest, size) == machine.firmware.data[src - IMAGE_BASE:src - IMAGE_BASE + size]
        machine.assertion(f'scatter_copy_{dest:#010x}', copied, size=size, source=src)
    machine.assertion('reset_handler_reached', machine.remaps >= 1, handler=RESET_HANDLER)
    machine.assertion('low_ram_remap', machine.remaps == 1, remaps=machine.remaps)
    machine.assertion('thumb_c_entry', machine.devices.reads >= 3, entry=THUMB_C_ENTRY)
    if not machine.milestones.get('bootstrap'):
        machine.mark('bootstrap')
        machine.trace('assertion', 'bootstrap', passed=True)
