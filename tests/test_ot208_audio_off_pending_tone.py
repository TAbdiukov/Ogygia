"""Actual NoSIM AM2 cleanup, with explicitly synthetic malformed-proof cases."""
from collections import deque
from copy import deepcopy, copy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_audio_off_cycle import OpaqueDSPAudioOffCycle, _digest
from ot208 import opaque_audio_off_control as control
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state

REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    fw, root = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SOS_AUDIO_OFF_TONE_RUN')
    if not fw or not root:
        pytest.skip('external image and genuine ToneOn-to-MIDI-off pre-read archive required')
    root = Path(root)
    path = root / 'pre-audio-control2.ppst'
    assert sha256(path.read_bytes()).hexdigest() == 'ed80b8c5afaa4807f35442f0ca7c9888865b17ca16614c9581550fc41ba71e63'
    proof = json.loads((root / 'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == [] and proof['new_contacts'] is False
    profile = OT208Profile(**json.loads((root / 'pre-audio-control2-diagnostic.json').read_text())['settings'])
    return fw, profile, path, load_state(OT208Machine(fw, profile), path)


@pytest.fixture
def f(actual):
    m = actual[3]
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)),
        regs=[m.cpu.reg(n) for n in range(16)], flags=m.cpu.cpsr,
        stop=deepcopy(m.audio_runtime_epochs.active.stop.snapshot()),
        prior=[deepcopy(fn()) for fn in m.audio_runtime_epochs.active.off._prior])
    f.authority = copy(m.board.sherif)
    for name in ('_words', '_known_masks', 'counts', 'seed_sources'):
        setattr(f.authority, name, deepcopy(getattr(m.board.sherif, name)))
    f.authority.recent = deque(deepcopy(m.board.sherif.recent), maxlen=m.board.sherif.recent.maxlen)
    def read(address, size):
        for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address-base:address-base+size])
        pytest.fail('ordinary proof attempted a functional MMIO read')
    f.kwargs = dict(cycle_serial=12, memory_read=read, registers=lambda n: f.regs[n],
        sherif_snapshot=f.authority.snapshot, word_known_mask=f.authority.word_known_mask,
        record_partial=lambda value, pc: f.authority.record_audio_ctrl2_cycle_clear(
            value, pc=pc, cycle_serial=12, request_sha256=_digest(f.stop['request'])),
        stop_snapshot=lambda: f.stop, prior_clear_snapshots=tuple(lambda i=i: f.prior[i] for i in range(11)))
    f.owner = OpaqueDSPAudioOffCycle(f.image, **f.kwargs, enabled=True)
    return f


def issue(f, **changes):
    return f.owner.read_override(**(dict(address=control.ADDRESS, width=2, pc=control.READ_PC,
        sp=f.regs[13], r2=f.regs[2]) | changes))


def test_disabled_actor_cannot_inspect_or_credit_new_branch(f):
    f.owner.enabled = False
    f.owner._read = lambda *args: pytest.fail('disabled actor read guest memory')
    before = f.owner.snapshot()
    assert issue(f) is None and f.owner.snapshot() == before


@pytest.mark.parametrize('kind', ['width', 'pc', 'r1', 'r2', 'lr', 'frame', 'am', 'flag', 'cursor',
    'missing-tone', 'missing-state', 'state-value', 'state-time', 'state-frame', 'admission',
    'request-join', 'program-join', 'code-hash', 'live-code', 'fake839', 'dequeue', 'prior', 'mask', 'counter'])
def test_synthetic_changed_native_proof_cannot_publish_clear(f, kind):
    args = {}
    tone = f.stop['pending_native_tone_on']
    if kind == 'width': args['width'] = 4
    elif kind == 'pc': args['pc'] = control.READ_PC + 2
    elif kind == 'r1': f.regs[1] = 0x45B74
    elif kind == 'r2': f.regs[2] -= 1
    elif kind == 'lr': f.regs[14] = 0x080D9853
    elif kind == 'frame': f.sram[f.regs[13] - 0x40000000 + 4] ^= 2
    elif kind == 'am': f.low[control.AM_BASE] = 0
    elif kind == 'flag': f.low[control.FLAG_ADDRESS] = 1
    elif kind == 'cursor': f.low[control.AM_BASE + 12] -= 1
    elif kind == 'missing-tone': f.stop.pop('pending_native_tone_on')
    elif kind == 'missing-state': tone['state_commit'] = None
    elif kind == 'state-value': tone['state_store']['value'] = 0x10
    elif kind == 'state-time': tone['state_commit']['device_tick'] = 0
    elif kind == 'state-frame': tone['state_store']['sp'] += 4
    elif kind == 'admission': tone['admission']['evidence_sha256'] = '0' * 64
    elif kind == 'request-join': f.stop['request']['pending_tone_on_admission_sha256'] = '0' * 64
    elif kind == 'program-join': tone['admission']['programming_parent_sha256'] = '0' * 64
    elif kind == 'code-hash': tone['admission']['native_code_sha256'][0] = '0' * 64
    elif kind == 'live-code': f.image = f.image[:0x184E04] + bytes([f.image[0x184E04] ^ 1]) + f.image[0x184E05:]
    elif kind == 'fake839': f.stop['captured_pending_vbi839'] = dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844)
    elif kind == 'dequeue': f.stop['native_shutdown_dequeue']['cursor'] -= 1
    elif kind == 'prior': f.prior[-1]['completed'] = False
    elif kind == 'mask': f.authority._known_masks[control.ADDRESS] = 0xFFFF
    else: f.authority.counts['audio_ctrl2_cycle_clears'] += 1
    before = deepcopy(f.authority.snapshot())
    try:
        result = issue(f, **args)
    except Trap:
        pass
    else:
        assert result is None
    assert f.owner.snapshot()['issued'] is False and f.authority.snapshot() == before


@pytest.mark.parametrize('global_first', [False, True])
def test_actual_native_nine_instructions_keep_tone_and_unknown14(f, global_first):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image), (0x58000000, bytes(0x1000))):
        cpu.mem_map(base, len(data)); cpu.mem_write(base, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.flags)
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = OpaqueDSPAudioOffCycle(f.image, **(f.kwargs | dict(memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]))), enabled=True)
    old = deepcopy((f.stop, f.prior)); authority = deepcopy(f.authority.snapshot()); writes = []
    def read(cpu, kind, address, size, value, user):
        assert owner.read_override(address, size, pc=cpu.reg_read(REGS[15]),
            sp=cpu.reg_read(REGS[13]), r2=cpu.reg_read(REGS[2])) == 0
        cpu.mem_write(address, b'\0\0')
    def write(cpu, kind, address, size, value, user):
        pc, sp = cpu.reg_read(REGS[15]), cpu.reg_read(REGS[13]); writes.append((address, size, value, pc))
        board = lambda: owner.write_override(address, size, value, pc=pc, sp=sp)
        global_store = lambda: owner.observe_guest_write(address, size, value, pc=pc)
        if global_first: global_store(); assert board()
        else: assert board(); global_store()
    def code(cpu, pc, size, user):
        if owner.sequence_pending:
            owner.observe_instruction(pc, r0=cpu.reg_read(REGS[0]), r1=cpu.reg_read(REGS[1]),
                r2=cpu.reg_read(REGS[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(REGS[13]))
        if pc == control.PATH[-1]: cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=control.ADDRESS, end=control.ADDRESS+1)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write); cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(control.READ_PC | 1, 0, count=20)
    assert owner.snapshot()['completed'] and writes == [(control.ADDRESS, 2, 0, control.STORE_PC)]
    assert (f.stop, f.prior) == old
    assert bytes(cpu.mem_read(0, len(f.low))) == f.low and bytes(cpu.mem_read(0x40000000, len(f.sram))) == f.sram
    assert cpu.reg_read(REGS[1]) == 2 and cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x20000033
    assert f.authority.snapshot()['full_known_words_sha256'] == authority['full_known_words_sha256']
    assert f.authority.snapshot()['counts']['audio_ctrl2_cycle_clears'] == 9
    assert f.authority.word_known_mask(control.ADDRESS) == 3
    with pytest.raises(Trap, match='unknown bits'): f.authority.read_override(control.ADDRESS, 2)


def test_all16384_unknown_upper_patterns_converge_before_native_branch(f):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image), (0x58000000, bytes(0x1000))):
        cpu.mem_map(base, len(data)); cpu.mem_write(base, bytes(data))
    final = None
    for upper in range(16384):
        value = upper << 2
        cpu.mem_write(control.ADDRESS, value.to_bytes(2, 'little'))
        cpu.reg_write(arm.UC_ARM_REG_CPSR, f.flags)
        for reg, word in zip(REGS, f.regs): cpu.reg_write(reg, word)
        cpu.emu_start(control.READ_PC | 1, control.PATH[-1], count=20)
        current = tuple(cpu.reg_read(reg) for reg in REGS), cpu.reg_read(arm.UC_ARM_REG_CPSR)
        if final is None: final = current
        assert current == final and bytes(cpu.mem_read(control.ADDRESS, 2)) == value.to_bytes(2, 'little')
    assert final[0][1] == 2 and final[1] == 0x20000033
    assert bytes(cpu.mem_read(0, len(f.low))) == f.low and bytes(cpu.mem_read(0x40000000, len(f.sram))) == f.sram


def test_installed_actual_clear_and_normal_wholegraph_keep_all_prior_histories(actual, tmp_path):
    from tests.ot208_state_comparison import compare
    fw, profile, path, _ = actual
    m = load_state(OT208Machine(fw, profile), path)
    before = deepcopy(m.audio_runtime_epochs.active.stop.snapshot())
    from unicorn import UC_HOOK_CODE
    def stop(uc, pc, width, user):
        if m.pending is None: m.pending = ('stop', 'native_tone_clear_complete'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=control.PATH[-1], end=control.PATH[-1])
    try:
        assert m.run(1, quantum=30) == 'native_tone_clear_complete'
    finally: m.uc.hook_del(hook)
    assert m.audio_runtime_epochs.active.off.snapshot()['completed'] is True
    assert m.audio_runtime_epochs.active.stop.snapshot() == before
    assert m.native_key_event_count == 20 and not m.keypad.pressed
    assert (m.cpu.reg(1), m.cpu.cpsr) == (2, 0x20000033)
    target = tmp_path / 'native-tone-audio-clear.ppst'; save_state(m, target)
    clone = load_state(OT208Machine(fw, profile), target)
    assert compare(m, clone)['equal']
