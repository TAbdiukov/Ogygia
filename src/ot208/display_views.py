"""Read the active native OT-208 screen ID for console display notices."""
from .profile import FIRMWARE_SHA256
from .variant import UNLOCKED_IMAGE_SHA256


CURRENT_SCREEN = 0x712C6
SCREEN_NAMES = {
    0x0002: 'Main menu',
    0x138A: 'Games & Tools',
    0x1740: 'Messages',
    0x2329: 'Settings',
    0x232A: 'More settings',
    0x233A: 'Auto keylock',
    0x2AF9: 'SIM Idle',
    0x3310: 'Display settings',
    0x3552: 'Languages',
    0x36E4: 'No-SIM menu',
    0x36E5: 'No-SIM Home',
    0x36EE: 'Emergency call confirmation',
}


def display_view(machine):
    if machine.firmware_sha256 == FIRMWARE_SHA256:
        return 'Startup logo'
    if machine.firmware_sha256 != UNLOCKED_IMAGE_SHA256:
        return None
    screen = int.from_bytes(machine.diagnostic_memory_read(CURRENT_SCREEN, 2), 'little')
    if screen not in (0, 0xFFFF):
        return SCREEN_NAMES.get(screen, f'Native screen 0x{screen:04X}')
