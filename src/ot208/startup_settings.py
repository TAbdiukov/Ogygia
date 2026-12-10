"""Startup defaults for the verified ALNL1 firmware's MMI settings record."""
from unicorn import UC_HOOK_CODE

from phoneemu.errors import Trap
from phoneemu.startup_settings import apply_setting, validate_mode
from .variant import UNLOCKED_IMAGE_SHA256, UNLOCKED_VARIANT


OPTIMIZED_MODES = ('optimized-first', 'optimized-always')

# First population of the native byte-settings cache by ReadValue().
READ_RETURN = 0x0803A736
CACHE = 0x46514
RECORD_ID = 0xD8
RECORD_SIZE = 0x100
# Offsets in the native 256-byte record, as used by Languages and Auto keylock.
LANGUAGE, AUTO_KEYLOCK = 0x0E, 0xC3
SETTING_CAPTIONS = {
    LANGUAGE: ('Language', {0xFF: 'Automatic', 0: 'English'}),
    AUTO_KEYLOCK: ('Auto keylock', {2: '1 minute', 0: 'Off'}),
}


def available(machine):
    return (machine.profile.variant == UNLOCKED_VARIANT
            and getattr(machine, 'firmware_sha256', None) == UNLOCKED_IMAGE_SHA256
            and machine.profile.nvram_policy == 'virtual')


def arm(machine, mode, *, existing_storage=False):
    """Apply the policy to a cold reset after attaching its external storage."""
    validate_mode(mode)
    if (available(machine) and mode != 'no-action'
            and (mode != 'optimized-first' or not existing_storage)):
        machine._startup_settings = StartupSettings(machine, mode)


class StartupSettings:
    def __init__(self, machine, mode):
        self.machine = machine
        self.mode = mode
        self.hook = machine.uc.hook_add(
            UC_HOOK_CODE, self._after_read, begin=READ_RETURN, end=READ_RETURN)

    def _finish(self):
        m = self.machine
        m.uc.hook_del(self.hook)
        m._startup_settings = None

    def _after_read(self, uc, address, width, _):
        m, cpu = self.machine, self.machine.cpu
        if m.pending is not None or cpu.reg(0) != RECORD_SIZE:
            return  # Finish the native operation or take its own fallback.
        sp = cpu.reg(13)
        start = READ_RETURN - m.profile.image_base
        if (width != 2 or not cpu.cpsr & 0x20
                or sp & 3 or not 0x100 <= sp <= 0x100000 - 0x11C
                or m.read(address, 12) != m.firmware.data[start:start + 12]
                or cpu.reg(7) != CACHE + 12 or cpu.reg(5) != RECORD_SIZE
                or m.read(CACHE, 1) != b'\0'):
            raise Trap('Unexpected OT208 startup byte-settings read context')
        buffer = sp + 12
        offsets = (LANGUAGE, AUTO_KEYLOCK)
        previous = [m.read(buffer + offset, 1)[0] for offset in offsets]
        optimized = self.mode in OPTIMIZED_MODES
        target = [0, 0] if optimized else [0xFF, 2]
        for offset, old, value in zip(offsets, previous, target):
            name, captions = SETTING_CAPTIONS[offset]
            with apply_setting('OT208', name, old, value, original=not optimized, captions=captions) as changed:
                if changed:
                    m.write(buffer + offset, bytes([value]))
        m.trace('boot', 'startup_settings_applied', mode=self.mode,
                record=RECORD_ID, previous=previous, value=target)
        self._finish()
