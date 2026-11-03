"""Finite native keytone3 zero/FF outputs; no hardware-status input."""
import copy
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.keytone_power_output_cycle import KeytonePowerOutputCycle, PORT, STORE_PC, FRAME_SP
from ot208.variant import load_unlocked
from ot208.analog_audio_power_request import AnalogAudioPowerRequest
from ot208.machine import OT208Machine
from ot208.profile import load_profile
from phoneemu import savestates
from phoneemu.errors import Trap
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn import arm_const as arm


REGS = tuple(getattr(arm, 'UC_ARM_REG_R'+str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def image():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not firmware:
        pytest.skip('external unlocked image is required')
    return load_unlocked(firmware)[0].data


@pytest.fixture
def callbacks():
    return dict(memory_read=lambda *args: pytest.fail('cold owner read native memory'),
        registers=lambda n: pytest.fail('cold owner read native registers'),
        keytone_snapshot=lambda: {'native_sleep_call': None}, programming_snapshot=lambda: {},
        shutdown_snapshot=lambda: {}, stop_snapshot=lambda: {}, analog_power_snapshot=lambda: {},
        afe_start_snapshot=lambda: {}, known_gain_word=lambda: 0x44,
        record_output=lambda **kwargs: pytest.fail('unissued owner published an output'), device_clock=lambda: 0)


def test_intrinsic_default_and_unrelated_or_missing_native_wait_delegate(image, callbacks):
    owner = KeytonePowerOutputCycle(image, **callbacks)
    assert owner.enabled is False
    assert not owner.write_override(PORT, 2, 0, pc=STORE_PC, sp=FRAME_SP)
    owner.enabled = True
    assert not owner.write_override(0x58000500, 2, 0, pc=0x08180000, sp=0)
    assert not owner.write_override(PORT, 2, 0, pc=STORE_PC, sp=FRAME_SP)
    assert owner.read_override(0x5800041C, 2, pc=0x081880E6, sp=0x27FA4) is None


def test_all_future_stage_fields_exist_fresh_without_any_native_history(image, callbacks):
    owner = KeytonePowerOutputCycle(image, **callbacks)
    state = owner.snapshot()
    assert state['phase'] == 'unissued' and not state['completed'] and not state['sequence_pending']
    assert state['cycle_serial'] == 3 and state['zero'] == owner.zero_snapshot()
    assert state['ff'] == owner.ff_snapshot()
    assert state['zero']['mcu_zero_requests'] == state['ff']['mcu_ff_requests'] == 0
    assert state['zero']['captured_request'] is state['ff']['captured_request'] is None
    assert state['zero']['known_mask'] == state['ff']['known_mask'] == 0
    for name in ('_zero', '_ff', '_source_analog', '_source_programming', '_source_shutdown', '_source_stop',
        '_source_afe', '_sleep_hash', '_request_hash', '_request_ordinal', '_invalid'):
        assert getattr(owner, name) is None


@pytest.mark.parametrize('field', ['memory_read', 'registers', 'keytone_snapshot', 'programming_snapshot',
    'shutdown_snapshot', 'stop_snapshot', 'analog_power_snapshot', 'afe_start_snapshot',
    'known_gain_word', 'record_output', 'device_clock'])
def test_constructor_requires_complete_native_and_publication_callbacks(image, callbacks, field):
    with pytest.raises(ValueError): KeytonePowerOutputCycle(image, **(callbacks | {field: None}))


@pytest.mark.parametrize('value', [None, 1, 'true'])
def test_enable_requires_explicit_boolean(image, callbacks, value):
    with pytest.raises(ValueError): KeytonePowerOutputCycle(image, **callbacks, enabled=value)


@pytest.mark.parametrize('value', [True, 2, 4, None])
def test_only_finite_descriptor3_is_prepared(image, callbacks, value):
    with pytest.raises(ValueError): KeytonePowerOutputCycle(image, **callbacks, cycle_serial=value)


@pytest.fixture(scope='module')
def actual_zero():
    firmware, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_KEYTONE_POWER_ZERO_STATE')
    if not firmware or not archive:
        pytest.skip('external unlocked image and genuine cycle3 preZero archive are required')
    m = savestates.load_state(OT208Machine(firmware, load_profile('profiles/ot208-unlocked.toml')), archive)
    assert m.cpu.reg(15) == STORE_PC and m.instruction_clock() == 199062027 and m.device_clock() == 366189068
    assert m.virtual_keytone_cycle.snapshot()['request']['write_ordinal'] == 55699
    return m


@pytest.fixture
def zero_fixture(actual_zero):
    """Explicit isolated copy of genuine complete native state and histories."""
    return build_fixture(actual_zero)


def build_fixture(m):
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)),
        regs=[m.cpu.reg(n) for n in range(16)], cpsr=m.cpu.cpsr, clock=m.device_clock(),
        backing=copy.deepcopy(m.board.afe.backing), keytone=copy.deepcopy(m.virtual_keytone_cycle.snapshot()),
        programming=copy.deepcopy(m.native_audio_programming_cycle.snapshot()),
        shutdown=copy.deepcopy(m.analog_shutdown_output_cycle.snapshot()),
        stop=copy.deepcopy(m.virtual_third_wt_stop_service.snapshot()),
        afe=copy.deepcopy(m.afe_pending_audio_start.snapshot()), gain=0x44)
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return f.image[address-0x08000000:address-0x08000000+size]
        data, offset = (f.sram, address-0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(data[offset:offset+size])
    f.read = read
    f.authority = AnalogAudioPowerRequest(f.image, f.backing, memory_read=read,
        registers=lambda n: f.regs[n], afe_start_snapshot=lambda: f.afe,
        vbi_snapshot=lambda: m.vbi_pending_audio_notification.snapshot(), enabled=True)
    for key, value in vars(m.analog_audio_power_request).items():
        if key not in ('backing', '_image') and not callable(value):
            setattr(f.authority, key, copy.deepcopy(value))
    assert f.authority.snapshot() == m.analog_audio_power_request.snapshot()
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], keytone_snapshot=lambda: f.keytone,
        programming_snapshot=lambda: f.programming, shutdown_snapshot=lambda: f.shutdown,
        stop_snapshot=lambda: f.stop, analog_power_snapshot=f.authority.snapshot,
        afe_start_snapshot=lambda: f.afe, known_gain_word=lambda: f.gain,
        record_output=f.authority.record_keytone_cycle_output, device_clock=lambda: f.clock)
    f.owner = KeytonePowerOutputCycle(f.image, **f.kwargs, enabled=True)
    return f


def issue_zero(f, **changes):
    return f.owner.write_override(**(dict(address=PORT, width=2, value=0, pc=STORE_PC, sp=FRAME_SP) | changes))


def test_zero_appends_one_actual_request_without_resetting_old_inputs_or_histories(zero_fixture):
    f = zero_fixture
    before = copy.deepcopy((f.keytone, f.programming, f.shutdown, f.stop, f.afe, f.authority.snapshot()))
    assert issue_zero(f)
    state, authority = f.owner.snapshot(), f.authority.snapshot()
    assert state['phase'] == 'zero-captured' and not state['completed']
    assert state['zero']['mcu_zero_requests'] == 1 and state['ff']['mcu_ff_requests'] == 0
    request = state['zero']['captured_request']
    assert request['proof']['keytone_request_write_ordinal'] == 55699
    assert request['proof']['kernel_clock'] == 1895 and request['proof']['device_tick'] == 366189068
    assert authority['captured_keytone_cycle_outputs'] == [request]
    assert authority['mcu_keytone_cycle_outputs'] == 1 and authority['authored_configuration_word'] == 0
    assert authority['partial_control_word'] == dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0)
    assert (f.keytone, f.programming, f.shutdown, f.stop, f.afe) == before[:5]
    old = copy.deepcopy(authority)
    for key in ('mcu_keytone_cycle_outputs', 'captured_keytone_cycle_outputs'): old.pop(key)
    old.update(authored_configuration_word=0x1C,
        partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
    assert old == before[5]
    with pytest.raises(Trap): issue_zero(f)
    with pytest.raises(Trap): f.owner.read_override(PORT, 2, pc=0x080D8EE8, sp=FRAME_SP)
    assert f.owner.read_override(0x5800041C, 2, pc=0x081880E6, sp=0x27FA4) is None


@pytest.mark.parametrize('changes', [dict(width=4), dict(width=True), dict(value=0xFF), dict(pc=STORE_PC+2),
    dict(address=PORT+2), dict(sp=FRAME_SP+4)])
def test_zero_requires_exact_native_h16_store(zero_fixture, changes):
    f = zero_fixture
    with pytest.raises(Trap): issue_zero(f, **changes)
    assert f.owner.zero_snapshot()['captured_request'] is None


@pytest.mark.parametrize('kind', ['missing-pre', 'missing-commit', 'missing-accepted', 'missing-poll',
    'request-source', 'request-ordinal', 'request-cycle', 'frame-hash', 'parent-hash', 'sleep-frame',
    'sleep-register', 'sleep-return', 'already-replied', 'invalidated', 'stale-cursor', 'program-cursor',
    'program-token', 'program-fir', 'program-op-mask', 'program-prefix', 'shutdown', 'stop',
    'old-ledger', 'analog-mask', 'queue', 'am', 'flags', 'frame', 'native-code', 'wait-code',
    'med-frame', 'current-task', 'timer-entry', 'timer-remaining', 'kernel', 'old-clock', 'register'])
def test_zero_rejects_missing_or_changed_actual_request_wait_source_or_context(zero_fixture, kind):
    f = zero_fixture
    if kind == 'missing-pre': f.keytone['native_request_pre'] = None
    elif kind == 'missing-commit': f.keytone['native_request_commit'] = None
    elif kind == 'missing-accepted': f.keytone['accepted_native_store'] = None
    elif kind == 'missing-poll': f.keytone['initial_authored_poll'] = None
    elif kind == 'request-source': f.keytone['request']['source'] = 'continuously-observed-second-keytone-store'
    elif kind == 'request-ordinal': f.keytone['request']['write_ordinal'] -= 1
    elif kind == 'request-cycle': f.keytone['request']['cycle_serial'] = 2
    elif kind == 'frame-hash': f.keytone['request']['frame_sha256'] = '0'*64
    elif kind == 'parent-hash': f.keytone['native_request_pre']['predecessor_history_sha256'] = '0'*64
    elif kind == 'sleep-frame': f.keytone['native_sleep_call']['frame_sha256'] = '0'*64
    elif kind == 'sleep-register':
        f.keytone['native_sleep_call']['registers'] = list(f.keytone['native_sleep_call']['registers'])
        f.keytone['native_sleep_call']['registers'][0] = 0
    elif kind == 'sleep-return': f.keytone['native_sleep_return'] = {}
    elif kind == 'already-replied': f.keytone['start_reply'] = {}
    elif kind == 'invalidated': f.keytone['invalidating_native_write'] = {}
    elif kind == 'stale-cursor': f.keytone['observed_absolute_writes'] += 1
    elif kind == 'program-cursor': f.programming['observed_absolute_writes'] -= 1
    elif kind == 'program-token': f.programming['captured_am_dequeue']['consumer_after'] = 5
    elif kind == 'program-fir': f.programming['fir']['captured_writes'][0]['value'] = 0
    elif kind == 'program-op-mask': f.programming['operation']['operation_partial_word']['known_mask'] = 0xFFFF
    elif kind == 'program-prefix': f.programming['captured_notification']['proof']['native_parameter_prefix'].pop()
    elif kind == 'shutdown': f.shutdown['low2_clear']['global_store_observed'] = False
    elif kind == 'stop': f.stop['virtual_inputs'][0]['control'] = 0
    elif kind == 'old-ledger': f.authority._second_keytone_ff['value'] = 0
    elif kind == 'analog-mask': f.authority.backing[PORT] = 0
    elif kind == 'queue': f.low[0x45B7C] = 3
    elif kind == 'am': f.low[0x45BB4] = 5
    elif kind == 'flags': f.low[0x45B77] = 1
    elif kind == 'frame': f.sram[0x5C24] ^= 1
    elif kind == 'native-code': f.image = f.image[:0xD8EAA]+bytes([f.image[0xD8EAA]^1])+f.image[0xD8EAB:]
    elif kind == 'wait-code': f.image = f.image[:0x188136]+bytes([f.image[0x188136]^1])+f.image[0x188137:]
    elif kind == 'med-frame': f.low[0x27FA4] ^= 1
    elif kind == 'current-task': f.sram[0x6594] ^= 1
    elif kind == 'timer-entry': f.low[0x280AC+0x84] ^= 1
    elif kind == 'timer-remaining': f.low[0x280AC+0x7C] = 1
    elif kind == 'kernel': f.sram[0x5ED8] ^= 1
    elif kind == 'old-clock': f.clock = f.keytone['native_sleep_call']['device_tick']
    else: f.regs[8] = 0
    before = copy.deepcopy(f.authority.snapshot())
    with pytest.raises(Trap): issue_zero(f)
    assert f.authority.snapshot() == before and f.owner.zero_snapshot()['captured_request'] is None


def test_original_native_zero_strh_executes_and_keeps_ram_and_input_histories_unchanged(zero_fixture):
    f = zero_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
        cpu.mem_map(base, len(data))
        cpu.mem_write(base, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    f.owner._read, f.owner._regs = cpu.mem_read, lambda n: cpu.reg_read(REGS[n])
    f.authority._read, f.authority._regs = f.owner._read, f.owner._regs
    writes = []
    def write(cpu, offset, width, value, unused):
        args = dict(address=0x80500000+offset, width=width, value=value,
            pc=cpu.reg_read(REGS[15]), sp=cpu.reg_read(REGS[13]))
        assert f.owner.write_override(**args)
        writes.append(args)
    cpu.mmio_map(0x80500000, 0x1000, lambda *unused: pytest.fail('unexpected read'), None, write, None)
    before = copy.deepcopy((f.keytone, f.programming, f.shutdown, f.stop, f.afe))
    cpu.emu_start(STORE_PC|1, 0, count=1)
    assert writes == [dict(address=PORT, width=2, value=0, pc=STORE_PC, sp=FRAME_SP)]
    assert f.owner.zero_snapshot()['mcu_zero_requests'] == 1 and cpu.reg_read(REGS[15]) == STORE_PC+2
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (f.keytone, f.programming, f.shutdown, f.stop, f.afe) == before


def test_normal_machine_actual_zero_store_and_full_roundtrip_preserve_pending_sleep(actual_zero, tmp_path):
    from tests.ot208_state_comparison import compare
    firmware, archive = os.environ['OT208_UNLOCKED_FIRMWARE'], os.environ['OT208_KEYTONE_POWER_ZERO_STATE']
    m = savestates.load_state(OT208Machine(firmware, load_profile('profiles/ot208-unlocked.toml')), archive)
    before = copy.deepcopy((m.virtual_keytone_cycle.snapshot(), m.native_audio_programming_cycle.snapshot(),
        m.virtual_third_wt_stop_service.snapshot()))
    assert m.keytone_power_output_cycle.zero_snapshot()['captured_request'] is None
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert m.cpu.reg(15) == STORE_PC+2 and m.instruction_clock() == 199062028
    state = m.keytone_power_output_cycle.snapshot()
    assert state['zero']['mcu_zero_requests'] == 1 and state['ff']['mcu_ff_requests'] == 0
    assert m.virtual_keytone_cycle.snapshot()['native_sleep_return'] is None
    assert m.virtual_keytone_cycle.snapshot()['native_sleep_call']['kernel_clock'] == 1895
    assert int.from_bytes(m.diagnostic_memory_read(0x40005ED8, 4), 'little') == 1895
    assert (m.virtual_keytone_cycle.snapshot(), m.native_audio_programming_cycle.snapshot(),
        m.virtual_third_wt_stop_service.snapshot()) == before
    target = tmp_path/'actual-zero-only.ppst'
    savestates.save_state(m, target)
    restored = savestates.load_state(OT208Machine(firmware, m.profile), target)
    assert compare(m, restored)['equal']
    assert restored.keytone_power_output_cycle.snapshot() == state


@pytest.fixture(scope='module')
def actual_ff():
    firmware, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_KEYTONE_POWER_FF_STATE')
    if not firmware or not archive:
        pytest.skip('external unlocked image and genuine cycle3 preFF archive are required')
    m = savestates.load_state(OT208Machine(firmware, load_profile('profiles/ot208-unlocked.toml')), archive)
    assert m.cpu.reg(15) == STORE_PC and m.instruction_clock() == 199066268 and m.device_clock() == 366349061
    assert m.cpu.reg(0) == 0xFF and m.keytone_power_output_cycle.zero_snapshot()['mcu_zero_requests'] == 1
    assert m.keytone_power_output_cycle.ff_snapshot()['captured_request'] is None
    return m


@pytest.fixture
def ff_fixture(actual_ff):
    f = build_fixture(actual_ff)
    source = actual_ff.keytone_power_output_cycle
    for name in ('_zero', '_ff', '_source_analog', '_source_programming', '_source_shutdown', '_source_stop',
        '_source_afe', '_sleep_hash', '_request_hash', '_request_ordinal', '_invalid'):
        setattr(f.owner, name, copy.deepcopy(getattr(source, name)))
    return f


def issue_ff(f, **changes):
    return f.owner.write_override(**(dict(address=PORT, width=2, value=0xFF, pc=STORE_PC, sp=FRAME_SP) | changes))


def test_ff_binds_actual_zero_same_first_wait_gain_and_live_cursor(ff_fixture):
    f = ff_fixture
    before = copy.deepcopy((f.keytone, f.programming, f.shutdown, f.stop, f.afe, f.authority.snapshot(), f.owner.zero_snapshot()))
    assert issue_ff(f)
    state, authority = f.owner.snapshot(), f.authority.snapshot()
    assert state['completed'] and state['phase'] == 'complete'
    assert state['zero'] == before[6] and state['ff']['mcu_ff_requests'] == 1
    proof = state['ff']['captured_request']['proof']
    assert proof['keytone_request_write_ordinal'] == 55699 and proof['keytone_observed_write_count'] == 55726
    assert proof['known_gain_word'] == 0x44 and proof['kernel_clock'] == 1896
    assert authority['mcu_keytone_cycle_outputs'] == 2
    assert authority['captured_keytone_cycle_outputs'] == [state['zero']['captured_request'], state['ff']['captured_request']]
    assert authority['authored_configuration_word'] == 0xFF
    assert authority['partial_control_word'] == dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
    assert (f.keytone, f.programming, f.shutdown, f.stop, f.afe) == before[:5]
    assert state['zero']['captured_request'] == before[5]['captured_keytone_cycle_outputs'][0]
    with pytest.raises(Trap): issue_ff(f)
    with pytest.raises(Trap): f.owner.read_override(PORT, 2, pc=0x080D8EE8, sp=FRAME_SP)


@pytest.mark.parametrize('changes', [dict(width=4), dict(width=True), dict(value=0), dict(pc=STORE_PC+2),
    dict(address=PORT+2), dict(sp=FRAME_SP+4)])
def test_ff_requires_exact_second_native_h16_store(ff_fixture, changes):
    f = ff_fixture
    with pytest.raises(Trap): issue_ff(f, **changes)
    assert f.owner.ff_snapshot()['captured_request'] is None


@pytest.mark.parametrize('kind', ['missing-zero', 'zero-request-hash', 'zero-sleep-hash', 'zero-source-hash',
    'zero-program-hash', 'zero-cursor', 'zero-predecessors', 'saved-request', 'saved-sleep', 'saved-ordinal',
    'saved-analog', 'saved-program', 'shutdown', 'stop', 'afe', 'gain', 'gain-bool', 'native-code', 'gain-code',
    'wait-code', 'queue', 'am', 'flags', 'frame', 'timer', 'timer-entry', 'same-kernel', 'later-kernel',
    'zero-clock', 'zero-kernel', 'current-clock', 'sleep-return', 'request-pre', 'current-cursor',
    'authority-zero-proof', 'authority-old-ledger'])
def test_ff_rejects_missing_changed_or_stale_zero_wait_and_native_source(ff_fixture, kind):
    f, p = ff_fixture, ff_fixture.owner
    if kind == 'missing-zero': p._zero = None
    elif kind == 'zero-request-hash': p._zero['proof']['keytone_request_sha256'] = '0'*64
    elif kind == 'zero-sleep-hash': p._zero['proof']['keytone_sleep_call_sha256'] = '0'*64
    elif kind == 'zero-source-hash': p._zero['proof']['source_analog_history_sha256'] = '0'*64
    elif kind == 'zero-program-hash': p._zero['proof']['programming_history_sha256'] = '0'*64
    elif kind == 'zero-cursor': p._zero['proof']['keytone_observed_write_count'] -= 1
    elif kind == 'zero-predecessors': p._zero['proof']['predecessor_history_sha256'] = '0'*64
    elif kind == 'saved-request': p._request_hash = '0'*64
    elif kind == 'saved-sleep': p._sleep_hash = '0'*64
    elif kind == 'saved-ordinal': p._request_ordinal -= 1
    elif kind == 'saved-analog': p._source_analog['captured_request']['value'] = 0
    elif kind == 'saved-program': p._source_programming['captured_am_enqueue']['callback'] = 0
    elif kind == 'shutdown': f.shutdown['low2_clear']['global_store_observed'] = False
    elif kind == 'stop': f.stop['virtual_inputs'][0]['control'] = 0
    elif kind == 'afe': f.afe['pending_engine_request'] = False
    elif kind == 'gain': f.gain = 0x43
    elif kind == 'gain-bool': f.gain = True
    elif kind in ('native-code', 'gain-code', 'wait-code'):
        offset = {'native-code': 0xD8EAA, 'gain-code': 0x1840B6, 'wait-code': 0x188136}[kind]
        f.image = f.image[:offset]+bytes([f.image[offset]^1])+f.image[offset+1:]
    elif kind == 'queue': f.low[0x45B7C] = 5
    elif kind == 'am': f.low[0x45BB4] = 5
    elif kind == 'flags': f.low[0x45B75] = 1
    elif kind == 'frame': f.sram[0x5C28] ^= 1
    elif kind == 'timer': f.low[0x280AC+0x7C] = 1
    elif kind == 'timer-entry': f.low[0x280AC+0x84] ^= 1
    elif kind == 'same-kernel': f.sram[0x5ED8] = f.keytone['native_sleep_call']['kernel_clock'] & 0xFF
    elif kind == 'later-kernel': f.sram[0x5ED8] += 1
    elif kind == 'zero-clock': p._zero['proof']['device_tick'] = f.keytone['native_sleep_call']['device_tick']
    elif kind == 'zero-kernel': p._zero['proof']['kernel_clock'] += 1
    elif kind == 'current-clock': f.clock = p._zero['proof']['device_tick']
    elif kind == 'sleep-return': f.keytone['native_sleep_return'] = {}
    elif kind == 'request-pre': f.keytone['native_request_pre'] = None
    elif kind == 'current-cursor': f.keytone['observed_absolute_writes'] -= 1
    elif kind == 'authority-zero-proof': f.authority._keytone_cycle_outputs[0]['proof']['keytone_request_sha256'] = '0'*64
    else: f.authority._second_keytone_ff['value'] = 0
    before = copy.deepcopy(f.authority.snapshot())
    with pytest.raises(Trap): issue_ff(f)
    assert f.authority.snapshot() == before and p.ff_snapshot()['captured_request'] is None


def test_original_native_ff_strh_executes_without_ram_or_input_history_changes(ff_fixture):
    f = ff_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
        cpu.mem_map(base, len(data))
        cpu.mem_write(base, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    f.owner._read, f.owner._regs = cpu.mem_read, lambda n: cpu.reg_read(REGS[n])
    f.authority._read, f.authority._regs = f.owner._read, f.owner._regs
    writes = []
    def write(cpu, offset, width, value, unused):
        args = dict(address=0x80500000+offset, width=width, value=value,
            pc=cpu.reg_read(REGS[15]), sp=cpu.reg_read(REGS[13]))
        assert f.owner.write_override(**args)
        writes.append(args)
    cpu.mmio_map(0x80500000, 0x1000, lambda *unused: pytest.fail('unexpected read'), None, write, None)
    before = copy.deepcopy((f.keytone, f.programming, f.shutdown, f.stop, f.afe, f.owner.zero_snapshot()))
    cpu.emu_start(STORE_PC|1, 0, count=1)
    assert writes == [dict(address=PORT, width=2, value=0xFF, pc=STORE_PC, sp=FRAME_SP)]
    assert f.owner.snapshot()['completed'] and cpu.reg_read(REGS[15]) == STORE_PC+2
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (f.keytone, f.programming, f.shutdown, f.stop, f.afe, f.owner.zero_snapshot()) == before


def test_normal_machine_actual_ff_and_complete_roundtrip_keep_first_wait_pending(actual_ff, tmp_path):
    from tests.ot208_state_comparison import compare
    firmware, archive = os.environ['OT208_UNLOCKED_FIRMWARE'], os.environ['OT208_KEYTONE_POWER_FF_STATE']
    m = savestates.load_state(OT208Machine(firmware, load_profile('profiles/ot208-unlocked.toml')), archive)
    before = copy.deepcopy((m.virtual_keytone_cycle.snapshot(), m.native_audio_programming_cycle.snapshot(),
        m.virtual_third_wt_stop_service.snapshot(), m.keytone_power_output_cycle.zero_snapshot()))
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert m.cpu.reg(15) == STORE_PC+2 and m.instruction_clock() == 199066269
    state = m.keytone_power_output_cycle.snapshot()
    assert state['completed'] and state['ff']['mcu_ff_requests'] == 1
    assert m.virtual_keytone_cycle.snapshot()['native_sleep_return'] is None
    assert int.from_bytes(m.diagnostic_memory_read(0x40005ED8, 4), 'little') == 1896
    assert (m.virtual_keytone_cycle.snapshot(), m.native_audio_programming_cycle.snapshot(),
        m.virtual_third_wt_stop_service.snapshot(), m.keytone_power_output_cycle.zero_snapshot()) == before
    target = tmp_path/'actual-zero-ff.ppst'
    savestates.save_state(m, target)
    restored = savestates.load_state(OT208Machine(firmware, m.profile), target)
    assert compare(m, restored)['equal'] and restored.keytone_power_output_cycle.snapshot() == state
