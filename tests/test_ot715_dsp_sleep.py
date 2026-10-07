"""Original radio sleep callback/epilogues around two explicit offline omissions."""
import struct

import pytest

from ot715.dsp_mailbox import DspMailbox
from ot715.dsp_sleep import (
    CONFIG_PC, CONFIG_POINTER, OfflineDspSleep, QUEUE, QUEUE_SIZE,
    TEMPLATE_PC, TEMPLATE_POINTER,
)
from ot715.factory_resources import FactoryResourceFallback
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from phoneemu.native_hooks import NativeHooks
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import ResourceAbiMachine, firmware  # noqa: F401


@pytest.fixture(params=['python', 'native'])
def radio(firmware, request):
    if request.param == 'native' and not NativeHooks('auto').available:
        pytest.skip('optional native hook DLL has not been built on this host')
    machine = ResourceAbiMachine(CPUModel('TI925T'),
        reset_state=ResetState(cpsr=0xD3), native_hooks=request.param)
    machine.load_image(firmware, format='raw', base=0x03A00000)
    machine.map_image(permissions='rx')
    machine.memory.map(MemoryRegion(0, 0x50000, 'original copied code and fixture stack', 'rwx', 0))
    raw = machine.firmware.data
    machine.write(0, raw[0x200000:0x2004F4])
    machine.write(0x5000, raw[0x50C188:0x53CBE8])
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'native state fixture', 'rw', 0))
    machine.factory_fallback = FactoryResourceFallback(machine)
    machine.dsp_mailbox = DspMailbox(offline=True)
    # Observed state fixture, not a claim to initialize modem/DSP firmware.
    machine.dsp_mailbox.activation_completions = 1
    machine.write(0x03093965, b'\2\1')
    machine.w32(0x03093968, 0x03CC02E3)
    machine.write(0x0309792A, b'\x31\x02\0\0')
    machine.write(QUEUE + 8, b'\1')  # Inactive descriptors retain old lengths.
    machine.write(QUEUE + 16, b'\x0b')
    machine.write(QUEUE + 24, b'\1')
    machine.write(QUEUE + 0x64, b'\1')
    machine.write(0x03093E00, b'\1')  # Original131BC selects its active queue.
    machine.w32(0x41894, 8)
    machine.write(0x41898, struct.pack('<5I',
        0x03093964, 0, 0x03093E00, 0x03098624, 0x03CB4375))
    for register, value in ((0, 4), (4, 0x03094850), (5, 0x03093E7C),
                            (6, 0x03093E78), (7, 0x03094804), (13, 0x41894)):
        machine.cpu.set_reg(register, value)
    machine.sleep_guard = OfflineDspSleep(machine)
    yield machine
    machine.sleep_guard.close()
    machine.factory_fallback.close()
    assert_virtual_nor_views(machine)


def execute(machine, entry, stop, *, quantum=1000):
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original boundary reached')
        uc.emu_stop()
    hook = machine._code_hook(reached, stop)
    try:
        machine.cpu.branch(entry | 1)
        assert machine.run(1, quantum=quantum) == 'original boundary reached'
    finally:
        machine.uc.hook_del(hook)


def first(machine):
    execute(machine, 0x03CC0342, 0x03CC0346)


def second(machine):
    # Execute the intervening original callback bookkeeping and wrapper.
    execute(machine, 0x03CC0346, 0x03CB4374)


def test_original_callback_keeps_dirty_stack_bookkeeping_and_other_native_state(radio):
    queue = radio.read(QUEUE, QUEUE_SIZE)
    frame = radio.read(0x41894, 24)
    first(radio)
    assert radio.cpu.reg(13) == 0x41894
    assert radio.cpu.reg(0) == 1  # Original dirty flag MOVS, no fabricated return.
    assert radio.read(0x03098624, 1) == b'\1'
    assert radio.read(QUEUE, QUEUE_SIZE) == queue
    assert radio.read(0x0309792A, 4) == b'\x31\x02\0\0'
    second(radio)
    assert radio.cpu.reg(13) == 0x418AC
    assert radio.read(0x41894, 24) == frame
    assert radio.read(QUEUE, QUEUE_SIZE) == queue
    assert radio.read(0x03093E78, 1) == b'\1'
    assert radio.u32(0x03093E7C) == 0x03CC02B9  # Original completion bookkeeping.
    assert radio.read(0x03094853, 1) == b'\1'
    assert radio.sleep_guard.snapshot()['paired']
    assert radio.dsp_mailbox.published == radio.dsp_mailbox.replies == 0


@pytest.mark.parametrize('mutation', ['caller', 'outer-frame', 'activation', 'active-tx',
                                     'handle', 'optional-predecessor', 'other-pointer',
                                     'queue', 'queue-selection', 'template', 'code', 'literal'])
def test_changed_context_stops_before_queue_or_template_mutation(radio, mutation):
    if mutation == 'caller':
        radio.w32(0x418A8, 0x03CB4377)
    elif mutation == 'outer-frame':
        radio.w32(0x03093968, 0x03CC039B)
    elif mutation == 'activation':
        radio.dsp_mailbox.activation_completions = 0
    elif mutation == 'active-tx':
        radio.dsp_mailbox.active = (0x012B,)
    elif mutation == 'handle':
        radio.write(0x030986B6, b'\1')
    elif mutation == 'optional-predecessor':
        # Start at omission boundary: the changed optional-path precondition
        # must fail rather than executing an unrelated helper in this fixture.
        radio.write(0x03094F9C, b'\1')
    elif mutation == 'other-pointer':
        radio.w32(TEMPLATE_POINTER, 0x03098010)
    elif mutation == 'queue':
        radio.write(QUEUE, b'\1')
    elif mutation == 'queue-selection':
        radio.write(0x03093E00, b'\0')
    elif mutation == 'template':
        radio.write(0x0309792C, b'\x18')
    elif mutation == 'code':
        radio.write(0x16158, b'\0')
    elif mutation == 'literal':
        radio.write(0x13908, b'\x31')
    queue, template = radio.read(QUEUE, QUEUE_SIZE), radio.read(0x0309792A, 4)
    # Reproduce the unchanged native PUSH/dirty-store state at13802.
    radio.cpu.set_reg(13, 0x4188C)
    radio.write(0x4188C, struct.pack('<2I', 0x03094804, 0x03CC0347))
    radio.cpu.set_reg(14, 0x03CC0347)
    radio.cpu.set_reg(0, 1)
    radio.cpu.set_reg(1, 0x03098620)
    radio.write(0x03098624, b'\1')
    radio.cpu.branch(CONFIG_PC | 1)
    with pytest.raises(Trap, match='offline DSP sleep'):
        radio.sleep_guard.config(radio.uc, CONFIG_PC, 2, None)
    assert radio.read(QUEUE, QUEUE_SIZE) == queue
    assert radio.read(0x0309792A, 4) == template
    assert radio.sleep_guard.config_omissions == 0


def test_second_omission_requires_same_callback_and_unchanged_queue(radio):
    first(radio)
    radio.write(QUEUE + 0x20, b'\x55')
    with pytest.raises(Trap, match='paired native callback and unchanged queue'):
        second(radio)
    assert radio.sleep_guard.config_omissions == 1
    assert radio.sleep_guard.template_omissions == 0
    assert radio.read(QUEUE, 2) == bytes(2)


def test_policy_cannot_be_reused_for_later_callbacks(radio):
    first(radio)
    radio.cpu.set_reg(13, 0x41894)
    with pytest.raises(Trap, match='first exact native callback'):
        first(radio)
    assert radio.sleep_guard.config_omissions == 1


def test_nonzero2117_pointer_executes_original_template_and_queue_path(radio):
    radio.w32(CONFIG_POINTER, 0x03098000)
    radio.write(0x03098000, b'\x2a')
    first(radio)
    assert radio.read(0x0309792A, 4) == b'\x31\x02\x2a\0'
    assert radio.read(QUEUE, 2) == b'\1\2'
    assert radio.u32(QUEUE + 12) == 0x0309792A
    assert radio.sleep_guard.config_omissions == 0


def test_nonzero2009_pointer_executes_original_enqueue_and_epilogue(radio):
    radio.w32(TEMPLATE_POINTER, 0x03098010)
    radio.write(0x03098010, b'\x3a\1')
    radio.cpu.set_reg(14, 0x03CC0387)
    execute(radio, 0x03CCA2D8, 0x03CC0386)
    assert radio.cpu.reg(13) == 0x41894
    assert radio.read(QUEUE, 2) == b'\1\1'
    assert radio.u32(QUEUE + 12) == 0x03098010
    assert radio.read(QUEUE + 16, 1) == b'\1'
    assert radio.sleep_guard.template_omissions == 0


def test_strict_profile_cannot_install_policy_and_keeps_native_null_failure(radio):
    radio.sleep_guard.close()
    fallback, radio.factory_fallback = radio.factory_fallback, None
    with pytest.raises(Trap, match='exact-image compatibility profile'):
        OfflineDspSleep(radio)
    radio.factory_fallback = fallback
    first(radio)
    # Deliberately reproduce the native failure: address0 is real vector data.
    assert radio.read(0x0309792A, 4) == b'\x31\x02\x18\0'
    assert radio.sleep_guard.config_omissions == 0
    assert radio.read(QUEUE, 2) == b'\1\2'


def test_close_is_idempotent(radio):
    radio.sleep_guard.close()
    radio.sleep_guard.close()
    assert not radio.sleep_guard.hooks
