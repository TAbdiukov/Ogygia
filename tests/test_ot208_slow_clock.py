"""A new frequency request must never inherit bootstrap seed completion."""
import hashlib
import os
import struct

import pytest

from ot208 import slow_clock as sm
from phoneemu.errors import Trap


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    struct.pack_into('<H', image, sm.DURATION_SOURCE - 0x08000000, 0x1FFF)
    monkeypatch.setattr(sm, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    low, sram, sp = bytearray(0x100000), bytearray(0xA000), 0x40005000
    low[0xFAD0] = 1
    for offset, value in ((4, 0x0819C739), (0x44, 0x080EF05B)):
        struct.pack_into('<I', sram, sp - 0x40000000 + offset, value)
    reads, state = [], {'request': 1}
    def read(address, size):
        reads.append((address, size))
        for base, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('request capture attempted a device/unknown memory read')
    model = sm.SlowClockFrequencyRequest(image, memory_read=read, known_control_request=lambda: state['request'])
    return dict(image=image, low=low, sram=sram, sp=sp, reads=reads, read=read, state=state, model=model)


def duration(fixture, **changes):
    arguments = dict(address=sm.DURATION, width=2, value=0x1FFF, pc=sm.DURATION_PC, sp=fixture['sp'])
    arguments.update(changes)
    return fixture['model'].write_override(**arguments)


def control_read(fixture, **changes):
    arguments = dict(address=sm.CONTROL, width=2, pc=sm.CONTROL_READ_PC, sp=fixture['sp'])
    arguments.update(changes)
    return fixture['model'].read_override(**arguments)


def start(fixture, **changes):
    arguments = dict(address=sm.CONTROL, width=2, value=1, pc=sm.START_PC, sp=fixture['sp'])
    arguments.update(changes)
    return fixture['model'].write_override(**arguments)


def test_model_is_dormant_during_earlier_bootstrap_seed_policy(fixture):
    model = fixture['model']
    before = model.snapshot()
    for address in sm.OWNED:
        assert model.read_override(address, 2, pc=0) is None
        assert model.write_override(address, 2, 0, pc=0) is False
    assert not model.outputs_invalidated and model.snapshot() == before


def test_duration_immediately_invalidates_seed_outputs_and_request_never_completes_itself(fixture):
    model = fixture['model']
    assert duration(fixture) and model.outputs_invalidated
    assert model.read_override(sm.DURATION, 2) == 0x1FFF
    for address in sm.OUTPUTS:
        with pytest.raises(Trap, match='previous bootstrap seed is invalid'):
            model.read_override(address, 2)
    assert control_read(fixture) == 1 and start(fixture)
    state = model.snapshot()
    assert state['phase'] == 'requested' and state['start_requests'] == 1
    assert state['old_bootstrap_seed_outputs_invalidated']
    assert state['frequency_measurement_status_and_result'] == 'UNKNOWN; never supplied from the old seed'
    assert state['completion_interrupts_and_pause'] == 'not supplied'
    for address in sm.OUTPUTS:
        with pytest.raises(Trap, match='fresh status/result is UNKNOWN'):
            model.read_override(address, 2)
    assert not any(0x50000000 <= address < 0x90000000 for address, _ in fixture['reads'])


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(value=True),
    dict(value=0), dict(value=0xFFFF), dict(value=0x10000), dict(pc=float(sm.DURATION_PC)),
    dict(address=float(sm.DURATION)), dict(sp=None), dict(sp=0x40005002), dict(sp=0x50000000)])
def test_runtime_duration_requires_exact_access_and_source(fixture, changes):
    before = fixture['model'].snapshot()
    with pytest.raises(Trap): duration(fixture, **changes)
    assert fixture['model'].snapshot() == before


@pytest.mark.parametrize('failure', ['helper', 'literal', 'caller', 'duration_source', 'saved_lr', 'outer_lr', 'pending'])
def test_runtime_request_requires_supplied_sources_and_actual_native_frame(fixture, failure):
    if failure in ('helper', 'literal', 'caller', 'duration_source'):
        address = dict(helper=sm.HELPER, literal=0x0819C6FC, caller=sm.CALLER,
                       duration_source=sm.DURATION_SOURCE)[failure]
        fixture['image'][address - 0x08000000] ^= 1
    elif failure in ('saved_lr', 'outer_lr'):
        fixture['sram'][fixture['sp'] - 0x40000000 + (4 if failure == 'saved_lr' else 0x44)] ^= 2
    else: fixture['low'][0xFAD0] = 0
    before = fixture['model'].snapshot()
    with pytest.raises(Trap): duration(fixture)
    assert fixture['model'].snapshot() == before


def test_write_only_control_read_is_strict_without_explicit_request_shadow_policy(fixture):
    fixture['model'] = sm.SlowClockFrequencyRequest(fixture['image'], memory_read=fixture['read'])
    assert duration(fixture)
    with pytest.raises(Trap, match='explicit known MCU request-shadow policy'):
        control_read(fixture)
    assert fixture['model'].phase == 'configured' and not fixture['model'].control_read_seen


@pytest.mark.parametrize('changes', [dict(width=4), dict(width=True), dict(pc=None),
    dict(pc=sm.CONTROL_READ_PC + 2), dict(sp=0x40005004)])
def test_control_shadow_has_one_exact_native_read_context(fixture, changes):
    duration(fixture)
    with pytest.raises(Trap): control_read(fixture, **changes)
    assert not fixture['model'].control_read_seen


@pytest.mark.parametrize('prior', [None, True, 0, 2, 3, 0xFFFF])
def test_unknown_or_pause_selecting_prior_request_is_never_echoed(fixture, prior):
    duration(fixture)
    fixture['state']['request'] = prior
    with pytest.raises(Trap): control_read(fixture)
    assert not fixture['model'].control_read_seen


@pytest.mark.parametrize('failure', ['missing_read', 'value', 'pc', 'frame', 'changed_prior', 'bool_prior'])
def test_only_ordered_frequency_only_start_can_be_captured(fixture, failure):
    duration(fixture)
    if failure != 'missing_read': control_read(fixture)
    changes = {}
    if failure == 'value': changes['value'] = 3
    elif failure == 'pc': changes['pc'] = sm.START_PC + 2
    elif failure == 'frame': changes['sp'] = fixture['sp'] + 4
    elif failure == 'changed_prior': fixture['state']['request'] = 0
    elif failure == 'bool_prior': fixture['state']['request'] = True
    with pytest.raises(Trap): start(fixture, **changes)
    assert fixture['model'].start_requests == 0 and fixture['model'].outputs_invalidated


def test_repeated_and_unobserved_runtime_requests_do_not_reuse_completion(fixture):
    duration(fixture); control_read(fixture); start(fixture)
    before = fixture['model'].snapshot()
    with pytest.raises(Trap): duration(fixture)
    with pytest.raises(Trap): control_read(fixture)
    with pytest.raises(Trap): start(fixture)
    with pytest.raises(Trap): fixture['model'].write_override(sm.RESULT_LOW, 2, 0x300, pc=0)
    assert fixture['model'].snapshot() == before
    assert fixture['model'].read_override(0x8020022C, 2) is None
    assert fixture['model'].write_override(0x8020022C, 2, 0x3D) is False


def test_external_native_request_tail_neither_reads_nor_receives_a_measurement():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_R4, UC_ARM_REG_PC
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000), (0x80200000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image.data)
    sp = 0x40005000
    cpu.mem_write(0xFAD0, b'\1')
    cpu.mem_write(sp + 4, struct.pack('<I', 0x0819C739))
    cpu.mem_write(sp + 0x44, struct.pack('<I', 0x080EF05B))
    cpu.reg_write(UC_ARM_REG_SP, sp); cpu.reg_write(UC_ARM_REG_R4, 1)
    model = sm.SlowClockFrequencyRequest(image.data, memory_read=cpu.mem_read, known_control_request=lambda: 1)
    reads, writes = [], []
    def read(cpu, access, address, size, value, user):
        if address >= 0x80000000:
            response = model.read_override(address, size, pc=cpu.reg_read(UC_ARM_REG_PC), sp=cpu.reg_read(UC_ARM_REG_SP))
            assert response == 1 and address == sm.CONTROL
            cpu.mem_write(address, response.to_bytes(size, 'little'))
            reads.append((address, size, response))
    def write(cpu, access, address, size, value, user):
        if address >= 0x80000000:
            assert model.write_override(address, size, value, pc=cpu.reg_read(UC_ARM_REG_PC), sp=cpu.reg_read(UC_ARM_REG_SP))
            writes.append((address, size, value))
    cpu.hook_add(UC_HOOK_MEM_READ, read); cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.emu_start(0x0819C6C5, 0x0819C738, count=40)
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x0819C738
    assert writes == [(sm.DURATION, 2, 0x1FFF), (sm.CONTROL, 2, 1)]
    assert reads == [(sm.CONTROL, 2, 1)]
    assert model.snapshot()['phase'] == 'requested' and model.outputs_invalidated
    for address in sm.OUTPUTS:
        with pytest.raises(Trap, match='fresh status/result is UNKNOWN'): model.read_override(address, 2)
