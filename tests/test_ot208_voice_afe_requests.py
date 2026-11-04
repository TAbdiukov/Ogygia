"""Explicitly isolated MCU-output fixtures; no voice IRQ/sample/completion."""
from copy import deepcopy
import os
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.variant import load_unlocked
from ot208.voice_afe_requests import VoiceAFERequests, ADDRESS, STORE_PC, CODE_START, CODE_SIZE
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('verified external unlocked image required')
    return load_unlocked(path)[0].data


@pytest.fixture
def f(image):
    f = SimpleNamespace(image=image, backing={ADDRESS: 0}, tick=123)
    f.regs = [1, 1, ADDRESS, 4, 0x45BAC, 1, 0x580002A4, 0, 19, 1,
              0x400054B0, 0x40007BD4, 0x080D9651, 0x40005C24, 0x08184E41, STORE_PC]
    f.read = lambda a, n: image[a - 0x08000000:a - 0x08000000 + n]
    f.owner = VoiceAFERequests(image, f.backing, memory_read=lambda a, n: f.read(a, n),
        registers=lambda n: f.regs[n], device_clock=lambda: f.tick, enabled=True)
    return f


def write(f, **changes):
    values = dict(address=ADDRESS, width=2, value=1, pc=STORE_PC, sp=f.regs[13])
    values.update(changes)
    return f.owner.write_override(**values)


def test_first_actual_store_retains_request_without_a_voice_engine(f):
    before = tuple(f.regs)
    assert write(f) and f.backing[ADDRESS] == 1 and tuple(f.regs) == before
    state = f.owner.snapshot()
    assert state['mcu_voice_requests'] == 1 and state['pending_voice_operation_request'] is True
    assert state['captured_requests'][0]['prior_authored_word'] == 0
    assert 'no8kHz IRQ' in state['engine']
    f.owner.validate_state()


def test_passive_startup_zero_and_unrelated_ports_remain_with_their_existing_owner(f):
    assert write(f, value=0) is False
    assert write(f, address=0x8050010C) is False
    assert f.owner.read_override(ADDRESS, 2) is None
    assert f.owner.snapshot()['mcu_voice_requests'] == 0 and f.backing == {ADDRESS: 0}


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=True), dict(value=2),
    dict(value=True), dict(pc=STORE_PC + 2), dict(sp=0x40005C28)])
def test_bad_native_store_is_atomic(f, changes):
    before = f.owner.snapshot(), deepcopy(f.backing)
    with pytest.raises(Trap): write(f, **changes)
    assert (f.owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('bad', ['r0', 'r1', 'r2', 'pc', 'prior', 'code', 'clock', 'stack'])
def test_invalid_source_cannot_create_request_history(f, bad):
    if bad.startswith('r'): f.regs[int(bad[1:])] ^= 1
    elif bad == 'pc': f.regs[15] += 2
    elif bad == 'prior': f.backing[ADDRESS] = 1
    elif bad == 'code': f.read = lambda a, n: bytes(n)
    elif bad == 'clock': f.tick = True
    else: f.regs[13] = 0x70000000
    before = f.owner.snapshot(), deepcopy(f.backing)
    with pytest.raises(Trap): write(f)
    assert (f.owner.snapshot(), f.backing) == before


def test_replay_stop_and_readback_stay_diagnostic(f):
    write(f)
    before = f.owner.snapshot(), deepcopy(f.backing)
    for changes in ({}, dict(value=0)):
        with pytest.raises(Trap): write(f, **changes)
    with pytest.raises(Trap, match='readback'): f.owner.read_override(ADDRESS, 2)
    assert f.owner.read_override(0x580003B6, 2) is None
    assert (f.owner.snapshot(), f.backing) == before


def test_known_producer_accepts_other_valid_native_return_identity(f):
    f.regs[14] = 0x08012345  # Host ABI fixture, not an executed additional caller.
    assert write(f)
    assert f.owner.snapshot()['captured_requests'][0]['registers'][14] == 0x08012345


def test_snapshot_is_detached(f):
    write(f); view = f.owner.snapshot(); view['captured_requests'][0]['value'] = 7
    assert f.owner.snapshot()['captured_requests'][0]['value'] == 1


@pytest.mark.parametrize('bad', ['word', 'clock', 'register', 'hash', 'extra', 'missing'])
def test_saved_state_requires_complete_matching_request(f, bad):
    write(f); row = f.owner._voice_requests[0]
    if bad == 'word': f.backing[ADDRESS] = 0
    elif bad == 'clock': row['device_tick'] = False
    elif bad == 'register': row['registers'] = tuple([0] + list(row['registers'][1:]))
    elif bad == 'hash': row['native_code_sha256'] = '0' * 64
    elif bad == 'extra': row['invented_completion'] = True
    else: f.owner._voice_requests.clear()
    with pytest.raises(ValueError): f.owner.validate_state()


def test_original_native_strh_emits_the_request_once_without_other_memory_writes(f):
    # Isolated positive CPU fixture: original code, explicit synthetic operand
    # setup, no imported guest history or claim of full-machine acceptance.
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x080D9000, 0x1000)
    uc.mem_write(0x080D9000, f.image[0xD9000:0xDA000])
    uc.mem_map(ADDRESS, 0x1000)
    ids = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
        arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
    uc.reg_write(arm.UC_ARM_REG_CPSR, 0x33)
    for ident, value in zip(ids, f.regs): uc.reg_write(ident, value)
    f.owner._regs = lambda n: uc.reg_read(ids[n])
    f.read = lambda a, n: bytes(uc.mem_read(a, n))
    writes = []
    def observe(u, kind, address, width, value, user):
        writes.append((address, width, value))
        assert f.owner.write_override(address, width, value, pc=u.reg_read(arm.UC_ARM_REG_PC),
                                      sp=u.reg_read(arm.UC_ARM_REG_SP))
    uc.hook_add(UC_HOOK_MEM_WRITE, observe)
    uc.emu_start(STORE_PC | 1, STORE_PC + 2, count=1)
    assert getattr(uc, '_hook_exception', None) is None
    assert writes == [(ADDRESS, 2, 1)] and bytes(uc.mem_read(ADDRESS, 2)) == b'\1\0'
    assert uc.reg_read(arm.UC_ARM_REG_PC) == STORE_PC + 2
    f.owner.validate_state()
