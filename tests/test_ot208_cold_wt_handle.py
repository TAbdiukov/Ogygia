"""Genuine persisted-cold first SMF allocation, with no reconstructed request."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_wt_stop_service import VirtualWTStopService, STOP_PC, STOP_COMMIT_PC, CONTROL
from phoneemu import savestates
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def actual():
    firmware, directory = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_COLD_WT_PRESTORE_RUN')
    if not firmware or not directory:
        pytest.skip('external image and genuine persisted-cold first WT pre-store archive required')
    directory = Path(directory); path = directory / 'pre-stop.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '05a91309c9d9de03d0c273e428ef6fbd16f6382ff5558b08c6bdd836e6de6e32'
    proof = json.loads((directory / 'proof.json').read_text())
    manifest = json.loads((directory / 'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes'] == [] and proof['old_histories_unchanged']
    assert not proof['guest_patches'] and not proof['reconstructed_history'] and not proof['new_contacts']
    m = savestates.load_state(OT208Machine(firmware,
        OT208Profile(**json.loads((directory / 'selected-profile.json').read_text()))), path)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (85621705, 146942246, STOP_PC)
    assert m.virtual_wt_stop_service._pre is m.virtual_wt_stop_service._request is None
    assert not m.keypad.pressed and m.native_key_event_count == 0
    return m


@pytest.fixture
def source(actual):
    m = actual; policy = m.virtual_wt_stop_service
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)), regs=[m.cpu.reg(n) for n in range(16)],
        cpsr=m.cpu.cpsr, tick=m.device_clock(), pulses=[])
    f.parents = deepcopy((policy._ack(), policy._afe(), policy._vbi(), policy._analog()))
    f.known = tuple(policy._word(CONTROL))
    def read(address, size):
        for begin, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
            if begin <= address < address + size <= begin + len(data):
                return bytes(data[address - begin:address - begin + size])
        pytest.fail('allocated-object guard inspected MMIO or unbounded memory')
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n],
        initial_ack_snapshot=lambda: f.parents[0], afe_start_snapshot=lambda: f.parents[1],
        vbi_snapshot=lambda: f.parents[2], analog_power_snapshot=lambda: f.parents[3],
        sherif_snapshot=policy._sherif, authored_word=lambda address: f.known,
        device_clock=lambda: f.tick, on_irq=lambda: f.pulses.append(f.tick))
    f.owner = VirtualWTStopService(f.image, **f.kwargs)
    return f


def test_actual_handle_comes_from_registered_native_allocation_without_any_input(source):
    f = source; before = bytes(f.low), bytes(f.sram), deepcopy(f.parents)
    assert int.from_bytes(f.low[0x6B624:0x6B628], 'little') == f.regs[4] == 0x12700
    assert f.low[0x12748:0x1277C] == bytes(0x34)
    assert f.owner.observe_native_instruction(STOP_PC)
    assert f.owner._pre['registers'][4] == 0x12700
    assert f.owner._request is None and f.owner.snapshot()['issued_notifications'] == 0
    assert not f.owner.advance() and not f.pulses
    assert (bytes(f.low), bytes(f.sram), f.parents) == before


@pytest.mark.parametrize('kind', ['registry', 'live-r4', 'unaligned-registry', 'out-of-ram', 'callback',
    'player', 'parameter', 'resource-pointer', 'resource-length', 'source-kind', 'channel',
    'dormant-legacy', 'linked-handle', 'state-bit', 'registered-state-bits', 'frame', 'task',
    'pending-afe', 'initial-ack', 'initial-ack-source', 'wrong-control', 'allocator-code'])
def test_unproved_handle_or_changed_actual_source_is_rejected_before_any_request_or_input(source, kind):
    f = source
    addresses = {'registry': 0x6B624, 'callback': 0x12718, 'player': 0x12714,
        'parameter': 0x1271C, 'resource-pointer': 0x1C9EC, 'resource-length': 0x1C9F0,
        'source-kind': 0x1C9F4, 'channel': 0x1C54C + 0x234, 'dormant-legacy': 0x12748,
        'linked-handle': 0x12730, 'state-bit': 0x12728, 'registered-state-bits': 0x6B628,
        'frame': 0x27FE4 + 0x24}
    if kind in addresses: f.low[addresses[kind]] ^= 1
    elif kind == 'live-r4': f.regs[4] = 0x12748
    elif kind in ('unaligned-registry', 'out-of-ram'):
        f.low[0x6B624:0x6B628] = struct.pack('<I', 0x12701 if kind == 'unaligned-registry' else 0x40000000)
    elif kind == 'task': f.sram[0x6594] ^= 1
    elif kind == 'pending-afe': f.parents[1]['mcu_start_requests'] = 0
    elif kind == 'initial-ack': f.parents[0]['issued_test_inputs'] = 0
    elif kind == 'initial-ack-source': f.parents[0]['request']['source'] = 'synthetic-missing-history'
    elif kind == 'wrong-control': f.known = (3, 0xFFFF)
    elif kind == 'allocator-code':
        altered = bytearray(f.image); altered[0x187ECE] ^= 1
        # Use an independent read wrapper; firmware identity is unchanged.
        ordinary = f.owner._read
        f.owner._read = lambda a, n: bytes(altered[a-0x08000000:a-0x08000000+n]) if 0x08000000 <= a < 0x08400000 else ordinary(a, n)
    before = bytes(f.low), bytes(f.sram), deepcopy(f.parents)
    if kind == 'initial-ack':
        assert f.owner.observe_native_instruction(STOP_PC) is False
    else:
        with pytest.raises(Trap): f.owner.observe_native_instruction(STOP_PC)
    assert f.owner._pre is f.owner._request is None
    assert f.owner.snapshot()['issued_notifications'] == 0 and not f.pulses
    assert (bytes(f.low), bytes(f.sram), f.parents) == before


def native_request(f, *, paused=False):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
    from unicorn import arm_const as arm
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
        cpu.mem_map(base, len(data)); cpu.mem_write(base, bytes(data))
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for register, value in zip(ids, f.regs): cpu.reg_write(register, value)
    owner = VirtualWTStopService(f.image, **(f.kwargs | dict(memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]))))
    stores = []
    def code(cpu, pc, width, user):
        if pc == STOP_PC:
            assert owner.observe_native_instruction(pc)
            if paused: assert owner.observe_native_instruction(pc)
        elif pc == STOP_COMMIT_PC:
            f.tick += 1; assert owner.observe_native_instruction(pc); cpu.emu_stop()
    def store(cpu, access, address, width, value, user):
        assert owner.observe_native_store(address, width, value, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
        stores.append((address, width, value, cpu.reg_read(ids[15])))
    cpu.hook_add(UC_HOOK_CODE, code, begin=STOP_PC, end=STOP_COMMIT_PC)
    cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=0x12701, end=0x12701)
    cpu.emu_start(STOP_PC | 1, 0, count=10)
    assert cpu.reg_read(ids[15]) == STOP_COMMIT_PC
    return owner, cpu, stores


@pytest.mark.parametrize('paused', [False, True])
def test_original_strb_captures_actual_allocated_stop_byte_and_preserves_all_old_history(source, paused):
    f = source; before = deepcopy(f.parents)
    owner, cpu, stores = native_request(f, paused=paused)
    expected = bytearray(f.low); expected[0x12701] = 1  # Expected native store, not a guest patch.
    assert bytes(cpu.mem_read(0, len(f.low))) == expected
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert stores == [(0x12701, 1, 1, STOP_PC)]
    assert owner.snapshot()['request']['address'] == 0x12701
    assert owner._pre['registers'][4] == 0x12700 and owner._object_address() == 0x12700
    assert owner.snapshot()['issued_notifications'] == 0 and not f.pulses
    assert f.parents == before
    assert not owner.advance()  # Intrinsic off even after a genuine native request.


def test_later_service_never_rebases_its_captured_handle_to_a_different_registry(source):
    owner, cpu, _ = native_request(source)
    cpu.mem_write(0x6B624, struct.pack('<I', 0x12748))  # Explicit synthetic guard-negative mutation.
    assert owner._object_address() == 0x12700
    owner.enabled = True; source.tick += 2
    with pytest.raises(Trap): owner.advance()
    assert owner.snapshot()['issued_notifications'] == 0 and not source.pulses


def test_request_address_cannot_be_detached_from_its_actual_pre_store_registers(source):
    owner, _cpu, _ = native_request(source)
    owner._request['address'] = 0x12749  # Explicit synthetic receipt corruption.
    with pytest.raises(Trap): owner._object_address()
    assert owner.snapshot()['issued_notifications'] == 0


def test_installed_cold_stop_hook_captures_only_the_original_byte_and_roundtrips(actual, tmp_path):
    from unicorn import UC_HOOK_CODE
    from tests.ot208_state_comparison import compare
    firmware, path, profile = (os.environ['OT208_UNLOCKED_FIRMWARE'],
        Path(os.environ['OT208_COLD_WT_PRESTORE_RUN']) / 'pre-stop.ppst', actual.profile)
    m = savestates.load_state(OT208Machine(firmware, profile), path)
    before = deepcopy((m.virtual_initial_playback_ack.snapshot(), m.dsp_runtime_request.snapshot(),
        m.dsp_runtime_request_epoch.snapshot(), m.virtual_receive_job_underflow.snapshot(), m.keypad.snapshot()))
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    def stop(uc, pc, width, user):
        if m.pending is None: m.pending = ('stop', 'cold_stop_commit'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=STOP_COMMIT_PC, end=STOP_COMMIT_PC)
    try: assert m.run(1, quantum=100) == 'cold_stop_commit'
    finally: m.uc.hook_del(hook)
    owner = m.virtual_wt_stop_service
    assert owner._request['address'] == 0x12701 and owner._pre['registers'][4] == 0x12700
    assert owner.snapshot()['issued_notifications'] == 0
    expected = bytearray(low); expected[0x12701] = 1
    assert m.diagnostic_memory_read(0, 0x100000) == expected
    assert m.diagnostic_memory_read(0x40000000, 0xA000) == sram
    assert (m.virtual_initial_playback_ack.snapshot(), m.dsp_runtime_request.snapshot(),
        m.dsp_runtime_request_epoch.snapshot(), m.virtual_receive_job_underflow.snapshot(), m.keypad.snapshot()) == before
    # The native commit armed a real scheduling transition. Do not disarm it
    # merely to archive: let the ordinary run boundary consume it first.
    output = tmp_path / 'cold-first-stop-committed.ppst'
    with pytest.raises(ValueError, match='armed transition: deadline_gate'):
        savestates.save_state(m, output)
    assert not output.exists()
    for _ in range(16):
        assert m.run(1, quantum=1) == 'budget_exhausted'
        if not m.deadline_gate.active: break
    else: pytest.fail('normal native scheduling did not retire its pending transition')
    assert owner.snapshot()['issued_notifications'] == 1 and owner.snapshot()['event_stage'] == 0
    savestates.save_state(m, output)
    clone = savestates.load_state(OT208Machine(firmware, profile), output)
    assert compare(m, clone)['equal']


def test_installed_cold_handle_executes_seven_notifications_to_actual_rf_overlap(actual, tmp_path):
    from unicorn import UC_HOOK_CODE
    from tests.ot208_state_comparison import compare
    firmware, path, profile = (os.environ['OT208_UNLOCKED_FIRMWARE'],
        Path(os.environ['OT208_COLD_WT_PRESTORE_RUN']) / 'pre-stop.ppst', actual.profile)
    m = savestates.load_state(OT208Machine(firmware, profile), path)
    before = deepcopy((m.dsp_runtime_request.snapshot(), m.dsp_runtime_request_epoch.snapshot(),
        m.virtual_receive_job_underflow.snapshot(), m.keypad.snapshot()))
    def stop(uc, pc, width, user):
        if m.pending is None and m.virtual_wt_stop_service._completed == 7:
            m.pending = ('stop', 'cold_wt_rf_overlap'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x0818365E, end=0x0818365E)
    try:
        for _ in range(100):
            result = m.run(1, quantum=100000)
            if result != 'budget_exhausted': break
        assert result == 'cold_wt_rf_overlap'
    finally: m.uc.hook_del(hook)
    state = m.virtual_wt_stop_service.snapshot()
    assert state['request']['address'] == 0x12701
    assert state['issued_notifications'] == state['completed_native_tick_events'] == 7
    assert state['native_state2_observed'] is False
    assert [row['control'] for row in state['virtual_inputs']] == [2] * 6 + [0]
    assert state['captured_native_stop_clear']['address'] == 0x12701
    assert state['captured_native_control3']['value'] == 3 and state['captured_pending_vbi839'] is None
    assert m.diagnostic_memory_read(0x12700, 2) == b'\x05\0'
    assert m.diagnostic_memory_read(0xBB544, 4) == struct.pack('<2H', 2, 0x1002)
    assert m.diagnostic_memory_read(0x45BAC, 16) == struct.pack('<4I', 0x10, 0, 2, 1)
    assert m.diagnostic_memory_read(0x12748, 0x34) == bytes(0x34)
    assert m.virtual_keytone_start.snapshot()['issued_test_inputs'] == 0
    assert m.native_key_event_count == 0
    assert (m.dsp_runtime_request.snapshot(), m.dsp_runtime_request_epoch.snapshot(),
        m.virtual_receive_job_underflow.snapshot(), m.keypad.snapshot()) == before
    output = tmp_path / 'cold-wt-before-native-rf-overlap.ppst'
    savestates.save_state(m, output)
    clone = savestates.load_state(OT208Machine(firmware, profile), output)
    assert compare(m, clone)['equal']
