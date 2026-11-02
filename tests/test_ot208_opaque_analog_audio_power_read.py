"""Known low5 AAPDN controls determine one branch; reserved bits stay opaque."""
import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.opaque_analog_audio_power_read import (OpaqueAnalogAudioPowerRead,
    ADDRESS, READ_PC, FRAME_SP, PATH, REPRESENTATIVE, KNOWN_MASK, UNKNOWN_MASK)
from ot208.analog_audio_power_request import AnalogAudioPowerRequest


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def analog_read_evidence():
    image_path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_ANALOG_CONTROL_READ_CHECKPOINT')
    if not image_path or not capture:
        pytest.skip('external unlocked image and complete analog-control read checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return (load_unlocked(image_path)[0].data,
        json.loads((root / 'diagnostic.json').read_text()),
        (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes(),
        {int(key, 16): value for key, value in json.loads((root / 'board-config-authored.json').read_text()).items()})


@pytest.fixture
def analog_read_fixture(analog_read_evidence):
    image, diagnostic, low, sram, backing = analog_read_evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low),
        sram=bytearray(sram), backing=copy.deepcopy(backing),
        regs=diagnostic['registers']['registers'][:],
        analog=copy.deepcopy(diagnostic['analog_audio_power_request']),
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']),
        wt=copy.deepcopy(diagnostic['virtual_wt_stop_service']))
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n],
        analog_power_snapshot=lambda: f.analog, authored_power_word=lambda: f.backing.get(ADDRESS),
        afe_start_snapshot=lambda: f.afe, wt_stop_snapshot=lambda: f.wt)
    f.owner = OpaqueAnalogAudioPowerRead(image, **f.kwargs)
    return f


def admit(f):
    f.owner.enabled = True
    return f.owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP, r2=0)


def native_cpu(f):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image),
                                (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for register, value in zip(REGS, f.regs):
        cpu.reg_write(register, value)
    return cpu


def test_default_disabled_neither_reads_context_nor_supplies_a_word(analog_read_fixture):
    f = analog_read_fixture
    f.owner._read = lambda *a: pytest.fail('disabled owner inspected memory')
    f.owner._regs = lambda *a: pytest.fail('disabled owner inspected registers')
    before = f.owner.snapshot()
    assert f.owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP) is None
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('ready', ['no-analog', 'no-stop', 'missing-owners'])
def test_early_startup_delegates_without_memory_or_register_inspection(analog_read_fixture, ready):
    f = analog_read_fixture
    f.owner.enabled = True
    if ready == 'no-analog': f.analog.update(mcu_power_requests=0, pending_analog_power_request=False)
    elif ready == 'no-stop': f.wt.update(native_state2_observed=False)
    else: f.owner._analog, f.owner._wt = lambda: None, lambda: None
    f.owner._read = lambda *a: pytest.fail('unready owner inspected memory')
    f.owner._regs = lambda *a: pytest.fail('unready owner inspected registers')
    before = f.owner.snapshot()
    assert f.owner.read_override(ADDRESS, 2, pc=0x08184500, sp=0) is None
    assert f.owner.snapshot() == before


def test_only_documented_known_nonzero_bits_are_published_as_an_opaque_representative(analog_read_fixture):
    f = analog_read_fixture
    before = bytes(f.low), bytes(f.sram), copy.deepcopy(f.backing)
    assert admit(f) == REPRESENTATIVE == 0x1F
    state = f.owner.snapshot()
    assert state['known_mask'] == KNOWN_MASK and state['unknown_mask'] == UNKNOWN_MASK
    assert state['sequence_pending'] and not state['completed']
    assert (bytes(f.low), bytes(f.sram), f.backing) == before
    assert f.backing[ADDRESS] == 0xFF


@pytest.mark.parametrize('width', [True, 1, 4])
def test_width_must_be_the_exact_native_halfword(analog_read_fixture, width):
    f = analog_read_fixture
    f.owner.enabled = True
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, width, pc=READ_PC, sp=FRAME_SP)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('kwargs', [dict(pc=READ_PC + 2, sp=FRAME_SP),
                                  dict(pc=READ_PC, sp=FRAME_SP + 4),
                                  dict(pc=READ_PC, sp=FRAME_SP, r2=True)])
def test_other_native_access_contexts_are_not_admitted(analog_read_fixture, kwargs):
    f = analog_read_fixture
    f.owner.enabled = True
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, **kwargs)
    assert not f.owner.snapshot()['issued']


@pytest.mark.parametrize('change', [
    lambda f: f.regs.__setitem__(0, 0),
    lambda f: f.regs.__setitem__(1, ADDRESS),
    lambda f: f.regs.__setitem__(2, 1),
    lambda f: f.regs.__setitem__(4, 0x45BAC),
    lambda f: f.regs.__setitem__(5, 0),
    lambda f: f.regs.__setitem__(6, 1),
    lambda f: f.regs.__setitem__(15, READ_PC + 2),
    lambda f: f.backing.__setitem__(ADDRESS, 0),
    lambda f: f.backing.__setitem__(ADDRESS, 0x1F),
    lambda f: f.analog.update(documented_rw_control_mask=0xFFFF),
    lambda f: f.analog['captured_request'].update(value=0),
    lambda f: f.analog['captured_request'].update(width=True),
    lambda f: f.afe.update(pending_engine_request=False),
    lambda f: f.afe.update(shared_operation_bus_word=0),
    lambda f: f.wt.update(issued_notifications=8),
    lambda f: f.wt.update(completed_native_tick_events=6),
    lambda f: f.wt.update(invalidating_stop_write={'pc': 0}),
    lambda f: f.wt['captured_pending_vbi839'].update(value=0x838),
    lambda f: f.wt['captured_native_control3'].update(value=0),
    lambda f: f.low.__setitem__(0x45B77, 1),
    lambda f: f.low.__setitem__(0x45B78, 0),
    lambda f: f.low.__setitem__(0x45BB0, 1),
    lambda f: f.low.__setitem__(0x45BB8, 1),
    lambda f: f.sram.__setitem__(FRAME_SP - 0x40000000 + 0x24, 0),
    lambda f: f.sram.__setitem__(FRAME_SP - 0x40000000 + 0x44, 0),
    lambda f: f.sram.__setitem__(0x3220, f.sram[0x3220] ^ 1),
])
def test_altered_native_or_pending_output_provenance_cannot_supply_a_value(analog_read_fixture, change):
    f = analog_read_fixture
    change(f)
    before = f.owner.snapshot()
    with pytest.raises(Trap): admit(f)
    # Only the explicit test enable changes; no opaque-read credit is consumed.
    assert f.owner.snapshot() == dict(before, enabled=True)


@pytest.mark.parametrize('kind', ['register', 'flags', 'pc', 'frame', 'parent'])
def test_wrong_continuation_stops_before_unknown_bits_can_escape(analog_read_fixture, kind):
    f = analog_read_fixture
    admit(f)
    f.regs[15], f.regs[1] = PATH[0], REPRESENTATIVE
    pc, flags = PATH[0], 0x20000033
    if kind == 'register': f.regs[1] = 0
    elif kind == 'flags': flags = 0x60000033
    elif kind == 'pc': pc += 2
    elif kind == 'frame': f.sram[FRAME_SP - 0x40000000] ^= 1
    else: f.backing[ADDRESS] = 0
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        f.owner.observe_instruction(pc, r0=f.regs[0], r1=f.regs[1], r2=f.regs[2],
            cpsr=flags, sp=f.regs[13])
    assert f.owner.snapshot() == before


def test_any_store_in_the_pending_known_nonzero_path_is_diagnostic(analog_read_fixture):
    f = analog_read_fixture
    admit(f)
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.observe_guest_write(0x100, 4, 0, pc=PATH[0])
    with pytest.raises(Trap): f.owner.write_override(ADDRESS, 2, 0, pc=0)
    assert f.owner.snapshot() == before


def test_actual_native_read_and_complete_clobber_path_preserve_all_memory_and_authored_ff(analog_read_fixture):
    f = analog_read_fixture
    cpu = native_cpu(f)
    kwargs = dict(f.kwargs, memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)
    owner = OpaqueAnalogAudioPowerRead(f.image, **kwargs)
    reads, writes, path = [], [], []
    def read(cpu, offset, width, user):
        address, pc = 0x80500000 + offset, cpu.reg_read(arm.UC_ARM_REG_PC)
        reads.append((address, width, pc))
        return owner.read_override(address, width, pc=pc, sp=cpu.reg_read(arm.UC_ARM_REG_SP),
                                   r2=cpu.reg_read(arm.UC_ARM_REG_R2))
    def write(cpu, access, address, width, value, user):
        writes.append((address, width, value))
        owner.observe_guest_write(address, width, value, pc=cpu.reg_read(arm.UC_ARM_REG_PC))
    def code(cpu, pc, width, user):
        path.append(pc)
        if owner.sequence_pending:
            owner.observe_instruction(pc, r0=cpu.reg_read(REGS[0]), r1=cpu.reg_read(REGS[1]),
                r2=cpu.reg_read(REGS[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(REGS[13]))
        if pc == PATH[-1]: cpu.emu_stop()
    cpu.mmio_map(0x80500000, 0x1000, read, None, None, None)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(READ_PC | 1, 0, count=32)
    assert path == [READ_PC, *PATH]
    assert reads == [(ADDRESS, 2, READ_PC)] and writes == []
    assert owner.snapshot()['completed'] and not owner.sequence_pending
    assert cpu.reg_read(REGS[0]) == 1 and cpu.reg_read(REGS[1]) == 0
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x60000033
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert f.backing[ADDRESS] == 0xFF
    before = owner.snapshot()
    owner.enabled = False
    assert owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP) is None
    old = AnalogAudioPowerRequest(f.image, f.backing, memory_read=f.read,
        registers=lambda n: f.regs[n], afe_start_snapshot=lambda: f.afe,
        vbi_snapshot=lambda: f.diagnostic['vbi_pending_audio_notification'])
    old._request = copy.deepcopy(f.analog['captured_request'])
    with pytest.raises(Trap): old.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP)
    assert owner.snapshot() == dict(before, enabled=False)


def test_all_2048_reserved_combinations_execute_identical_branch_and_converge(analog_read_fixture):
    f, source = analog_read_fixture, {'word': REPRESENTATIVE}
    cpu, paths, outcomes, writes = native_cpu(f), set(), set(), []
    path = []
    def read(cpu, offset, width, user):
        assert (offset, width) == (0x208, 2)
        return source['word']  # Exhaustive mathematical representatives, not recovered readback.
    def code(cpu, pc, width, user):
        path.append(pc)
        if pc == PATH[-1]: cpu.emu_stop()
    cpu.mmio_map(0x80500000, 0x1000, read, None, None, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda cpu, access, a, w, v, user: writes.append((a, w, v)))
    for upper in range(2048):
        source['word'] = (upper << 5) | KNOWN_MASK
        path.clear()
        cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
        for register, value in zip(REGS, f.regs): cpu.reg_write(register, value)
        cpu.emu_start(READ_PC | 1, 0, count=32)
        paths.add(tuple(path))
        outcomes.add((tuple(cpu.reg_read(r) for r in REGS), cpu.reg_read(arm.UC_ARM_REG_CPSR)))
    assert paths == {tuple([READ_PC, *PATH])} and len(outcomes) == 1 and writes == []
    registers, flags = outcomes.pop()
    assert (registers[0], registers[1], flags) == (1, 0, 0x60000033)


@pytest.mark.parametrize('enabled', [0, 1, None, 'yes'])
def test_enable_requires_a_boolean(analog_read_fixture, enabled):
    f = analog_read_fixture
    with pytest.raises(ValueError): OpaqueAnalogAudioPowerRead(f.image, **f.kwargs, enabled=enabled)


def test_other_addresses_delegate_and_bad_image_identity_is_rejected(analog_read_fixture):
    f = analog_read_fixture
    f.owner.enabled = True
    assert f.owner.read_override(0x80500204, 2, pc=0, sp=0) is None
    assert not f.owner.write_override(0x80500204, 2, 0, pc=0)
    with pytest.raises(ValueError): OpaqueAnalogAudioPowerRead(b'not firmware', **f.kwargs)
