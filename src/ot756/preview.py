"""OT-756 native color GRAM preview."""
from PIL import Image

from .machine import OT756Machine
from .profile import load_runtime_profile
from .state import dispose


def capture_preview(firmware, output, capture):
    machine = OT756Machine(firmware, load_runtime_profile(), output=output, fresh=True,
                           audio_config={'enabled': False, 'playback': False})
    try:
        lcd = machine.board.lcd
        previous_writes = 0

        def step():
            nonlocal previous_writes
            result = machine.run(1)
            if lcd.gram_pixel_writes != previous_writes:
                previous_writes = lcd.gram_pixel_writes
                projection = lcd.projection()
                if projection['available']:
                    size = (projection['width'], projection['height'])
                    capture.offer(Image.frombytes('RGB', size, projection['rgb']),
                                  palette_affected=False)
            return result

        capture.run(step)
    finally:
        dispose(machine)
