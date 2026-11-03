"""Actual first SIM DMA programming, no payload transfer/completion shortcut."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as a

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.sim_dma import SIMDMAChannel, STORES, PROGRAM_ADDRESS, CONTROL, COUNT, START, FRAME_SP, REMAINING, REMAINING_PC, REMAINING_SP
from ot208.startup_config import StartupConfiguration, SIM_BYTE_LIMITER
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


REGS = [getattr(a, 'UC_ARM_REG_R' + str(n)) for n in range(13)] + [a.UC_ARM_REG_SP, a.UC_ARM_REG_LR, a.UC_ARM_REG_PC]


@pytest.fixture(scope='module')
def actual():
    image, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SIM_DMA_STATE')
    if not image or not archive:
        pytest.skip('external unlocked image and genuine first SIM DMA archive are required')
    archive = Path(archive)
    d = json.loads((archive.parent / 'diagnostic.json').read_text())
    profile = OT208Profile(**d['settings'])
    m = load_state(OT208Machine(image, profile), archive)
    assert m.cpu.reg(15) == STORES[0][1] and m.instruction_clock() == 86029488
    assert m.device_clock() == 97554570
    assert m.virtual_sim_card.snapshot()['tx'] == [0xA0, 0xA4, 0, 0, 2]
    return SimpleNamespace(machine=m, firmware=image, archive=archive, profile=profile)


@pytest.fixture
def fixture(actual):
    m = actual.machine
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)),
        regs=[m.cpu.reg(n) for n in range(16)], cpsr=m.cpu.cpsr,
        card=deepcopy(m.virtual_sim_card.snapshot()), idle=deepcopy(m.board.dma.snapshot()))
    def read(address, size):
        for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address-base:address-base+size])
        pytest.fail('SIM DMA configuration attempted a device read')
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], card_snapshot=lambda: f.card, idle_snapshot=lambda: f.idle)
    f.owner = SIMDMAChannel(f.image, enabled=True, **f.kwargs)
    return f


def write(f, index=0, **changes):
    address, pc = STORES[index]
    values = [0x2476D, 0x14, 2]
    f.regs[15], f.regs[1], f.regs[5], f.regs[0] = pc, 0x2476D, 0x14, 2
    return f.owner.write_override(**(dict(address=address, width=4, value=values[index], pc=pc, sp=FRAME_SP) | changes))


def test_default_is_off_without_inspecting_native_or_card_sources(fixture):
    f = fixture
    def forbidden(*args): pytest.fail('disabled SIM DMA inspected a source')
    owner = SIMDMAChannel(f.image, memory_read=forbidden, registers=forbidden,
        card_snapshot=forbidden, idle_snapshot=forbidden)
    before = owner.snapshot()
    assert not owner.write_override(PROGRAM_ADDRESS, 4, 0x2476D, pc=STORES[0][1], sp=FRAME_SP)
    assert owner.read_override(PROGRAM_ADDRESS, 4, pc=STORES[0][1]) is None
    assert owner.snapshot() == before


def test_three_actual_words_do_not_move_memory_start_dma_or_supply_completion(fixture):
    f = fixture
    before = bytes(f.low), bytes(f.sram), deepcopy((f.card, f.idle))
    for index in range(3): assert write(f, index)
    state = f.owner.snapshot()
    assert state['configured'] and state['captured_configuration_writes'] == 3 and state['accepted_starts'] == 0
    assert before == (bytes(f.low), bytes(f.sram), (f.card, f.idle))
    assert not f.owner.write_override(START, 4, 0x8000, pc=0x080DC498, sp=FRAME_SP)
    assert f.owner.read_override(START, 4, pc=0x080DC498) is None
    with pytest.raises(Trap): write(f)
    state['captured_writes'][0]['value'] = 0
    assert f.owner.snapshot()['captured_writes'][0]['value'] == 0x2476D


@pytest.mark.parametrize('changes', [dict(width=2), dict(width=True), dict(value=True), dict(value=0),
    dict(pc=STORES[0][1]+2), dict(sp=FRAME_SP+4), dict(address=CONTROL)])
def test_wrong_width_value_order_pc_or_frame_cannot_capture(fixture, changes):
    before = fixture.owner.snapshot()
    with pytest.raises(Trap): write(fixture, **changes)
    assert fixture.owner.snapshot() == before


@pytest.mark.parametrize('address', [0x42FE8, 0x42FEC, 0x42EB8, 0x2476D,
    FRAME_SP + 0x14, FRAME_SP + 0x18, FRAME_SP + 0x34, 0x40006594])
def test_first_real_descriptor_payload_and_saved_caller_provenance_remain_required(fixture, address):
    f = fixture
    target, offset = (f.sram, address-0x40000000) if address >= 0x40000000 else (f.low, address)
    target[offset] ^= 1
    with pytest.raises(Trap): write(f)
    assert f.owner.snapshot()['captured_configuration_writes'] == 0


@pytest.mark.parametrize('target,field,value', [('card', 'enabled', False), ('card', 'atr_events', 0),
    ('card', 'data_writes', True), ('card', 't0_commands', 1), ('card', 'powered', False),
    ('card', 'pending_kind', 't0'), ('idle', 'known_quiet', False), ('idle', 'accepted_dma_starts', 1),
    ('idle', 'quiet_stop_pending', True), ('idle', 'quiet_ack_writes', 0)])
def test_genuine_completed_atr_header_and_idle_authority_cannot_be_replaced(fixture, target, field, value):
    getattr(fixture, target)[field] = value
    with pytest.raises(Trap): write(fixture)
    assert fixture.owner.snapshot()['captured_configuration_writes'] == 0


@pytest.mark.parametrize('changed', ['card', 'idle'])
def test_captured_configuration_cannot_continue_after_predecessor_changes(fixture, changed):
    f = fixture
    assert write(f)
    getattr(f, changed)['fixture_change'] = True
    before = f.owner.snapshot()
    with pytest.raises(Trap): write(f, 1)
    assert f.owner.snapshot() == before


def test_original_native_three_word_stores_leave_payload_and_prior_owners_unchanged(fixture):
    f = fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image), (0x80030000, bytes(0x1000))):
        cpu.mem_map(base, len(data)); cpu.mem_write(base, bytes(data))
    owner = SIMDMAChannel(f.image, enabled=True, **dict(f.kwargs,
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n])))
    cpu.reg_write(a.UC_ARM_REG_CPSR, f.cpsr)
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    writes = []
    def written(uc, access, address, width, value, user):
        assert owner.write_override(address, width, value, pc=uc.reg_read(REGS[15]), sp=uc.reg_read(REGS[13]))
        writes.append((address, width, value, uc.reg_read(REGS[15])))
    def stop(uc, pc, width, user):
        if pc == 0x080DC3C2: uc.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_WRITE, written)
    cpu.hook_add(UC_HOOK_CODE, stop)
    cpu.emu_start(STORES[0][1] | 1, 0, count=200)
    assert cpu.reg_read(REGS[15]) == 0x080DC3C2 and owner.snapshot()['configured']
    assert writes == [(address, 4, value, pc) for (address, pc), value in zip(STORES, (0x2476D, 0x14, 2))]
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert f.card['t0_commands'] == f.idle['accepted_dma_starts'] == 0


def test_normal_machine_native_configuration_and_complete_roundtrip_preserve_idle_and_card_history(actual, tmp_path):
    m = load_state(OT208Machine(actual.firmware, actual.profile), actual.archive)
    before = m.virtual_sim_card.snapshot(), m.board.dma.snapshot()
    def stop(uc, pc, width, user):
        m.pending = ('stop', 'native_sim_dma_configured'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080DC3C2, end=0x080DC3C2)
    try:
        for _ in range(10):
            result = m.run(1, quantum=1000)
            if result != 'budget_exhausted': break
        assert result == 'native_sim_dma_configured'
    finally: m.uc.hook_del(hook)
    assert m.sim_dma.snapshot()['configured'] and before == (m.virtual_sim_card.snapshot(), m.board.dma.snapshot())
    save_state(m, tmp_path / 'configured.ppst')
    replacement = load_state(m, tmp_path / 'configured.ppst')
    result = compare(m, replacement)
    assert result['equal'], result['differences']


def test_observed_channel5_byte_limiter_and_old_word_view_share_one_low8_value():
    configuration = StartupConfiguration({})
    assert configuration.write_override(SIM_BYTE_LIMITER, 4, 0xA5)
    assert configuration.read_override(SIM_BYTE_LIMITER, 1) == 0xA5
    assert configuration.write_override(SIM_BYTE_LIMITER, 1, 0)
    assert configuration.read_override(SIM_BYTE_LIMITER, 4) == 0
    for width in (2, True, 1.0):
        with pytest.raises(Trap): configuration.write_override(SIM_BYTE_LIMITER, width, 0)
    with pytest.raises(Trap): configuration.write_override(SIM_BYTE_LIMITER, 1, 0x100)


def test_actual_native_byte_limiter_clear_preserves_card_and_dma_idle_and_supplies_no_start(actual):
    m = load_state(OT208Machine(actual.firmware, actual.profile), actual.archive)
    before_card, before_idle = m.virtual_sim_card.snapshot(), m.board.dma.snapshot()
    def stop(uc, pc, width, user):
        m.pending = ('stop', 'native_sim_dma_limiter_cleared'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080DC3E2, end=0x080DC3E2)
    try:
        for _ in range(10):
            result = m.run(1, quantum=1000)
            if result != 'budget_exhausted': break
        assert result == 'native_sim_dma_limiter_cleared'
    finally: m.uc.hook_del(hook)
    assert m.board.config[SIM_BYTE_LIMITER] == 0
    assert m.virtual_sim_card.snapshot() == before_card
    assert m.board.dma.snapshot() == before_idle
    assert m.sim_dma.snapshot()['captured_configuration_writes'] == 3
    assert m.board.accesses[-1]['address'] == SIM_BYTE_LIMITER
    assert m.board.accesses[-1]['width'] == 1 and m.board.accesses[-1]['value'] == 0


@pytest.mark.parametrize('change', ['width', 'pc', 'sp', 'started', 'unknown', 'unconfigured'])
def test_documented_prestart_remaining_reset_is_not_generic_dma_completion(fixture, change):
    f = fixture
    if change != 'unconfigured':
        for index in range(3): assert write(f, index)
    f.regs[15], f.regs[13], f.regs[1] = REMAINING_PC, REMAINING_SP, 0x80030520
    kwargs = dict(pc=REMAINING_PC, sp=REMAINING_SP)
    width = 2
    if change == 'width': width = 4
    elif change == 'pc': kwargs['pc'] += 2
    elif change == 'sp': kwargs['sp'] += 4
    elif change == 'started': f.idle['accepted_dma_starts'] = 1
    elif change == 'unknown': f.idle['known_quiet'] = False
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.read_override(REMAINING, width, **kwargs)
    assert f.owner.snapshot() == before


def test_actual_native_prestart_remaining_halfword_is_known_reset_without_start_or_completion(actual):
    m = load_state(OT208Machine(actual.firmware, actual.profile), actual.archive)
    before_card, before_idle = m.virtual_sim_card.snapshot(), m.board.dma.snapshot()
    def stop(uc, pc, width, user):
        m.pending = ('stop', 'native_sim_dma_remaining_reset_read'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=REMAINING_PC+2, end=REMAINING_PC+2)
    try:
        for _ in range(20):
            result = m.run(1, quantum=1000)
            if result != 'budget_exhausted': break
        assert result == 'native_sim_dma_remaining_reset_read'
    finally: m.uc.hook_del(hook)
    assert m.cpu.reg(2) == 0
    assert m.board.dma.accepted_dma_starts == 0 and m.board.dma.known_quiet
    assert m.sim_dma.snapshot()['accepted_starts'] == 0 and m.virtual_sim_card.snapshot()['t0_commands'] == 0
    last = m.board.accesses[-1]
    assert (last['address'], last['width'], last['direction']) == (REMAINING, 2, 'read')
