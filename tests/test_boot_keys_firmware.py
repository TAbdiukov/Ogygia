"""External firmware boot with overlapping host keypad contacts."""
import os
from time import monotonic

import pytest
from unicorn import UC_HOOK_CODE

from w5200.config import load_config
from w5200.input import PhysicalKeyMap, scancode_names
from w5200.machine import Machine
from w5200.trace import Trace


class _KeyTrace(Trace):
    def __init__(self, directory):
        super().__init__(directory, 'key')
        self.received = []

    def __call__(self, category, event, **fields):
        message = fields.get('message') or {}
        if (event == 'native_receive_complete' and fields.get('task') == 64
                and message.get('event') == 0x1a01):
            payload = bytes.fromhex(message['payload_prefix'])
            self.received.append((int.from_bytes(payload[:2], 'little'), payload[2]))
        super().__call__(category, event, **fields)


@pytest.mark.parametrize('phase', ['cold', 'welcome'], ids=['cold-nosim', 'welcome-sim'])
def test_boot_chord_preserves_native_selection_and_accepts_a_later_digit(tmp_path, phase):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to an external runtime firmware image')
    config = load_config()
    config['nvram'].update(path=str(tmp_path / 'phone.nv'), fresh=True)
    config['sim']['inserted'] = phase == 'welcome'
    config['display']['dump_frames'] = False
    config['audio'].update(playback=False, wav_dump=False)
    trace = _KeyTrace(tmp_path / 'trace')
    machine = Machine(firmware, config, trace)
    physical = PhysicalKeyMap(config['input'])
    scans = scancode_names()
    home_renders, native_held = [], []
    deadline = monotonic() + (75 if phase == 'welcome' else 30)

    def home_render(uc, address, size, user):
        if machine.cpu.reg(0) == 1:
            home_renders.append(machine.display.counts['main'])

    def key_processed(uc, address, size, user):
        native_held.append(machine.read(0x08141962, 1)[0])

    machine.uc.hook_add(UC_HOOK_CODE, home_render,
        begin=machine.code_base + 0x1342c0, end=machine.code_base + 0x1342c0)
    machine.uc.hook_add(UC_HOOK_CODE, key_processed,
        begin=machine.code_base + 0x1bfde4, end=machine.code_base + 0x1bfde4)

    def key(name, action):
        event = physical.transition(scans[name], action)
        assert event is not None
        machine.queue_key(*event)

    def advance_until(predicate, budget=15000):
        for _ in range(budget):
            if machine.quanta >= 15000 or monotonic() >= deadline:
                break
            machine.run(1, realtime=True)
            if predicate():
                return
        frame = machine.display.frames.get('main')
        if frame:
            frame.image.save(tmp_path / 'boot-failure.png')
        pytest.fail(f'Native boot/input did not complete: q={machine.quanta}, '
                    f'ticks={machine.virtual_ticks}, pc={machine.cpu.reg(15):#x}, '
                    f'state={machine.u32(0x08131f20)}, '
                    f'home={home_renders}, sim={machine.sim.firmware_ready}, '
                    f'registered={machine.network.registered}, '
                    f'active_services={[(name, bool(getattr(machine, name).active)) for name in ("sim", "network", "audio_worker", "at")]}, '
                    f'safe_point_probes={machine.safe_point_probes}, '
                    f'callbacks={machine.callbacks.snapshot()}')

    try:
        if phase == 'welcome':
            advance_until(lambda: machine.milestones.get('nonblank_frame'))
        # Real scancode mapping feeds the same overlapping contacts as the
        # window. The original scanner selects the lowest bitmap bit and
        # releases its previous selection whenever that bitmap changes.
        # Navigation contacts exercise selection changes without opening the
        # legitimate number editor before the home screen has been drawn.
        for name, action in [('ArrowDown', 1), ('ArrowUp', 1), ('ArrowRight', 1),
                             ('ArrowUp', 0), ('ArrowDown', 0), ('ArrowRight', 0)]:
            key(name, action)
        expected = [(29, 1), (29, 0), (26, 1), (26, 0), (26, 1),
                    (26, 0), (27, 1), (27, 0), (27, 1), (27, 0)]

        advance_until(lambda: machine.callbacks.completed_keys > 0
                      and len(trace.received) == machine.callbacks.completed_keys
                      and not any(work['kind'] == 'key' for work in machine.callbacks.queue)
                      and (not machine.callbacks.active
                           or machine.callbacks.active['kind'] != 'key'), budget=1000)
        assert trace.received == expected
        assert machine.callbacks.completed_keys == len(expected)

        def boot_ready():
            if phase == 'cold':
                return (machine.milestones.get('gui_loop')
                        and machine.milestones.get('nonblank_frame')
                        and not machine.callbacks.active)
            return (home_renders
                    and machine.display.counts['main'] > home_renders[-1]
                    and machine.u32(0x08131f20) == 0
                    and machine.read(0x081320e4, 1) == b'\x01'
                    and machine.sim.firmware_ready and machine.network.registered
                    and not machine.callbacks.active)

        advance_until(boot_ready)
        if phase == 'cold':
            # First original no-SIM frame, recorded in LG runtime evidence.
            assert machine.display.frames['main'].digest == (
                'fd399a68d94c5e6646e8437c6d7820884a5619379c5536e242395eb98d567f05')
        # Cold input can be consumed before the raw-key handler is installed.
        # The later digit must exercise that handler and its held-key counter.
        assert all(count <= 1 for count in native_held)
        assert machine.read(0x08141962, 1) == b'\x00'
        baseline = machine.display.frames['main'].digest
        key('Numpad7', 1)
        key('Numpad7', 0)
        advance_until(lambda: machine.callbacks.completed_keys == len(expected) + 2
                      and trace.received == expected + [(6, 1), (6, 0)]
                      and machine.display.frames['main'].digest != baseline
                      and not machine.callbacks.active)
        assert max(native_held) == 1
        assert machine.read(0x08141962, 1) == b'\x00'
        assert machine.callbacks.matrix_sources == []
        assert machine.callbacks.matrix_selected is None
        assert not physical.pressed
        machine.flash.save()
        assert (tmp_path / 'phone.nv').is_file()
    finally:
        machine.audio.close()
        trace.close()
