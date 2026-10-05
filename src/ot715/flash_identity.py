"""Explicit virtual NOR query identity for the supported OT compatibility board.

The original probe selects this command personality; these are not recovered
chip IDs or OTP bytes. Native identification and downstream checks still run.
"""
from types import MappingProxyType

from phoneemu.errors import Trap


POLICY = 'packed-equipment-identity-v1'
# Synthetic handset, not recovered physical OTP or a registered equipment ID.
# CF3F20 copies the first eight query bytes; D0C3BC expects low-nibble-first
# digits, skips the type/oddness nibble A, and computes its own check digit.
# ASCII OT715EMU began with nibble F: the original converter returned zero
# without writing scratch, while its caller still copied stale stack bytes.
VIRTUAL_IMEI = '990715000000013'
PACKED_IMEI = bytes.fromhex('9a09170500000031')
# The original probe reads sixteen bytes but the proved consumers use eight.
# Preserve the preceding opaque suffix; its physical meaning is unknown.
VIRTUAL_IDENTITY = PACKED_IMEI + b'00000001'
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
    metadata = dict(enabled=True, policy=POLICY, identity=VIRTUAL_IDENTITY.hex(),
                    encoding='low-nibble-first packed equipment identity; opaque suffix',
                    virtual_imei=VIRTUAL_IMEI,
                    query_manufacturer=0x20, query_device=0xA0,
                    confidence='PROVISIONAL synthetic factory identity; native encoding CONFIRMED',
                    limitation='Physical chip/OTP unknown; no CFI geometry or success status implied')
    machine.trace('hle', 'virtual_flash_identity', **metadata, **machine.context())
    return metadata


def validate_restored_identity(machine):
    """Reject archives whose cached/query data belong to the old ASCII board."""
    if machine.profile.factory_resource_fallback:
        if (machine.flash.query_words != dict(QUERY_WORDS) or
                machine.flash_identity.get('policy') != POLICY or
                machine.flash_identity.get('identity') != VIRTUAL_IDENTITY.hex()):
            raise ValueError('Saved OT715 virtual factory identity differs from its board policy')
