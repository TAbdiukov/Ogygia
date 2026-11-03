"""Actual native AAPDN buffer-control clear, with reserved upper11 opaque."""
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
from ot208.afe_config import AFEConfiguration
from ot208.analog_audio_power_request import AnalogAudioPowerRequest
from ot208.opaque_analog_audio_power_low2_clear import (OpaqueAnalogAudioPowerLow2Clear,
    ADDRESS, READ_PC, STORE_PC, FRAME_SP, PATH, KNOWN_MASK, UNKNOWN_MASK)


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def low2_evidence():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_ANALOG_LOW2_CLEAR_CHECKPOINT')
    if not image or not capture:
        pytest.skip('external unlocked image and complete second analog-control checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return (load_unlocked(image)[0].data, json.loads((root / 'diagnostic.json').read_text()),
        (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes(),
        {int(k, 16): v for k, v in json.loads((root / 'board-config-authored.json').read_text()).items()},
        json.loads((root / 'opaque-analog-read-snapshot.json').read_text()))


@pytest.fixture
def low2_fixture(low2_evidence):
    image, diagnostic, low, sram, backing, first = low2_evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        backing=copy.deepcopy(backing), first=copy.deepcopy(first),
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']),
        wt=copy.deepcopy(diagnostic['virtual_wt_stop_service']), regs=diagnostic['registers']['registers'][:])
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])
    f.read = read
    f.analog = AnalogAudioPowerRequest(image, f.backing, memory_read=read,
        registers=lambda n: f.regs[n], afe_start_snapshot=lambda: f.afe,
        vbi_snapshot=lambda: diagnostic['vbi_pending_audio_notification'], enabled=True)
    f.analog._request = copy.deepcopy(diagnostic['analog_audio_power_request']['captured_request'])
    assert f.analog.snapshot() == diagnostic['analog_audio_power_request']
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n],
        analog_power_snapshot=f.analog.snapshot, authored_power_word=lambda: f.backing.get(ADDRESS),
        first_read_snapshot=lambda: f.first, afe_start_snapshot=lambda: f.afe,
        wt_stop_snapshot=lambda: f.wt, record_partial_clear=f.analog.record_partial_low2_clear)
    f.owner = OpaqueAnalogAudioPowerLow2Clear(image, **f.kwargs)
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
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    return cpu


def run_native(f, *, owner=None, stop=PATH[-1], global_first=True):
    cpu, reads, writes, path = native_cpu(f), [], [], []
    kwargs = dict(f.kwargs, memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)
    policy = owner or OpaqueAnalogAudioPowerLow2Clear(f.image, **kwargs)
    def read(cpu, offset, width, user):
        pc = cpu.reg_read(REGS[15])
        reads.append((0x80500000 + offset, width, pc))
        return policy.read_override(0x80500000 + offset, width, pc=pc,
            sp=cpu.reg_read(REGS[13]), r2=cpu.reg_read(REGS[2]))
    def write(cpu, offset, width, value, user):
        address, pc = 0x80500000 + offset, cpu.reg_read(REGS[15])
        assert policy.write_override(address, width, value, pc=pc, sp=cpu.reg_read(REGS[13]))
        writes.append((address, width, value, pc))
        if not global_first: policy.observe_guest_write(address, width, value, pc=pc)
    def global_write(cpu, access, address, width, value, user):
        if global_first: policy.observe_guest_write(address, width, value, pc=cpu.reg_read(REGS[15]))
    def code(cpu, pc, width, user):
        path.append(pc)
        if policy.sequence_pending:
            policy.observe_instruction(pc, r0=cpu.reg_read(REGS[0]), r1=cpu.reg_read(REGS[1]),
                r2=cpu.reg_read(REGS[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(REGS[13]))
        if pc == stop: cpu.emu_stop()
    cpu.mmio_map(0x80500000, 0x1000, read, None, write, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, global_write)
    cpu.emu_start(READ_PC | 1, 0, count=64)
    return cpu, policy, reads, writes, path


def test_disabled_and_predecessor_unready_delegation_never_inspect_guest(low2_fixture):
    f = low2_fixture
    f.owner._read = lambda *args: pytest.fail('disabled owner inspected RAM')
    f.owner._regs = lambda *args: pytest.fail('disabled owner inspected registers')
    before = f.owner.snapshot()
    assert f.owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP) is None
    assert f.owner.snapshot() == before
    f.owner.enabled = True
    f.first['completed'] = False
    assert f.owner.read_override(ADDRESS, 2, pc=0x080D8EE8, sp=0x40005C14) is None
    assert not f.owner.snapshot()['issued']


def test_admission_keeps_ff_history_and_shared_word_until_actual_store(low2_fixture):
    f = low2_fixture
    before = bytes(f.low), bytes(f.sram), copy.deepcopy(f.backing), f.analog.snapshot()
    assert admit(f) == 0x1F
    assert f.owner.snapshot()['known_mask'] == KNOWN_MASK
    assert f.owner.snapshot()['unknown_mask'] == UNKNOWN_MASK
    assert (bytes(f.low), bytes(f.sram), f.backing, f.analog.snapshot()) == before


@pytest.mark.parametrize('width', [True, 1, 4, 2.0])
def test_exact_halfword_width_is_required(low2_fixture, width):
    f = low2_fixture
    f.owner.enabled = True
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, width, pc=READ_PC, sp=FRAME_SP)
    assert not f.owner.snapshot()['issued']


@pytest.mark.parametrize('changes', [dict(pc=READ_PC + 2, sp=FRAME_SP),
    dict(pc=READ_PC, sp=FRAME_SP + 4), dict(pc=READ_PC, sp=FRAME_SP, r2=True)])
def test_other_native_read_contexts_are_rejected(low2_fixture, changes):
    f = low2_fixture
    f.owner.enabled = True
    with pytest.raises(Trap): f.owner.read_override(ADDRESS, 2, **changes)


@pytest.mark.parametrize('change', [
    lambda f: f.regs.__setitem__(1, ADDRESS), lambda f: f.regs.__setitem__(4, 0x45BAC),
    lambda f: f.regs.__setitem__(5, 0), lambda f: f.regs.__setitem__(6, 1),
    lambda f: f.regs.__setitem__(7, 1), lambda f: f.regs.__setitem__(14, 0),
    lambda f: f.regs.__setitem__(15, READ_PC + 2),
    lambda f: f.backing.__setitem__(ADDRESS, 0x1F), lambda f: f.backing.__setitem__(ADDRESS, 0),
    lambda f: f.first.update(known_mask=0xFFFF), lambda f: f.first.update(sequence_pending=True),
    lambda f: f.afe.update(pending_engine_request=False), lambda f: f.wt.update(native_state2_observed=False),
    lambda f: f.wt.update(issued_notifications=8),
    lambda f: f.wt['captured_native_control3'].update(value=2),
    lambda f: f.low.__setitem__(0x45B78, 0), lambda f: f.low.__setitem__(0x45BB0, 1),
    lambda f: f.low.__setitem__(0x45BB8, 1), lambda f: f.low.__setitem__(0x45B80, 0),
    lambda f: f.sram.__setitem__(FRAME_SP - 0x40000000 + 0x34, 0),
])
def test_changed_native_or_parent_provenance_cannot_supply_a_value(low2_fixture, change):
    f = low2_fixture
    change(f)
    before = copy.deepcopy(f.owner.snapshot()), f.analog.snapshot(), dict(f.backing)
    with pytest.raises(Trap): admit(f)
    assert (f.owner.snapshot(), f.analog.snapshot(), f.backing) == (dict(before[0], enabled=True), *before[1:])


@pytest.mark.parametrize('global_first', [True, False])
def test_actual_native_read_echo_and_clobber_preserve_unknown_bits_and_all_ordinary_memory(low2_fixture, global_first):
    f = low2_fixture
    parents = copy.deepcopy((f.first, f.afe, f.wt))
    original = f.analog.snapshot()
    cpu, owner, reads, writes, path = run_native(f, global_first=global_first)
    assert path == [READ_PC, *PATH]
    assert reads == [(ADDRESS, 2, READ_PC)] and writes == [(ADDRESS, 2, 0x1C, STORE_PC)]
    assert owner.snapshot()['completed'] and not owner.sequence_pending
    assert owner.snapshot()['known_mask'] == 0x1F and owner.snapshot()['unknown_mask'] == 0xFFE0
    assert f.backing[ADDRESS] == 0x1C
    state = f.analog.snapshot()
    assert state['captured_request'] == original['captured_request']
    assert state['pending_analog_power_request'] and state['mcu_power_requests'] == 1
    assert state['captured_partial_low2_clear']['source_known_value'] == 0x1F
    assert state['partial_control_word'] == dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0)
    assert tuple(cpu.reg_read(REGS[n]) for n in range(4)) == (ADDRESS, 0x80500200, 3, FRAME_SP)
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x80000033
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (f.first, f.afe, f.wt) == parents
    owner.enabled = f.analog.enabled = False
    assert owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP) is None
    assert not owner.write_override(ADDRESS, 2, 0, pc=0)
    passive = AFEConfiguration(f.backing)
    for action in (lambda: f.analog.read_override(ADDRESS, 2),
                   lambda: f.analog.write_override(ADDRESS, 2, 0, pc=0x080D8EAA),
                   lambda: passive.read_override(ADDRESS, 2),
                   lambda: passive.write_override(ADDRESS, 2, 0),
                   lambda: f.analog.record_partial_low2_clear()):
        with pytest.raises(Trap): action()
    assert f.backing[ADDRESS] == 0x1C


def test_all_2048_unknown_reserved_values_echo_only_to_same_word_and_converge(low2_fixture):
    f, source = low2_fixture, {'word': 0x1F}
    cpu, paths, outcomes, path, writes = native_cpu(f), set(), set(), [], []
    def read(cpu, offset, width, user):
        assert (offset, width) == (0x208, 2)
        return source['word']  # Mathematical representatives, not physical readback.
    def write(cpu, offset, width, value, user):
        writes.append((offset, width, value, cpu.reg_read(REGS[15])))
    def code(cpu, pc, width, user):
        path.append(pc)
        if pc == PATH[-1]: cpu.emu_stop()
    cpu.mmio_map(0x80500000, 0x1000, read, None, write, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    for upper in range(2048):
        source['word'] = (upper << 5) | 0x1F
        path.clear()
        writes.clear()
        cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
        for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
        cpu.emu_start(READ_PC | 1, 0, count=32)
        assert writes == [(0x208, 2, source['word'] & 0xFFFC, STORE_PC)]
        paths.add(tuple(path))
        outcomes.add((tuple(cpu.reg_read(r) for r in REGS), cpu.reg_read(arm.UC_ARM_REG_CPSR)))
    assert paths == {tuple([READ_PC, *PATH])} and len(outcomes) == 1
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert f.backing[ADDRESS] == 0xFF and 'partial_control_word' not in f.analog.snapshot()


@pytest.mark.parametrize('kind', ['register', 'flags', 'pc', 'frame', 'parent', 'backing', 'code'])
def test_changed_pending_sequence_fails_before_partial_publication(low2_fixture, kind):
    f = low2_fixture
    admit(f)
    f.regs[0], f.regs[15] = 0x1F, PATH[0]
    pc, flags = PATH[0], 0x60000033
    if kind == 'register': f.regs[0] = 0
    elif kind == 'flags': flags = 0x33
    elif kind == 'pc': pc += 2
    elif kind == 'frame': f.sram[FRAME_SP - 0x40000000] ^= 1
    elif kind == 'parent': f.wt['issued_notifications'] = 8
    elif kind == 'backing': f.backing[ADDRESS] = 0
    else:
        original = f.owner._read
        f.owner._read = lambda a, s: b'\0' * s if a == 0x0818427C else original(a, s)
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.observe_instruction(pc, r0=f.regs[0], r1=f.regs[1],
        r2=f.regs[2], cpsr=flags, sp=FRAME_SP)
    assert f.owner.snapshot() == before and 'partial_control_word' not in f.analog.snapshot()


@pytest.mark.parametrize('kind', ['ordinary', 'wrong-port', 'wrong-width', 'wrong-value', 'wrong-pc'])
def test_early_or_other_store_cannot_author_unknown_bits_to_memory(low2_fixture, kind):
    f = low2_fixture
    admit(f)
    address, size, value, pc = ADDRESS, 2, 0x1C, STORE_PC
    if kind == 'ordinary': address = 0x100
    elif kind == 'wrong-port': address += 4
    elif kind == 'wrong-width': size = 4
    elif kind == 'wrong-value': value = 0
    else: pc += 2
    before = f.owner.snapshot(), f.analog.snapshot(), dict(f.backing)
    with pytest.raises(Trap): f.owner.observe_guest_write(address, size, value, pc=pc)
    with pytest.raises(Trap): f.owner.write_override(address, size, value, pc=pc, sp=FRAME_SP)
    assert (f.owner.snapshot(), f.analog.snapshot(), f.backing) == before


@pytest.mark.parametrize('changes', [dict(value=True), dict(value=0), dict(value=0xFF), dict(pc=STORE_PC + 2)])
def test_authoritative_partial_record_rejects_other_values_and_pcs(low2_fixture, changes):
    f = low2_fixture
    before = f.analog.snapshot(), dict(f.backing)
    with pytest.raises(Trap): f.analog.record_partial_low2_clear(**changes)
    assert (f.analog.snapshot(), f.backing) == before


@pytest.mark.parametrize('changes', [dict(address=ADDRESS + 4), dict(width=True), dict(width=4),
                                    dict(value=0), dict(value=0xFF), dict(pc=STORE_PC + 2)])
def test_actual_store_boundary_rejects_any_other_echo_without_publication(low2_fixture, changes):
    f = low2_fixture
    cpu, owner, _, writes, _ = run_native(f, stop=STORE_PC)
    assert writes == [] and owner.sequence_pending
    arguments = dict(address=ADDRESS, width=2, value=0x1C, pc=STORE_PC, sp=FRAME_SP)
    arguments.update(changes)
    before = owner.snapshot(), f.analog.snapshot(), dict(f.backing)
    with pytest.raises(Trap): owner.write_override(**arguments)
    assert (owner.snapshot(), f.analog.snapshot(), f.backing) == before


@pytest.mark.parametrize('missing', ['Board', 'global'])
def test_both_real_store_observations_are_required_before_continuation(low2_fixture, missing):
    f = low2_fixture
    cpu, owner, _, _, _ = run_native(f, stop=STORE_PC)
    if missing == 'Board': owner.observe_guest_write(ADDRESS, 2, 0x1C, pc=STORE_PC)
    else: assert owner.write_override(ADDRESS, 2, 0x1C, pc=STORE_PC, sp=FRAME_SP)
    cpu.reg_write(REGS[15], 0x081842BE)
    before = owner.snapshot()
    with pytest.raises(Trap, match='both Board and global'):
        owner.observe_instruction(0x081842BE, r0=0x1C, r1=0x80500200, r2=3, cpsr=0x33, sp=FRAME_SP)
    assert owner.snapshot() == before


def test_duplicate_store_observations_cannot_replace_or_replay_the_original_request(low2_fixture):
    f = low2_fixture
    cpu, owner, _, _, _ = run_native(f, stop=STORE_PC)
    assert owner.write_override(ADDRESS, 2, 0x1C, pc=STORE_PC, sp=FRAME_SP)
    owner.observe_guest_write(ADDRESS, 2, 0x1C, pc=STORE_PC)
    before = owner.snapshot(), f.analog.snapshot(), dict(f.backing)
    with pytest.raises(Trap): owner.write_override(ADDRESS, 2, 0x1C, pc=STORE_PC, sp=FRAME_SP)
    with pytest.raises(Trap): owner.observe_guest_write(ADDRESS, 2, 0x1C, pc=STORE_PC)
    assert (owner.snapshot(), f.analog.snapshot(), f.backing) == before


def test_partial_publication_keeps_unrelated_parent_history_frozen(low2_fixture):
    f = low2_fixture
    cpu, owner, _, _, _ = run_native(f, stop=STORE_PC)
    real_record = owner._record
    def changed_parent(**arguments):
        real_record(**arguments)
        f.wt['virtual_inputs'][0]['device_tick'] += 1
    owner._record = changed_parent
    with pytest.raises(Trap, match='history changed'):
        owner.observe_guest_write(ADDRESS, 2, 0x1C, pc=STORE_PC)
    assert not owner.snapshot()['completed']
    assert f.analog.snapshot()['captured_request']['value'] == 0xFF


@pytest.mark.parametrize('enabled', [0, 1, None, 'yes'])
def test_typed_constructor_and_image_identity(low2_fixture, enabled):
    f = low2_fixture
    with pytest.raises(ValueError): OpaqueAnalogAudioPowerLow2Clear(f.image, **f.kwargs, enabled=enabled)


def test_other_ports_delegate_and_invalid_images_or_callbacks_are_rejected(low2_fixture):
    f = low2_fixture
    f.owner.enabled = True
    assert f.owner.read_override(ADDRESS + 4, 2, pc=0, sp=0) is None
    assert not f.owner.write_override(ADDRESS + 4, 2, 0, pc=0)
    with pytest.raises(ValueError): OpaqueAnalogAudioPowerLow2Clear(b'not firmware', **f.kwargs)
    with pytest.raises(ValueError): OpaqueAnalogAudioPowerLow2Clear(f.image, **dict(f.kwargs, record_partial_clear=None))
