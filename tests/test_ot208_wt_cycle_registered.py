"""Real second-1 stop operands; malformed mutations are isolated fixtures.

No desktop input or new virtual event is used here.  The external checkpoint
already contains the one held second-1 DOWN and its native pending stop.
"""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE

from phoneemu.errors import Trap
from phoneemu.savestates import load_state
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_wt_stop_service import STOP_PC, STOP_COMMIT_PC
from ot208 import wt_cycle_object
from tests import test_ot208_virtual_wt_stop_cycle as legacy


@pytest.fixture(scope='module')
def actual():
    firmware, state = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_WT_STOP_INITIAL_STATE')
    if not firmware or not state:
        pytest.skip('external image and genuine released-first1/held-second1 pre-stop state required')
    archive = Path(state)
    settings = json.loads((archive.parent / 'diagnostic.json').read_text())['settings']
    m = load_state(OT208Machine(firmware, OT208Profile(**settings)), archive)
    assert m.cpu.reg(15) == 0x080E90C4 and m.instruction_clock() == 212011350
    assert m.device_clock() == 392966312 and m.diagnostic_memory_read(0x6B624, 4) == bytes.fromhex('d8270100')
    assert m.keypad.pressed == {11} and m.keypad.snapshot()['edge_count'] == 9
    return m


@pytest.fixture
def fixture(actual):
    f = legacy.fixture.__wrapped__(actual)
    # The original ADD-PC dispatch at C4 produces the real CE operands; no register
    # or RAM rewrite is used to manufacture the new request context.
    f.cpu.emu_start(0x080E90C5, STOP_PC, count=8)
    assert f.cpu.reg_read(legacy.REGS[15]) == STOP_PC
    assert f.cpu.reg_read(legacy.REGS[4]) == 0x127D8
    return f


def request(f):
    stop_byte = f.owner._object_address() + 1
    def code(cpu, pc, width, user):
        assert f.owner.observe_native_instruction(pc)
        if pc == STOP_COMMIT_PC:
            cpu.emu_stop()
    def store(cpu, access, address, width, value, user):
        assert f.owner.observe_native_store(address, width, value,
            pc=cpu.reg_read(legacy.REGS[15]), sp=cpu.reg_read(legacy.REGS[13]))
        f.clock['now'] += 1
    hooks = (f.cpu.hook_add(UC_HOOK_CODE, code, begin=STOP_PC, end=STOP_COMMIT_PC),
        f.cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=stop_byte, end=stop_byte))
    try:
        f.cpu.emu_start(STOP_PC | 1, 0, count=2)
    finally:
        for hook in hooks:
            f.cpu.hook_del(hook)


def test_native_one_byte_request_keeps_prior_histories_and_spent_budgets(fixture):
    f = fixture
    before = deepcopy((f.stops, f.starts, f.sources))
    request(f)
    s = f.owner.snapshot()
    assert s['request']['address'] == 0x127D9
    assert s['request']['source'] == 'continuously-observed-native-stop-cycle'
    assert s['request']['am_cursor_before'] == 7 and s['request']['shutdown_slot'] == 0x45BF4
    assert s['recorded_native_stop_requests'] == 1 and s['issued_notifications'] == 0
    assert s['enabled'] is False and not f.owner.advance() and f.pulses == []
    assert (f.stops, f.starts, f.sources) == before
    expected = bytearray(f.low)
    expected[0x127D9] = 1
    assert bytes(f.cpu.mem_read(0, len(expected))) == expected
    assert bytes(f.cpu.mem_read(0x40000000, len(f.sram))) == f.sram
    assert bytes(f.cpu.mem_read(0x12748, 0x34)) == bytes(0x34)


@pytest.mark.parametrize('kind', ['missing-descriptor', 'descriptor-handle', 'descriptor-bool',
    'descriptor-hash', 'descriptor-padding', 'program-parent', 'program-epoch',
    'prior-clear', 'prior-clear-bool', 'prior-budget', 'start-budget', 'start-request',
    'start-wait', 'start-cursor', 'program-cursor'])
def test_changed_owned_ancestry_never_creates_a_request(fixture, kind):
    f = fixture
    program = f.sources['native_audio_programming_cycle']
    proof = program['captured_native_request']['initial_followup_request']
    if kind == 'missing-descriptor': del program['captured_native_request']['initial_followup_request']
    elif kind == 'descriptor-handle': proof['handle_address'] += 4
    elif kind == 'descriptor-bool': proof['frame_words'][0] = True
    elif kind == 'descriptor-hash': proof['evidence_sha256'] = '0' * 64
    elif kind == 'descriptor-padding': proof['request_words'][0] ^= 0x100
    elif kind == 'program-parent': program['predecessor_history_sha256'] = '0' * 64
    elif kind == 'program-epoch': program['cycle_serial'] = 5
    elif kind == 'prior-clear': f.stops[0]['captured_native_stop_clear']['address'] = 0x12749
    elif kind == 'prior-clear-bool': f.stops[1]['captured_native_stop_clear']['value'] = False
    elif kind == 'prior-budget': f.stops[0]['issued_notifications'] = 6
    elif kind == 'start-budget': f.starts[-1]['issued_test_inputs'] = 1
    elif kind == 'start-request': f.starts[-1]['accepted_native_store'] = None
    elif kind == 'start-wait': f.starts[-1]['native_sleep_return']['kernel_clock'] -= 1
    elif kind == 'start-cursor': f.starts[-1]['observed_absolute_writes'] -= 1
    elif kind == 'program-cursor': program['observed_absolute_writes'] -= 1
    if kind == 'prior-budget':
        assert not f.owner.observe_native_instruction(STOP_PC)
    else:
        with pytest.raises(Trap):
            f.owner.observe_native_instruction(STOP_PC)
    assert f.owner._request is None and f.pulses == []


@pytest.mark.parametrize('address', [0x6B624, 0x127D8 + 0x14, 0x127D8 + 0x18,
    0x1C9EC, 0x1C54C + 8, 0x1C54C + 0x234, 0x6B63C, 0x6B578,
    0x27FE4 + 0x24, 0x27FE4 + 0x64, 0x45B7C, 0x45BB4, 0x080E90CE])
def test_changed_live_native_operands_remain_diagnostic(fixture, address):
    f = fixture
    old = bytes(f.cpu.mem_read(address, 1))
    f.cpu.mem_write(address, bytes([old[0] ^ 1]))
    with pytest.raises(Trap):
        f.owner.observe_native_instruction(STOP_PC)
    assert f.owner._request is None and f.pulses == []


@pytest.mark.parametrize('width,value,pc,sp', [(2, 1, STOP_PC, 0x27FE4),
    (1, 0, STOP_PC, 0x27FE4), (1, 1, STOP_PC + 2, 0x27FE4),
    (1, 1, STOP_PC, 0x27FEC)])
def test_wrong_stop_store_cannot_commit(fixture, width, value, pc, sp):
    f = fixture
    assert f.owner.observe_native_instruction(STOP_PC)
    with pytest.raises(Trap):
        f.owner.observe_native_store(0x127D9, width, value, pc=pc, sp=sp)
    assert f.owner._saw_store is False and f.owner._request is None


def test_retained_request_does_not_read_freed_med_packet_or_ilm(fixture):
    f = fixture
    read = f.owner._read
    def bounded(address, size):
        assert not any(address < a + n and a < address + size for a, n in ((0x12820, 36), (0x28078, 16)))
        return read(address, size)
    f.owner._read = bounded
    request(f)
    assert f.owner._request['address'] == 0x127D9


def test_after_pre_the_registry_cannot_rebase_the_owned_request(fixture):
    f = fixture
    assert f.owner.observe_native_instruction(STOP_PC)
    f.cpu.mem_write(0x6B624, (0x12748).to_bytes(4, 'little'))
    assert f.owner._object_address() == 0x127D8
    with pytest.raises(Trap):
        f.owner._registered()


def test_held_stop_without_continuous_pre_does_not_create_credit(fixture):
    f = fixture
    f.cpu.mem_write(0x127D9, b'\x01')  # Deliberately malformed isolated fixture.
    f.cpu.reg_write(legacy.REGS[15], STOP_COMMIT_PC)
    assert not f.owner.observe_native_instruction(STOP_COMMIT_PC)
    assert f.owner._request is None and not f.owner.advance()


def test_ordinary_store_before_a_request_does_not_inspect_future_programming(fixture):
    f = fixture
    f.owner._programming = lambda: pytest.fail('unclaimed ordinary store read future programming')
    assert not f.owner.observe_native_store(0x45BB4, 4, 7, pc=0x080D9F8E, sp=0x40005BF0)


@pytest.mark.parametrize('kind', ['lost-pre', 'pre-bool', 'request-address', 'request-value', 'request-time',
    'request-parent', 'both-parents', 'parent-type', 'am-baseline', 'am-slot', 'queue-baseline'])
def test_retained_archive_proof_cannot_lose_or_rebase_actual_request(fixture, kind):
    f = fixture
    request(f)
    if kind == 'lost-pre': f.owner._pre = None
    elif kind == 'pre-bool':
        values = list(f.owner._pre['registers']); values[0] = True
        f.owner._pre['registers'] = tuple(values)
    elif kind == 'request-address': f.owner._request['address'] = 0x12749
    elif kind == 'request-value': f.owner._request['value'] = True
    elif kind == 'request-time': f.owner._request['commit_device_tick'] = f.owner._pre['device_tick'] - 1
    elif kind == 'request-parent': f.owner._request['parents'] = {}
    elif kind == 'both-parents': f.owner._request['parents'] = f.owner._pre['parents'] = {}
    elif kind == 'parent-type': f.owner._pre['parents']['analog'] = True
    elif kind == 'am-baseline': f.owner._am_before = bytes(80)
    elif kind == 'am-slot': f.owner._am_slot += 8
    elif kind == 'queue-baseline': f.owner._register_queue_before = bytes(40)
    with pytest.raises(Trap): f.owner.validate_state()


def test_retained_validation_uses_owned_records_after_med_lifetime(fixture):
    f = fixture
    request(f)
    f.owner._read = lambda *args: pytest.fail('retained validation read expired live memory')
    f.owner.validate_state()


def test_exact_old_native_epoch_keeps_legacy_source_and_snapshot_shape():
    firmware, state = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_WT_STOP_CYCLE_STATE')
    if not firmware or not state:
        pytest.skip('external original fourth-stop archive required for unchanged B branch')
    archive = Path(state)
    d = archive.parent / 'boundary-diagnostic.json'
    if not d.exists(): d = archive.parent / 'diagnostic.json'
    m = load_state(OT208Machine(firmware, OT208Profile(**json.loads(d.read_text())['settings'])), archive)
    f = legacy.fixture.__wrapped__(m)
    assert wt_cycle_object.descriptor(f.owner) is None and f.owner._object_address() == 0x12748
    legacy.request(f)
    s = f.owner.snapshot()
    assert s['request']['address'] == 0x12749 and s['request']['am_cursor_before'] == 7
    assert set(s['request']) == {'source', 'address', 'width', 'value', 'pc', 'frame_sp',
        'store_device_tick', 'commit_device_tick', 'parents', 'cycle_serial', 'am_cursor_before', 'shutdown_slot'}
    assert s['policy'] == 'EXPLICIT VIRTUAL POLICY: seven notifications/42 reads for this fresh native playing-stop epoch'
