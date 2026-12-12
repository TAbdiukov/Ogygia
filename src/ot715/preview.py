"""OT-715 native monochrome LCD preview."""
from .machine import OT715Machine
from .state import dispose


def capture_preview(firmware, output, capture):
    machine = OT715Machine(firmware, output_dir=output, fresh_nvram=True,
                           audio_config={'enabled': False, 'playback': False})
    try:
        machine.display.dump_frames = False
        capture.watch_display(machine.display)
        capture.run(lambda: machine.run(1))
    finally:
        dispose(machine)
