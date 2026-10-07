"""Original SEQ header fallback/getter/cache, with external firmware bytes."""
import struct
from types import SimpleNamespace

import pytest

from ot715.melody_resources import MelodyResources
from phoneemu.errors import Trap
from test_ot715_sound_resources import sound  # noqa: F401
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware  # noqa: F401


@pytest.fixture
def seq_flags(sound):
    machine = sound
    source = 0x90A3A304  # Original Ding.SEQ asks for the factory option nibble.
    descriptor = struct.pack('<IBBBBHBB', source, 1, 1, 0, 2, 0xFFFF, 1, 0)
    plan = MelodyResources(machine.firmware.data).plan(descriptor, approximate=True)
    # This ABI fixture reconstructs the already-observed descriptor-copy and
    # parser frame. It does not initialize files/RTOS or supply a sound result.
    machine.dsp_mailbox = SimpleNamespace(guard=SimpleNamespace(melody_stream=
        SimpleNamespace(pending_descriptor=descriptor, plan=lambda value: plan)))
    machine.write(0x0307EBDC, descriptor)
    stack = 0x03090000
    machine.write(stack + 0x20, plan.resource_data[:24])
    for offset, value in ((0x3C, 1), (0x40, 1), (0x44, source),
                          (0x48, 0x0307EBA4), (0x5C, 0x03C041C7),
                          (0x6C, 0x03C0425D)):
        machine.w32(stack + offset, value)
    machine.cpu.set_reg(13, stack)
    for register, value in ((4, 0x0307EB84), (6, 0x0307EBD4), (7, 0x0307EB84)):
        machine.cpu.set_reg(register, value)
    machine.seq_stack, machine.seq_plan = stack, plan
    return machine


def native_flags(machine):
    def loaded(uc, address, size, data):
        machine.pending = ('stop', 'original SEQ factory flags cached')
        uc.emu_stop()
    hook = machine._code_hook(loaded, 0x03C040DE)
    try:
        machine.cpu.branch(0x03C040CB)
        assert machine.run(1, quantum=1000) == 'original SEQ factory flags cached'
    finally:
        machine.uc.hook_del(hook)


def test_original_ding_header_fallback_reads_and_caches_provisional_zero_nibble(seq_flags):
    machine = seq_flags
    assert machine.seq_plan.filename == 'Ding.SEQ'
    assert machine.seq_plan.resource_data[21] == 0
    native_flags(machine)
    guard = machine.factory_fallback.sound_resources
    assert 0x0C in guard.active
    assert machine.read(0x0307EBA5, 1) == b'\0'
    assert machine.cpu.reg(0) == 0
    assert machine.cpu.reg(7) == 1  # Original section count load after cache.
    assert machine.factory_fallback.read_ids['0x170c'] == 1
    assert machine.call(0x03C21620, machine.sound_handle, 0x170C, 0x00100088) == 0
    assert machine.u32(0x00100088) == 1
    assert_virtual_nor_views(machine)


@pytest.mark.parametrize('mutation', ['no-descriptor', 'descriptor-copy', 'header',
                                     'inline-flags', 'format', 'source', 'cache-pointer',
                                     'parser-return', 'parent-return', 'register',
                                     'resource', 'getter-literal', 'extract-code'])
def test_unproved_seq_fallback_context_traps_before_pointer_or_cache(seq_flags, mutation):
    machine = seq_flags
    stack = machine.seq_stack
    stream = machine.dsp_mailbox.guard.melody_stream
    guard = machine.factory_fallback.sound_resources
    if mutation == 'no-descriptor':
        stream.pending_descriptor = None
    elif mutation == 'descriptor-copy':
        machine.write(0x0307EBDC, b'X')
    elif mutation == 'header':
        machine.write(stack + 0x20, b'X')
    elif mutation == 'inline-flags':
        machine.write(stack + 0x20 + 21, b'\x8a')
    elif mutation in ('format', 'source', 'cache-pointer', 'parser-return', 'parent-return'):
        offset = {'format': 0x3C, 'source': 0x44, 'cache-pointer': 0x48,
                  'parser-return': 0x5C, 'parent-return': 0x6C}[mutation]
        machine.w32(stack + offset, machine.u32(stack + offset) ^ 1)
    elif mutation == 'register':
        machine.cpu.set_reg(6, 0x0307EBD8)
    else:
        address = {'resource': machine.seq_plan.resource_address,
                   'getter-literal': 0x03C04460,
                   'extract-code': 0x03C040D2}[mutation]
        machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    machine.write(0x0307EBA5, b'K')
    with pytest.raises(Trap, match='sound resource170[Cc]|sound resource1700 native update'):
        native_flags(machine)
    assert 0x0C not in guard.active
    assert machine.read(0x0307EBA5, 1) == b'K'


def test_vox_factory_caller_cannot_borrow_seq_authorization(seq_flags):
    machine = seq_flags
    machine.cpu.set_reg(14, 0x03C0419B)
    machine.cpu.branch(0x03C21881)
    machine.cpu.set_reg(0, 0x170C)
    with pytest.raises(Trap, match='exact native admitted descriptor'):
        assert machine.run(1, quantum=1000) == 'returned'
    assert 0x0C not in machine.factory_fallback.sound_resources.active
