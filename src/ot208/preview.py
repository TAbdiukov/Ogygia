"""OT-208 native RGB565 preview for either supported firmware variant."""
from dataclasses import replace
from PIL import Image

from phoneemu.device_definition import definition_directory

from .machine import OT208Machine
from .profile import load_profile
from .variant import is_unlocked


def capture_preview(firmware, output, capture):
    config = definition_directory().parent / 'profiles' / 'ot208-unlocked.toml' if is_unlocked(firmware) else None
    profile = load_profile(config)
    if profile.keytone_cycle_policy == 'virtual-cycle3-start':
        profile = replace(profile, audio_cycle_policy='virtual-request-cycles')
    machine = OT208Machine(firmware, profile)

    def step():
        result = machine.run(1)
        for frame in machine.drain_frames():
            if capture.stopped():
                break
            image = Image.frombytes('RGB', (frame.width, frame.height), frame.rgb)
            capture.offer(image, palette_affected=False)
        return result

    capture.run(step)
