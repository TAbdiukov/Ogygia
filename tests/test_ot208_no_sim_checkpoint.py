"""Read-only native checkpoint replay from a complete external ready capture.

Positive tests load actual ROM/RAM/SRAM and the captured native register frame.
Only the host adapter metadata is reconstructed from the matching diagnostic.
Negative fixtures deliberately corrupt one captured field; they are not runtime
observations, substituted hardware input, or a second cold-boot acceptance run.
"""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.checkpoints import NoSIMReadyCheckpoint, NO_SIM_READY_PC, SETUP_SHA256
from ot208.display import LCDFrame
from ot208.lcd import decode_rgb565
from ot208.machine import OT208Machine
from ot208.variant import load_unlocked, UNLOCKED_IMAGE_SHA256
from phoneemu.cpu import REGS


@pytest.fixture(scope='module')
def captured_ready():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    location = os.environ.get('OT208_NO_SIM_READY_CHECKPOINT')
    if not location and os.environ.get('OT208_NO_SIM_STANDBY_RUN'):
        location = str(Path(os.environ['OT208_NO_SIM_STANDBY_RUN']) / 'native-no-sim-key-setup-complete-checkpoint')
    if not firmware or not location:
        pytest.skip('external unlocked image and actual no-SIM key-setup checkpoint are required')
    root = Path(location)
    encoded = (root / 'diagnostic.json').read_bytes()
    assert sha256(encoded).hexdigest() == '45d788e4343d552019ab5c47478e2f1be90e535e30d1395cdcbfddbbf2101559'
    diagnostic = json.loads(encoded)
    assert diagnostic['firmware_sha256'] == UNLOCKED_IMAGE_SHA256
    image = load_unlocked(firmware)[0].data
    assert sha256(image).hexdigest() == UNLOCKED_IMAGE_SHA256
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    assert sha256(low).hexdigest() == '714c03a4d2ee9cbe3464643a14e3f02d536e040f55206a2a3ad8e6a43ddd93d4'
    assert sha256(sram).hexdigest() == '902fd4e93b03d7bf13909f8c1cb1c95d14a4ae462d03117a7f41479a89e7693c'
    raw = (root / 'last-frame.rgb565').read_bytes()
    assert raw == low[0x59CE0:0x61CE0]
    assert sha256(raw).hexdigest() == diagnostic['display']['last_frame']['canvas_sha256']
    return diagnostic, image, low, sram, raw


@pytest.fixture
def ready_machine(captured_ready):
    diagnostic, image, low, sram, raw = captured_ready
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size, data in ((0, 0x100000, low), (0x08000000, 0x400000, image),
                                (0x40000000, 0xA000, sram)):
        uc.mem_map(address, size)
        uc.mem_write(address, data)
    for register, value in zip(REGS, diagnostic['registers']['registers']):
        uc.reg_write(register, value)
    uc.reg_write(UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    frame = LCDFrame(raw, decode_rgb565(raw, 128, 128), 128, 128,
                     deepcopy(diagnostic['display']['last_frame']))
    traces, guest_writes = [], []
    uc.hook_add(UC_HOOK_MEM_WRITE, lambda *args: guest_writes.append(args[1:5]))
    machine = SimpleNamespace(uc=uc, profile=SimpleNamespace(variant='alnl1-unlocked', image_base=0x08000000),
        firmware_sha256=diagnostic['firmware_sha256'], firmware=SimpleNamespace(data=image), pending=None,
        cpu=SimpleNamespace(reg=lambda n: uc.reg_read(REGS[n])),
        diagnostic_memory_read=lambda a, s: bytes(uc.mem_read(a, s)),
        read=lambda a, s: bytes(uc.mem_read(a, s)),
        display=SimpleNamespace(last_frame=frame),
        native_key_event_count=diagnostic['native_key_event_count'],
        boot_power_contact=diagnostic['boot_power_contact'],
        # This monotonic host flag follows the captured installed boot contact;
        # no missing peripheral reply or guest history is reconstructed.
        boot_power_installed=diagnostic['boot_power_contact'] is not None,
        keypad=SimpleNamespace(pressed=set(diagnostic['keypad']['pressed']),
            edge_count=diagnostic['keypad']['edge_count'], recent_edges=deepcopy(diagnostic['keypad']['recent_edges'])),
        interrupts=SimpleNamespace(mask=diagnostic['interrupts']['mask']),
        _pending_contact_irq=diagnostic['pending_contact_irq'],
        milestones=deepcopy(diagnostic['milestones']),
        instruction_clock=lambda: diagnostic['instruction_admissions'],
        device_clock=lambda: diagnostic['device_clock_ticks'],
        trace=lambda category, event, **fields: traces.append((category, event, fields)))
    # Execute the model's actual inverse-map validator against captured RAM/ROM;
    # never return a hard-coded IRQ line or unmask the controller in the fixture.
    machine.native_irq_line = lambda logical: OT208Machine.native_irq_line(machine, logical)
    machine.traces, machine.guest_writes = traces, guest_writes
    machine.captured_low, machine.captured_sram = low, sram
    return machine


def execute_boundary(machine):
    machine.uc.emu_start(NO_SIM_READY_PC | 1, NO_SIM_READY_PC + 2, count=1)


def test_actual_ready_boundary_stops_before_native_pop_without_guest_effects(ready_machine):
    m = ready_machine
    before = ([m.cpu.reg(n) for n in range(16)], m.uc.reg_read(UC_ARM_REG_CPSR),
              deepcopy(m.keypad.__dict__), m.interrupts.mask, m._pending_contact_irq)
    checkpoint = NoSIMReadyCheckpoint(m)
    assert checkpoint.snapshot() == dict(ready=False, proof=None, rejection=None, closed=False)
    execute_boundary(m)
    state = checkpoint.snapshot()
    assert state['ready'] is True and state['closed'] is True and state['rejection'] is None
    assert m.pending == ('stop', 'no_sim_ready')
    assert m.cpu.reg(15) == NO_SIM_READY_PC
    assert before == ([m.cpu.reg(n) for n in range(16)], m.uc.reg_read(UC_ARM_REG_CPSR),
                      m.keypad.__dict__, m.interrupts.mask, m._pending_contact_irq)
    assert not m.guest_writes
    assert bytes(m.uc.mem_read(0, len(m.captured_low))) == m.captured_low
    assert bytes(m.uc.mem_read(0x40000000, len(m.captured_sram))) == m.captured_sram
    proof = state['proof']
    assert all(proof['guards'].values())
    assert proof['native_setup_sha256'] == SETUP_SHA256
    assert proof['instruction_admissions'] == 194613970 and proof['device_clock_ticks'] == 221121969
    assert proof['baseline_frame'] == 8
    assert proof['baseline_raw_sha256'] == 'b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc'
    assert proof['baseline_rgb_sha256'] == '723ab9a92cf111cb722d0fcadbfd6325f212fef15d115a93cfb06e9ecd21b290'
    assert len(m.traces) == 1 and m.traces[0][:2] == ('boot', 'no_sim_ready_checkpoint')


def test_checkpoint_snapshot_is_detached_and_close_is_idempotent(ready_machine):
    checkpoint = NoSIMReadyCheckpoint(ready_machine)
    execute_boundary(ready_machine)
    saved = checkpoint.snapshot()
    saved['proof']['guards']['no_sim_screen'] = False
    saved['proof']['screen_ids'][0] = 0
    checkpoint.close()
    checkpoint.close()
    assert all(checkpoint.snapshot()['proof']['guards'].values())
    assert checkpoint.snapshot()['proof']['screen_ids'] == [0x36E5, 0x36E5]


@pytest.mark.parametrize('address,data,guard', [
    (0x0801C53C, b'\0\0', 'live_native_setup'),
    (0x712C6, b'\xED\x36', 'no_sim_screen'),
    (0x712D0, bytes(4), 'entry_exit_handlers'),
    (0xA0300, bytes(4), 'softkey_up_handlers'),
    (0xA030C, bytes(4), 'softkey_up_handlers'),
    (0x42DD8, bytes(4), 'native_keymap'),
    (0x0825361C, bytes(8), 'native_star_conversion'),
    (0x71450, bytes(4), 'native_star_handler'),
    (0x42E38, b'\0\1', 'empty_key_ring'),
    (0x42DF0, b'\xFE\xFF', 'released_key_cache'),
    (0x42DD2, b'\1', 'released_key_cache'),
    (0x40005FF8, bytes(12), 'native_keypad_registration'),
    (0xE5D8, bytes(32), 'native_keypad_irq'),
])
def test_deliberately_malformed_capture_cannot_claim_readiness(ready_machine, address, data, guard):
    m = ready_machine
    m.uc.mem_write(address, data)  # Negative fixture corruption, never emulator behavior.
    before = bytes(m.uc.mem_read(address, len(data)))
    checkpoint = NoSIMReadyCheckpoint(m)
    execute_boundary(m)
    state = checkpoint.snapshot()
    assert state['ready'] is False and state['closed'] is True
    assert guard in state['rejection']
    assert m.pending[0] == 'trap' and guard in m.pending[1]
    assert bytes(m.uc.mem_read(address, len(data))) == before
    assert not m.guest_writes and not m.traces


@pytest.mark.parametrize('field', ['callback', 'postboot-edge', 'held', 'irq-masked', 'irq-pending', 'no-frame'])
def test_unproved_host_owner_state_remains_diagnostic(ready_machine, field):
    m = ready_machine
    if field == 'callback': m.native_key_event_count = 1
    elif field == 'postboot-edge': m.keypad.edge_count = 4
    elif field == 'held': m.keypad.pressed.add(7)
    elif field == 'irq-masked': m.interrupts.mask |= 1 << 7
    elif field == 'irq-pending': m._pending_contact_irq = True
    else: m.display.last_frame = None
    checkpoint = NoSIMReadyCheckpoint(m)
    execute_boundary(m)
    assert not checkpoint.snapshot()['ready']
    assert m.pending[0] == 'trap' and not m.guest_writes


def test_existing_pending_failure_is_not_overwritten(ready_machine):
    m = ready_machine
    m.pending = ('trap', 'earlier diagnostic')
    checkpoint = NoSIMReadyCheckpoint(m)
    execute_boundary(m)
    assert m.pending == ('trap', 'earlier diagnostic')
    assert not checkpoint.snapshot()['ready'] and checkpoint.snapshot()['closed']
    assert not m.guest_writes and not m.traces


@pytest.mark.parametrize('variant,digest', [('original', UNLOCKED_IMAGE_SHA256), ('alnl1-unlocked', '0' * 64)])
def test_incompatible_identity_is_rejected_before_hook_registration(variant, digest):
    machine = SimpleNamespace(profile=SimpleNamespace(variant=variant), firmware_sha256=digest)
    with pytest.raises(ValueError):
        NoSIMReadyCheckpoint(machine)
