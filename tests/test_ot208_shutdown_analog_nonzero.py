"""Actual resource99 shutdown frame; opaque upper-bit arithmetic only.

The archive is loaded normally and never repaired. Detached callback dictionaries
are explicit provenance test doubles; exhaustive Uc values below establish only
native branch/register convergence, not physical analog readback or completion.
"""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_shutdown_analog_power import OpaqueShutdownAnalogPowerRead
from ot208.opaque_analog_audio_power_read import (
    ADDRESS, READ_PC, FRAME_SP, PATH, REPRESENTATIVE, KNOWN_MASK, UNKNOWN_MASK,
)
from phoneemu.errors import Trap
from phoneemu.savestates import load_state


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def shutdown_analog_actual():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    archive = os.environ.get('OT208_SHUTDOWN_ANALOG_STATE')
    if not firmware or not archive:
        pytest.skip('external unlocked image and actual resource99 pre-analog archive are required')
    path = Path(archive)
    diagnostic = json.loads(path.with_name('pre-boundary-diagnostic.json').read_text())
    profile = OT208Profile(**diagnostic['settings'])
    machine = load_state(OT208Machine(firmware, profile), path)
    assert (machine.instruction_clock(), machine.device_clock(), machine.cpu.reg(15)) == (
        216868429, 541229261, READ_PC)
    return machine


@pytest.fixture
def f(shutdown_analog_actual):
    m = shutdown_analog_actual
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)),
        regs=[m.cpu.reg(n) for n in range(16)], cpsr=m.cpu.cpsr,
        analog=deepcopy(m.analog_audio_power_request.snapshot()),
        afe=deepcopy(m.afe_pending_audio_start.snapshot()),
        stop=deepcopy(m.virtual_shutdown_wt_stop.snapshot()),
        off=deepcopy(m.opaque_shutdown_audio_off_cycle.snapshot()),
        power=deepcopy(m.analog_shutdown_audio_ff.snapshot()),
        retirement=deepcopy(m.virtual_shutdown_wt_stop.retirement_receipt()),
        queue=bytes(m.virtual_shutdown_wt_stop._register_queue_before),
        word=m.board.afe.backing[ADDRESS])
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return f.image[address - 0x08000000:address - 0x08000000 + size]
        data, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(data[offset:offset + size])
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n],
        analog_power_snapshot=lambda: f.analog, authored_power_word=lambda: f.word,
        afe_start_snapshot=lambda: f.afe, shutdown_stop_snapshot=lambda: f.stop,
        shutdown_off_snapshot=lambda: f.off, shutdown_power_snapshot=lambda: f.power,
        retirement_receipt=lambda: f.retirement, stop_register_queue=lambda: f.queue)
    f.owner = OpaqueShutdownAnalogPowerRead(f.image, **f.kwargs)
    return f


def admit(f):
    f.owner.enabled = True
    return f.owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP, r2=0)


def native_cpu(f):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
        cpu.mem_map(address, len(data)); cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for register, value in zip(REGS, f.regs): cpu.reg_write(register, value)
    return cpu


def parents(f):
    return deepcopy((f.analog, f.afe, f.stop, f.off, f.power, f.retirement, f.queue, f.word))


def test_normal_archive_and_disabled_owner_preserve_real_history_without_context_reads(f):
    assert f.stop['issued_notifications'] == 7 and f.stop['native_state2_observed'] is True
    assert f.analog['mcu_shutdown_audio_ff_requests'] == 1 and f.word == 255
    f.owner._read = lambda *args: pytest.fail('disabled owner inspected memory')
    f.owner._regs = lambda *args: pytest.fail('disabled owner inspected CPU')
    before = f.owner.snapshot(), parents(f)
    assert f.owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP) is None
    assert (f.owner.snapshot(), parents(f)) == before


@pytest.mark.parametrize('unready', ['analog', 'state2', 'missing'])
def test_startup_delegation_cannot_mint_read_credit_or_inspect_memory(f, unready):
    f.owner.enabled = True
    if unready == 'analog': f.analog.update(mcu_power_requests=0)
    elif unready == 'state2': f.stop.update(native_state2_observed=False)
    else: f.owner._analog = f.owner._wt = lambda: None
    f.owner._read = lambda *args: pytest.fail('early owner inspected memory')
    f.owner._regs = lambda *args: pytest.fail('early owner inspected CPU')
    before = f.owner.snapshot()
    assert f.owner.read_override(ADDRESS, 2, pc=0, sp=0) is None
    assert f.owner.snapshot() == before


def test_only_low_five_bits_are_known_and_authoritative_ff_remains_unchanged(f):
    before = bytes(f.low), bytes(f.sram), parents(f)
    assert admit(f) == REPRESENTATIVE == 31
    state = f.owner.snapshot()
    assert (state['known_mask'], state['unknown_mask'], state['representative']) == (31, 0xFFE0, 31)
    assert state['scope'] == 'actual-native-feeling-off-stop13'
    assert state['sequence_pending'] and not state['completed']
    assert (bytes(f.low), bytes(f.sram), parents(f)) == before


@pytest.mark.parametrize('width', [True, 1, 4])
def test_only_native_halfword_width_is_admitted(f, width):
    f.owner.enabled = True
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, width, pc=READ_PC, sp=FRAME_SP)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('kwargs', [dict(pc=READ_PC + 2, sp=FRAME_SP),
    dict(pc=READ_PC, sp=FRAME_SP + 4), dict(pc=READ_PC, sp=FRAME_SP, r2=True)])
def test_wrong_call_site_frame_or_boolean_operand_cannot_supply_a_value(f, kwargs):
    f.owner.enabled = True
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, **kwargs)
    assert not f.owner.snapshot()['issued']


@pytest.mark.parametrize('bad', [
    'base', 'pc', 'word-zero', 'word-low-only', 'stop-count', 'stop-phase', 'stop-invalidated',
    'stop-dequeue', 'off-incomplete', 'off-mask', 'off-value', 'off-request',
    'ff-count', 'ff-value', 'ff-source', 'ff-resource', 'authority-record', 'authority-mask',
    'afe-off', 'afe-operation', 'retirement-source', 'retirement-request', 'queue-callback',
    'queue-memory', 'am-countdown', 'am-consumer', 'state2', 'ring', 'flag', 'frame',
    'copied-code', 'rom-code',
])
def test_source_frame_sealed_history_and_unknown_masks_cannot_be_relaxed(f, bad):
    if bad == 'base': f.regs[1] = ADDRESS
    elif bad == 'pc': f.regs[15] += 2
    elif bad == 'word-zero': f.word = 0
    elif bad == 'word-low-only': f.word = 31
    elif bad == 'stop-count': f.stop['issued_notifications'] = 8
    elif bad == 'stop-phase': f.stop['phase'] = 'native-playing-stop'
    elif bad == 'stop-invalidated': f.stop['invalidating_stop_write'] = {'pc': 0}
    elif bad == 'stop-dequeue': f.stop['native_shutdown_dequeue']['cursor'] = 25
    elif bad == 'off-incomplete': f.off['completed'] = False
    elif bad == 'off-mask': f.off['known_mask'] = 0xFFFF
    elif bad == 'off-value': f.off['representative'] = 1
    elif bad == 'off-request': f.off['stop_request_sha256'] = '0' * 64
    elif bad == 'ff-count': f.power['mcu_shutdown_audio_ff_requests'] = True
    elif bad == 'ff-value': f.power['captured_request']['value'] = 0
    elif bad == 'ff-source': f.power['captured_request']['proof']['start_request_sha256'] = '0' * 64
    elif bad == 'ff-resource': f.power['captured_request']['proof']['resource_id'] = 0x1001
    elif bad == 'authority-record': f.analog['captured_shutdown_audio_ff']['value'] = 0
    elif bad == 'authority-mask': f.analog['partial_control_word']['known_mask'] = 0xFFFF
    elif bad == 'afe-off': f.afe['pending_engine_request'] = False
    elif bad == 'afe-operation': f.afe['shared_operation_bus_word'] = 0
    elif bad == 'retirement-source': f.retirement['source_start_request_sha256'] = '0' * 64
    elif bad == 'retirement-request': f.retirement['request']['cycle_serial'] = 12
    elif bad == 'queue-callback': f.queue = bytearray(f.queue)
    elif bad == 'queue-memory': f.low[0x45B7C] ^= 1
    elif bad == 'am-countdown': f.low[0x45BB0] = 1
    elif bad == 'am-consumer': f.low[0x45BB8] ^= 1
    elif bad == 'state2': f.low[0x12748] = 3
    elif bad == 'ring': f.low[0x6B63C] = 3
    elif bad == 'flag': f.low[0x45B78] = 0
    elif bad == 'frame': f.sram[FRAME_SP - 0x40000000 + 0x44] ^= 1
    elif bad == 'copied-code': f.sram[0x3220] ^= 1
    else:
        original = f.owner._read
        f.owner._read = lambda a, n: bytes(n) if a == 0x080D8E20 else original(a, n)
    f.owner.enabled = True
    before = f.owner.snapshot()
    with pytest.raises((Trap, ValueError)): f.owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('bad', ['register', 'flags', 'pc', 'frame', 'parent'])
def test_continuation_guards_prevent_unknown_bits_escaping(f, bad):
    admit(f)
    f.regs[15], f.regs[1] = PATH[0], REPRESENTATIVE
    pc, flags = PATH[0], 0x20000033
    if bad == 'register': f.regs[1] = 0
    elif bad == 'flags': flags = 0x60000033
    elif bad == 'pc': pc += 2
    elif bad == 'frame': f.sram[FRAME_SP - 0x40000000] ^= 1
    else: f.off['completed'] = False
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        f.owner.observe_instruction(pc, r0=f.regs[0], r1=f.regs[1], r2=f.regs[2],
            cpsr=flags, sp=f.regs[13])
    assert f.owner.snapshot() == before


def test_pending_path_permits_no_store_and_later_reads_delegate_strictly(f):
    admit(f)
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.observe_guest_write(0x100, 4, 0, pc=PATH[0])
    with pytest.raises(Trap): f.owner.write_override(ADDRESS, 2, 0, pc=PATH[0])
    assert f.owner.snapshot() == before
    assert f.owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP) is None


def test_actual_native_eight_pc_path_preserves_all_memory_and_pending_history(f):
    cpu = native_cpu(f)
    owner = OpaqueShutdownAnalogPowerRead(f.image, **dict(f.kwargs,
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n]), enabled=True))
    before, reads, writes, path = parents(f), [], [], []
    def read(cpu, offset, width, user):
        pc = cpu.reg_read(REGS[15]); reads.append((0x80500000 + offset, width, pc))
        return owner.read_override(0x80500000 + offset, width, pc=pc,
            sp=cpu.reg_read(REGS[13]), r2=cpu.reg_read(REGS[2]))
    def write(cpu, access, address, width, value, user):
        writes.append((address, width, value))
        owner.observe_guest_write(address, width, value, pc=cpu.reg_read(REGS[15]))
    def code(cpu, pc, width, user):
        path.append(pc)
        if owner.sequence_pending:
            owner.observe_instruction(pc, r0=cpu.reg_read(REGS[0]), r1=cpu.reg_read(REGS[1]),
                r2=cpu.reg_read(REGS[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(REGS[13]))
        if pc == PATH[-1]: cpu.emu_stop()
    cpu.mmio_map(0x80500000, 0x1000, read, None, None, None)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write); cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(READ_PC | 1, 0, count=32)
    assert path == [READ_PC, *PATH] and reads == [(ADDRESS, 2, READ_PC)] and writes == []
    assert owner.snapshot()['completed'] and not owner.sequence_pending
    assert (cpu.reg_read(REGS[0]), cpu.reg_read(REGS[1]), cpu.reg_read(arm.UC_ARM_REG_CPSR)) == (1, 0, 0x60000033)
    for address, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
        assert bytes(cpu.mem_read(address, len(data))) == bytes(data)
    assert parents(f) == before and f.word == 255
    snapshot = owner.snapshot()
    assert owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP) is None
    assert owner.snapshot() == snapshot


def test_all_2048_unknown_upper_patterns_have_identical_native_path_and_registers(f):
    """Arithmetic proof over an isolated native CPU, never a physical input claim."""
    cpu = native_cpu(f)
    source, path, paths, outcomes, writes = {'word': 31}, [], set(), set(), []
    def read(cpu, offset, width, user):
        assert (offset, width) == (0x208, 2)
        return source['word']
    def code(cpu, pc, width, user):
        path.append(pc)
        if pc == PATH[-1]: cpu.emu_stop()
    cpu.mmio_map(0x80500000, 0x1000, read, None, None, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda cpu, access, a, n, v, user: writes.append((a, n, v)))
    for upper in range(2048):
        source['word'] = upper << 5 | KNOWN_MASK
        path.clear(); cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
        for register, value in zip(REGS, f.regs): cpu.reg_write(register, value)
        cpu.emu_start(READ_PC | 1, 0, count=32)
        paths.add(tuple(path))
        outcomes.add((tuple(cpu.reg_read(r) for r in REGS), cpu.reg_read(arm.UC_ARM_REG_CPSR)))
    assert paths == {tuple([READ_PC, *PATH])} and len(outcomes) == 1 and writes == []
    registers, flags = outcomes.pop()
    assert (registers[0], registers[1], flags) == (1, 0, 0x60000033)
    for address, data in ((0, f.low), (0x40000000, f.sram)):
        assert bytes(cpu.mem_read(address, len(data))) == bytes(data)


@pytest.mark.parametrize('callback', ['shutdown_off_snapshot', 'shutdown_power_snapshot',
    'retirement_receipt', 'stop_register_queue'])
def test_new_provenance_callbacks_are_required(f, callback):
    with pytest.raises(ValueError):
        OpaqueShutdownAnalogPowerRead(f.image, **(f.kwargs | {callback: None}))
