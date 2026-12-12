"""LG W5200 native main-screen preview."""
from .config import load_config
from .models.lg_w5200.machine import LGW5200Machine


class _BootTrace:
    def __init__(self, directory):
        self.directory = directory

    def __call__(self, category, event, **fields):
        pass


def capture_preview(firmware, output, capture):
    config = load_config()
    config['display']['dump_frames'] = False
    config['audio'].update(enabled=False, playback=False)
    config['nvram'].update(path=None, fresh=True)
    machine = LGW5200Machine(firmware, config, _BootTrace(output))
    try:
        screen = machine.display.screen()
        # Early native animation can consist of a single dot. Wait for the
        # first substantial main LCD image so the store shows readable content.
        minimum_detail = (screen.width * screen.height + 99) // 100
        capture.watch_display(machine.display, minimum_detail=minimum_detail)
        capture.run(lambda: machine.run(1))
    finally:
        machine.audio.close()
