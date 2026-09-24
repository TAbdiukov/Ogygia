"""Explicit virtual NOR query identity for the supported OT compatibility board.

The original probe selects this command personality; these are not recovered
chip IDs or OTP bytes. Native identification and downstream checks still run.
"""
from types import MappingProxyType

from phoneemu.errors import Trap


VIRTUAL_IDENTITY = b'OT715EMU00000001'
QUERY_WORDS = MappingProxyType({
    0: 0x20, 2: 0xA0,
    **{0x10A + offset: int.from_bytes(VIRTUAL_IDENTITY[offset:offset + 2], 'big')
       for offset in range(0, len(VIRTUAL_IDENTITY), 2)},
})


def configure_virtual_identity(machine):
    # FactoryResourceFallback has already verified the exact external image.
    # Strict mode and standalone NOR instances receive no identity defaults.
    flash = machine.flash
    if (machine.factory_fallback is None or flash.base != 0x03A00000 or
            flash.size != 0x600000 or flash.query_words or flash.state != 'ARRAY' or
            flash.pending is not None):
        raise Trap('OT715 virtual flash identity requires the guarded fresh board configuration')
    flash.query_words.update(QUERY_WORDS)
    metadata = dict(enabled=True, identity=VIRTUAL_IDENTITY.decode('ascii'),
                    query_manufacturer=0x20, query_device=0xA0,
                    confidence='PROVISIONAL virtual command personality and opaque identity',
                    limitation='Physical chip/OTP unknown; no CFI geometry or success status implied')
    machine.trace('hle', 'virtual_flash_identity', **metadata, **machine.context())
    return metadata
