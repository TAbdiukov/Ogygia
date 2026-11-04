"""Observed post-sample MCU bias teardown; no added ADC or physical result."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from tests.test_ot208_voice_analog_bias_request import (
    image, transport_fixture, f, refresh, refresh_write, ADDRESS, REFRESH_PC)


@pytest.fixture
def clearing(refresh):
    fixture = refresh
    assert refresh_write(fixture)
    fixture.tick += 10
    fixture.regs[5] = 0
    fixture.t.ram[0x45B2D] = 0
    return fixture


def clear(fixture, **changes):
    return refresh_write(fixture, value=0, **changes)


def test_third_clear_retains_two_outputs_and_only_changes_owned_control(clearing):
    fixture = clearing
    old = deepcopy(fixture.owner._requests)
    before = bytes(fixture.t.ram), fixture.t.owner.snapshot()
    assert clear(fixture)
    assert fixture.owner._requests[:2] == old
    assert (bytes(fixture.t.ram), fixture.t.owner.snapshot()) == before
    record = fixture.owner._requests[2]
    assert record['kind'] == 'native-afe-bias-clear' and record['native_accessory_flag'] == 0
    assert record['value'] == 0 and record['prior_authored_word'] == 0x20
    assert fixture.owner.snapshot()['authored_analog_word'] == fixture.backing[ADDRESS] == 0
    fixture.owner.validate_state()
    with pytest.raises(Trap):
        clear(fixture)
    with pytest.raises(Trap, match='readback'):
        fixture.owner.read_override(ADDRESS, 2)


@pytest.mark.parametrize('bad', ['pc', 'width', 'width-bool', 'value', 'r5', 'code',
    'saved-return', 'callback', 'work-bit', 'tcb', 'task-name', 'task-stack',
    'accessory', 'aux', 'deferred', 'clock', 'parent', 'backing'])
def test_clear_requires_actual_third_native_source_atomically(clearing, bad):
    fixture = clearing; changes = {}
    if bad == 'pc': changes['pc'] = REFRESH_PC + 2
    elif bad == 'width': changes['width'] = 4
    elif bad == 'width-bool': changes['width'] = True
    elif bad == 'value': changes['value'] = 0x20
    elif bad == 'r5': fixture.regs[5] = 0x20
    elif bad == 'code': fixture.read = lambda a, n: bytes(n)
    elif bad == 'saved-return': fixture.frame = fixture.frame[:-4] + bytes(4)
    elif bad == 'callback': fixture.t.ram[0xFBCC + 0x1C:0xFBCC + 0x20] = bytes(4)
    elif bad == 'work-bit': fixture.t.ram[0xFBCC + 0x10:0xFBCC + 0x14] = bytes(4)
    elif bad == 'tcb': fixture.tcb = 0
    elif bad == 'task-name': fixture.task[4] ^= 1
    elif bad == 'task-stack': fixture.task[0x24:0x28] = (0x10).to_bytes(4, 'little')
    elif bad == 'accessory': fixture.t.ram[0x45B2D] = 1
    elif bad == 'aux': fixture.t.ram[0x10684] = 0
    elif bad == 'deferred': fixture.t.ram[0x1013C] = 1
    elif bad == 'clock': fixture.tick = fixture.owner._requests[1]['device_tick']
    elif bad == 'parent': fixture.owner._requests[1]['native_code_sha256'][0] = '0' * 64
    else: fixture.backing[ADDRESS] = 0
    before = deepcopy(fixture.owner._requests), deepcopy(fixture.backing)
    values = dict(value=0); values.update(changes)
    with pytest.raises(Trap):
        refresh_write(fixture, **values)
    assert (fixture.owner._requests, fixture.backing) == before


@pytest.mark.parametrize('bad', ['parent', 'first-parent', 'code', 'frame', 'task',
    'clock', 'headset', 'extra', 'flag', 'flag-bool', 'backing', 'missing'])
def test_retained_clear_keeps_closed_history_without_expired_frame_reads(clearing, bad):
    fixture = clearing
    assert clear(fixture)
    row = fixture.owner._requests[2]
    if bad == 'parent': row['parent_request_sha256'] = '0' * 64
    elif bad == 'first-parent': fixture.owner._requests[0]['native_code_sha256'] = '0' * 64
    elif bad == 'code': row['native_code_sha256'][0] = '0' * 64
    elif bad == 'frame': row['native_event_frame'] = ()
    elif bad == 'task': row['native_event_source']['task_header'] = ()
    elif bad == 'clock': row['device_tick'] = fixture.owner._requests[1]['device_tick']
    elif bad == 'headset': row['headset']['events'][0]['native_completion'] = None
    elif bad == 'extra': row['physical_powerdown_complete'] = True
    elif bad == 'flag': row['native_accessory_flag'] = 1
    elif bad == 'flag-bool': row['native_accessory_flag'] = False
    elif bad == 'backing': fixture.backing[ADDRESS] = 0x20
    else: fixture.owner._requests.pop()
    with pytest.raises(ValueError):
        fixture.owner.validate_state()


def test_clear_snapshot_detached_and_live_frame_can_be_reused(clearing):
    fixture = clearing
    assert clear(fixture)
    old = fixture.owner.snapshot()
    view = fixture.owner.snapshot(); view['captured_requests'][2]['headset']['events'].clear()
    fixture.read = lambda a, n: bytes(n)
    fixture.owner.validate_state()
    assert fixture.owner.snapshot() == old


def test_original_clear_strh_executes_exactly_one_zero_output(clearing):
    fixture = clearing
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x08184000, 0x1000); uc.mem_write(0x08184000, fixture.image[0x184000:0x185000])
    uc.mem_map(0x80500000, 0x1000)
    ids = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
        arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
    uc.reg_write(arm.UC_ARM_REG_CPSR, 0x33)
    for ident, value in zip(ids, fixture.regs): uc.reg_write(ident, value)
    fixture.owner._regs = lambda n: uc.reg_read(ids[n])
    writes = []
    def observe(u, kind, address, width, value, user):
        writes.append((address, width, value))
        assert fixture.owner.write_override(address, width, value, pc=u.reg_read(arm.UC_ARM_REG_PC),
                                             sp=u.reg_read(arm.UC_ARM_REG_SP))
    uc.hook_add(UC_HOOK_MEM_WRITE, observe)
    uc.emu_start(REFRESH_PC | 1, REFRESH_PC + 2, count=1)
    assert getattr(uc, '_hook_exception', None) is None
    assert writes == [(ADDRESS, 2, 0)] and uc.reg_read(arm.UC_ARM_REG_PC) == REFRESH_PC + 2
    assert len(fixture.owner._requests) == 3
    fixture.owner.validate_state()


@pytest.fixture(scope='module')
def genuine_clear(tmp_path_factory):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value = os.environ.get('OT208_HEADSET_BIAS_CLEAR_RUN')
    if not firmware or not value:
        pytest.skip('external firmware and genuine post-ID2 pre-clear archive required')
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state, save_state
    root = Path(value); path = root/'pre-bias-clear.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '5ed6e31a35a6856caa913b20a805339c814e072ceca1818ae0b3185699263ef1'
    profile = OT208Profile(**json.loads((root/'proof-diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(firmware, profile), path)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (208733273, 364751467, REFRESH_PC)
    first = deepcopy(m.voice_analog_bias_request._requests)
    sources = (m.virtual_headset_adc_input, m.virtual_headset, m.virtual_sim_card, m.keypad,
               m.headset_route_analog_ff_request, m.analog_audio_power_request, m.interrupts)
    old = deepcopy(tuple(p.snapshot() for p in sources))
    ram = m.diagnostic_memory_read(0, 0x100000); sram = m.diagnostic_memory_read(0x40000000, 0xA000)
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert m.cpu.reg(15) == REFRESH_PC + 2 and m.board.config[ADDRESS] == 0
    assert m.voice_analog_bias_request._requests[:2] == first
    assert tuple(p.snapshot() for p in sources) == old
    assert m.diagnostic_memory_read(0, 0x100000) == ram
    assert m.diagnostic_memory_read(0x40000000, 0xA000) == sram
    saved = tmp_path_factory.mktemp('genuine-headset-bias-clear')/'after-clear.ppst'
    save_state(m, saved)
    return firmware, profile, m, saved


def test_genuine_native_clear_preserves_first_conversion_and_two_outputs(genuine_clear):
    _, _, m, _ = genuine_clear
    assert (m.instruction_clock(), m.device_clock()) == (208733274, 364751468)
    assert [r['value'] for r in m.voice_analog_bias_request._requests] == [0x20, 0x20, 0]
    assert len(m.virtual_headset_adc_input._sample_reads) == 1
    assert m.voice_analog_bias_request.snapshot()['authored_analog_word'] == 0


def test_genuine_clear_full_state_and_shared_ownership_roundtrip(genuine_clear):
    from ot208.machine import OT208Machine
    from phoneemu.savestates import load_state
    from tests.ot208_state_comparison import compare
    firmware, profile, m, saved = genuine_clear
    clone = load_state(OT208Machine(firmware, profile), saved)
    assert compare(m, clone)['equal']
    assert clone.voice_analog_bias_request.backing is clone.board.config
    assert clone.virtual_headset_adc_input._bias.__self__ is clone.voice_analog_bias_request
