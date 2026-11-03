"""Genuine resource99 low2 boundary with detached publication test doubles.

All upper-bit permutations are isolated native arithmetic proofs, never virtual
hardware inputs. The actual archive/history is loaded normally and not repaired.
"""
from copy import copy, deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.shutdown_analog_low2 import OpaqueShutdownAnalogLow2Clear, retained_ff_view
from ot208.opaque_analog_audio_power_low2_clear import (
    ADDRESS, READ_PC, STORE_PC, FRAME_SP, PATH, KNOWN_MASK, UNKNOWN_MASK,
)
from phoneemu.errors import Trap
from phoneemu.savestates import load_state


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    firmware, archive = (os.environ.get(k) for k in ('OT208_UNLOCKED_FIRMWARE', 'OT208_SHUTDOWN_LOW2_STATE'))
    if not firmware or not archive:
        pytest.skip('external unlocked image and genuine resource99 pre-low2 archive required')
    path = Path(archive)
    settings = json.loads(path.with_name('pre-boundary-diagnostic.json').read_text())['settings']
    m = load_state(OT208Machine(firmware, OT208Profile(**settings)), path)
    assert (m.instruction_clock(), m.cpu.reg(15)) == (216871009, READ_PC)
    assert m.opaque_shutdown_analog_power.snapshot()['completed']
    return m


@pytest.fixture
def f(actual):
    # Clone the real authority and every persisted record rather than building
    # a fictional Wood cycle or replacing source histories from diagnostic RAM.
    authority = copy(actual.analog_audio_power_request)
    for key, value in vars(authority).copy().items():
        if not callable(value): setattr(authority, key, deepcopy(value))
    f = SimpleNamespace(image=actual.firmware.data, authority=authority, backing=authority.backing,
        low=bytearray(actual.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(actual.diagnostic_memory_read(0x40000000, 0xA000)),
        regs=[actual.cpu.reg(n) for n in range(16)], cpsr=actual.cpu.cpsr,
        first=deepcopy(actual.opaque_shutdown_analog_power.snapshot()),
        afe=deepcopy(actual.afe_pending_audio_start.snapshot()),
        stop=deepcopy(actual.virtual_shutdown_wt_stop.snapshot()),
        off=deepcopy(actual.opaque_shutdown_audio_off_cycle.snapshot()),
        power=deepcopy(actual.analog_shutdown_audio_ff.snapshot()),
        queue=bytes(actual.virtual_shutdown_wt_stop._register_queue_before))
    def read(address, size):
        for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        pytest.fail('proof attempted an unbounded/device read')
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n],
        analog_power_snapshot=authority.snapshot, authored_power_word=lambda: f.backing.get(ADDRESS),
        first_read_snapshot=lambda: f.first, afe_start_snapshot=lambda: f.afe,
        shutdown_stop_snapshot=lambda: f.stop, shutdown_off_snapshot=lambda: f.off,
        shutdown_power_snapshot=lambda: f.power, stop_register_queue=lambda: f.queue,
        record_partial=authority.record_shutdown_audio_low2)
    f.owner = OpaqueShutdownAnalogLow2Clear(f.image, **f.kwargs)
    assert authority.snapshot() == actual.analog_audio_power_request.snapshot()
    return f


def admit(f):
    f.owner.enabled = True
    return f.owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP, r2=0)


def cpu_for(f):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image)):
        cpu.mem_map(address, len(data)); cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    return cpu


def run_native(f, *, global_first=True, stop=PATH[-1]):
    cpu, reads, writes, path = cpu_for(f), [], [], []
    owner = OpaqueShutdownAnalogLow2Clear(f.image, **dict(f.kwargs,
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n]), enabled=True))
    def read(cpu, offset, width, user):
        pc = cpu.reg_read(REGS[15]); reads.append((0x80500000 + offset, width, pc))
        return owner.read_override(0x80500000 + offset, width, pc=pc,
            sp=cpu.reg_read(REGS[13]), r2=cpu.reg_read(REGS[2]))
    def write(cpu, offset, width, value, user):
        address, pc = 0x80500000 + offset, cpu.reg_read(REGS[15])
        assert owner.write_override(address, width, value, pc=pc, sp=cpu.reg_read(REGS[13]))
        writes.append((address, width, value, pc))
        if not global_first: owner.observe_guest_write(address, width, value, pc=pc)
    def global_write(cpu, access, address, width, value, user):
        if global_first: owner.observe_guest_write(address, width, value, pc=cpu.reg_read(REGS[15]))
    def code(cpu, pc, width, user):
        path.append(pc)
        if owner.sequence_pending:
            owner.observe_instruction(pc, r0=cpu.reg_read(REGS[0]), r1=cpu.reg_read(REGS[1]),
                r2=cpu.reg_read(REGS[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(REGS[13]))
        if pc == stop: cpu.emu_stop()
    cpu.mmio_map(0x80500000, 0x1000, read, None, write, None)
    cpu.hook_add(UC_HOOK_CODE, code); cpu.hook_add(UC_HOOK_MEM_WRITE, global_write)
    cpu.emu_start(READ_PC | 1, 0, count=32)
    return cpu, owner, reads, writes, path


def test_disabled_and_unready_paths_do_not_inspect_or_change_guest(f):
    f.owner._read = lambda *a: pytest.fail('disabled/unready owner inspected RAM')
    f.owner._regs = lambda *a: pytest.fail('disabled/unready owner inspected CPU')
    before = f.owner.snapshot(), f.authority.snapshot(), dict(f.backing)
    assert f.owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP) is None
    assert (f.owner.snapshot(), f.authority.snapshot(), f.backing) == before
    f.owner.enabled = True; f.first['completed'] = False
    assert f.owner.read_override(ADDRESS, 2, pc=0, sp=0) is None
    assert not f.owner.snapshot()['issued']


def test_read_admission_cannot_publish_the_output_before_original_store(f):
    before = f.authority.snapshot(), dict(f.backing), bytes(f.low), bytes(f.sram)
    assert admit(f) == 31
    assert (f.owner.snapshot()['known_mask'], f.owner.snapshot()['unknown_mask']) == (31, 0xFFE0)
    assert (f.authority.snapshot(), f.backing, bytes(f.low), bytes(f.sram)) == before
    assert f.owner.snapshot()['captured_partial_output'] is None


@pytest.mark.parametrize('width', [True, 1, 4, 2.0])
def test_only_native_halfword_read_width_is_supported(f, width):
    f.owner.enabled = True
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, width, pc=READ_PC, sp=FRAME_SP)
    assert not f.owner.snapshot()['issued']


@pytest.mark.parametrize('kwargs', [dict(pc=READ_PC + 2, sp=FRAME_SP),
    dict(pc=READ_PC, sp=FRAME_SP + 4), dict(pc=READ_PC, sp=FRAME_SP, r2=True)])
def test_wrong_read_caller_or_frame_is_diagnostic(f, kwargs):
    f.owner.enabled = True
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, **kwargs)


@pytest.mark.parametrize('bad', ['register', 'caller', 'first', 'stop', 'off', 'ff', 'afe',
    'word', 'source-mask', 'queue', 'am', 'flags', 'ring', 'frame', 'code'])
def test_changed_native_or_source_history_cannot_admit_read(f, bad):
    if bad == 'register': f.regs[1] = ADDRESS
    elif bad == 'caller': f.regs[14] = 0
    elif bad == 'first': f.first['known_mask'] = 0xFFFF
    elif bad == 'stop': f.stop['issued_notifications'] = 8
    elif bad == 'off': f.off['stop_request_sha256'] = '0' * 64
    elif bad == 'ff': f.power['captured_request']['value'] = 0
    elif bad == 'afe': f.afe['pending_engine_request'] = False
    elif bad == 'word': f.backing[ADDRESS] = 0
    elif bad == 'source-mask': f.authority._shutdown_audio_ff = None
    elif bad == 'queue': f.queue = bytes(40)
    elif bad == 'am': f.low[0x45BB8] ^= 1
    elif bad == 'flags': f.low[0x45B78] = 0
    elif bad == 'ring': f.low[0x6B63C] = 3
    elif bad == 'frame': f.sram[FRAME_SP - 0x40000000 + 0x34] ^= 1
    else:
        original = f.owner._read
        f.owner._read = lambda a, n: bytes(n) if a == 0x0818427C else original(a, n)
    f.owner.enabled = True
    before = f.owner.snapshot(), f.authority.snapshot(), dict(f.backing)
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP)
    assert (f.owner.snapshot(), f.authority.snapshot(), f.backing) == before


@pytest.mark.parametrize('global_first', [True, False])
def test_actual_native_thirteen_pc_clear_preserves_all_old_histories_and_unknown_lanes(f, global_first):
    original = f.authority.snapshot()
    parents = deepcopy((f.first, f.afe, f.stop, f.off, f.power, f.queue))
    cpu, owner, reads, writes, path = run_native(f, global_first=global_first)
    assert path == [READ_PC, *PATH]
    assert reads == [(ADDRESS, 2, READ_PC)] and writes == [(ADDRESS, 2, 28, STORE_PC)]
    state = owner.snapshot(); assert state['completed'] and not owner.sequence_pending
    assert state['board_store_validated'] and state['global_store_observed']
    owner.validate_state()
    published = f.authority.snapshot()
    assert published == original | dict(authored_configuration_word=28,
        mcu_shutdown_audio_low2_clears=1, captured_shutdown_audio_low2=state['captured_partial_output'],
        partial_control_word=dict(representative=28, known_mask=31, unknown_mask=0xFFE0))
    assert f.backing[ADDRESS] == 28 and state['unknown_mask'] == 0xFFE0
    assert (f.first, f.afe, f.stop, f.off, f.power, f.queue) == parents
    for address, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image)):
        assert bytes(cpu.mem_read(address, len(data))) == bytes(data)
    assert tuple(cpu.reg_read(REGS[n]) for n in range(4)) == (ADDRESS, 0x80500200, 3, FRAME_SP)
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x80000033
    receipt = owner.historical_ff_authority()
    assert retained_ff_view(published, 28, receipt) == (original, 255)
    receipt['source_analog']['captured_request']['value'] = 0
    assert owner.historical_ff_authority()['source_analog'] == original
    assert owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP) is None
    with pytest.raises(Trap): f.authority.read_override(ADDRESS, 2)


def test_all_2048_reserved_values_echo_to_same_port_and_converge(f):
    """Exhaustive arithmetic fixture, not physical readback or acceptance."""
    cpu, word, paths, outcomes, path, writes = cpu_for(f), {'value': 31}, set(), set(), [], []
    def read(cpu, offset, width, user):
        assert (offset, width) == (0x208, 2)
        return word['value']
    def write(cpu, offset, width, value, user): writes.append((offset, width, value, cpu.reg_read(REGS[15])))
    def code(cpu, pc, width, user):
        path.append(pc)
        if pc == PATH[-1]: cpu.emu_stop()
    cpu.mmio_map(0x80500000, 0x1000, read, None, write, None); cpu.hook_add(UC_HOOK_CODE, code)
    for upper in range(2048):
        word['value'] = upper << 5 | 31
        path.clear(); writes.clear(); cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
        for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
        cpu.emu_start(READ_PC | 1, 0, count=32)
        assert writes == [(0x208, 2, word['value'] & 0xFFFC, STORE_PC)]
        paths.add(tuple(path)); outcomes.add((tuple(cpu.reg_read(r) for r in REGS), cpu.reg_read(arm.UC_ARM_REG_CPSR)))
    assert paths == {tuple([READ_PC, *PATH])} and len(outcomes) == 1
    assert f.backing[ADDRESS] == 255 and 'captured_shutdown_audio_low2' not in f.authority.snapshot()
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)


@pytest.mark.parametrize('bad', ['address', 'width', 'value', 'pc', 'sp'])
def test_exact_original_store_boundary_rejects_other_writes_without_publication(f, bad):
    cpu, owner, _, writes, _ = run_native(f, stop=STORE_PC)
    assert writes == []
    args = dict(address=ADDRESS, width=2, value=28, pc=STORE_PC, sp=FRAME_SP)
    args[bad] = {'address': ADDRESS + 4, 'width': True, 'value': 0, 'pc': STORE_PC + 2, 'sp': FRAME_SP + 4}[bad]
    before = owner.snapshot(), f.authority.snapshot(), dict(f.backing)
    with pytest.raises(Trap): owner.write_override(**args)
    assert (owner.snapshot(), f.authority.snapshot(), f.backing) == before


@pytest.mark.parametrize('missing', ['Board', 'global'])
def test_both_observations_are_required_and_duplicate_store_never_republishes(f, missing):
    cpu, owner, _, _, _ = run_native(f, stop=STORE_PC)
    if missing == 'Board': owner.observe_guest_write(ADDRESS, 2, 28, pc=STORE_PC)
    else: assert owner.write_override(ADDRESS, 2, 28, pc=STORE_PC, sp=FRAME_SP)
    # Explicit malformed-continuation fixture: position this isolated CPU at
    # the next instruction without inventing the missing observer receipt.
    cpu.reg_write(REGS[15], 0x081842BE)
    before = owner.snapshot()
    with pytest.raises(Trap): owner.observe_instruction(0x081842BE,
        r0=28, r1=0x80500200, r2=3, cpsr=0x33, sp=FRAME_SP)
    assert owner.snapshot() == before


def test_duplicate_publication_or_parent_mutation_cannot_rewrite_history(f):
    _, owner, _, _, _ = run_native(f, stop=STORE_PC)
    assert owner.write_override(ADDRESS, 2, 28, pc=STORE_PC, sp=FRAME_SP)
    owner.observe_guest_write(ADDRESS, 2, 28, pc=STORE_PC)
    before = owner.snapshot(), f.authority.snapshot(), dict(f.backing)
    with pytest.raises(Trap): owner.write_override(ADDRESS, 2, 28, pc=STORE_PC, sp=FRAME_SP)
    with pytest.raises(Trap): owner.observe_guest_write(ADDRESS, 2, 28, pc=STORE_PC)
    with pytest.raises(Trap): f.authority.record_shutdown_audio_low2(request=before[0]['captured_partial_output'])
    assert (owner.snapshot(), f.authority.snapshot(), f.backing) == before


@pytest.mark.parametrize('bad', ['width', 'value', 'pc', 'source-sha', 'resource', 'extra'])
def test_authoritative_publisher_rejects_fabricated_or_changed_receipt_atomically(f, bad):
    _, owner, _, _, _ = run_native(f, stop=STORE_PC)
    request = deepcopy(owner._publication)
    if bad == 'width': request['width'] = True
    elif bad == 'value': request['value'] = 0
    elif bad == 'pc': request['pc'] += 2
    elif bad == 'source-sha': request['proof']['source_analog_sha256'] = '0' * 64
    elif bad == 'resource': request['proof']['resource_id'] = 0x1001
    else: request['extra'] = 1
    before = f.authority.snapshot(), dict(f.backing)
    with pytest.raises(Trap): f.authority.record_shutdown_audio_low2(request=request)
    assert (f.authority.snapshot(), f.backing) == before
