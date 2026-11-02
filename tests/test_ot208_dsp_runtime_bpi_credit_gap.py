"""An actual BPI immediate output is accounted separately from receive stores.

All inputs are external captures. The unchanged native command and BPI helper
execute in isolation; no DSP result or hardware-response adapter is installed.
"""
from collections import deque
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import struct

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
import unicorn.arm_const as arm

from ot208 import dsp_runtime_request as runtime
from ot208.bpi import BPIRegisters
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


def history_digest(records):
    return hashlib.sha256(json.dumps(records, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


@pytest.fixture
def captured(request):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get(getattr(request, 'param', 'OT208_RUNTIME_BPI_GAP_CHECKPOINT'))
    if not firmware or not capture:
        pytest.skip('external unlocked firmware and BPI credit-gap checkpoint are not configured')
    root = Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    host = json.loads((root / 'dsp-request-host-state.json').read_text())
    image = load_unlocked(firmware)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size, data in ((0, 0x100000, (root / 'low-ram.bin').read_bytes()),
        (0x40000000, 0xA000, (root / 'sram.bin').read_bytes()),
        (0x08000000, 0x400000, image), (0x50000000, 0x1000, bytes(0x1000)),
        (0x80230000, 0x1000, bytes(0x1000))):
        cpu.mem_map(address, size)
        cpu.mem_write(address, data)
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    bsi = deepcopy(diagnostic['bsi'])
    for field in ('write_controls', 'data_registers'):
        bsi[field] = {int(key): value for key, value in bsi[field].items()}
    # Restore exact prior native BPI metadata, not reset or inferred buffers.
    prior = diagnostic['bpi']
    bpi = BPIRegisters(enable_registers=True)
    for name in ('petev', 'control_writes', 'data_writes', 'opaque_enable_writes', 'event_enable_writes'):
        setattr(bpi, name, prior[name])
    bpi.pin_drive, bpi.output = prior['pin_drive_configuration'], prior['immediate_output']
    for name in ('write_slots', 'active_slots', 'event_enable_bus_writes'):
        setattr(bpi, name, {int(key): value for key, value in prior[name].items()})
    bpi.event_enable_fields = list(prior['event_enable_fields'])
    bpi.recent_writes = deque(deepcopy(prior['recent_writes']), maxlen=64)
    def forbidden_mode_read(*args, **kwargs):
        pytest.fail('capturing a command must not publish mode data or a DSP result')
    model = runtime.DSPRuntimeRequestCapture(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), peer_snapshot=lambda: diagnostic['dsp_boot_peer'],
        bsi_snapshot=lambda: bsi, bpi_snapshot=bpi.snapshot,
        tdma_enable_snapshot=lambda: {int(key): value for key, value in
            bsi['passive_timed_slot_configuration']['tdma_enables_at_last_control_write'].items()},
        configuration_snapshot=lambda: diagnostic['dsp_configuration'],
        fresh_mode_readback=forbidden_mode_read)
    bound = host.pop('mode_callbacks_were_bound')
    assert bound is True and len(host['_requests']) == diagnostic['dsp_runtime_request']['request_count']
    for record in host['_requests']:
        for field in ('bsi_data_words', 'bpi_data_words'):
            record[field] = {int(key): value for key, value in record[field].items()}
    host['_mode_baseline'] = tuple(host['_mode_baseline'])
    for name, value in host.items():
        setattr(model, name, value)
    model._mode_binding_at_request = model._mode_callbacks
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(ids, diagnostic['registers']['registers']):
        cpu.reg_write(register, value)
    writes, reads = [], []
    def command(uc, access, address, width, value, user):
        writes.append((cpu.reg_read(ids[15]), address, width, value))
        assert model.write_override(address, width, value, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
    def bpi_write(uc, access, address, width, value, user):
        bpi.write(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_WRITE, command, begin=0x50000000, end=0x50000FFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, bpi_write, begin=0x80230000, end=0x80230FFF)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda uc, access, address, width, value, user: reads.append((address, width)),
                 begin=0x50000000, end=0xFFFFFFFF)
    return dict(cpu=cpu, ids=ids, model=model, bsi=bsi, bpi=bpi, image=image,
                diagnostic=diagnostic, writes=writes, reads=reads)


def admit_native_549(c):
    c['cpu'].emu_start(runtime.REQUEST_PC | 1, runtime.REQUEST_PC + 2, count=1)


def prepare_native_550(c):
    cpu, ids, model = c['cpu'], c['ids'], c['model']
    # This is the next actual queued record. Its ordinary dequeue/frame and
    # independent BSI prefix are declared test fixtures; the BPI helper and
    # final command store below execute unchanged native instructions.
    sp = model._sp
    cpu.mem_write(0xBB624, struct.pack('<I', 550))
    cpu.mem_write(sp + 0x18, bytes(cpu.mem_read(0xBB628 + 12, 12)))
    cpu.mem_write(sp + 0x28, struct.pack('<I', runtime.ROW + 6))
    cpu.mem_write(sp + 0x2C, struct.pack('<I', runtime.ROW + 2))
    cpu.mem_write(0x45A28, bytes((1, 2, 1)))
    cpu.reg_write(ids[14], 0x40009FF1)
    cpu.emu_start(0x081985E5, 0x40009FF0, count=100)
    c['bsi']['passive_timed_slot_configuration']['control_write_count'] = 2750
    for number, value in {0: 3, 1: 0x50000084, 2: 0x50000080, 4: 1, 5: 1, 6: 1,
        7: 0xBB544, 12: 0x080EDE11, 13: sp, 14: 0x080EE047}.items():
        cpu.reg_write(ids[number], value)


def test_actual_native_549_accounts_exact_gap_and_preserves_original_history(captured):
    c, model = captured, captured['model']
    original = deepcopy(model.snapshot()['requests'])
    digest, baseline, binding = history_digest(original), model._mode_baseline, model._mode_binding_at_request
    before_bpi = deepcopy(c['bpi'].snapshot())
    admit_native_549(c)
    state = model.snapshot()
    assert state['request_count'] == state['pending_request_count'] == 549
    assert state['requests'][:548] == original and history_digest(state['requests'][:548]) == digest
    assert model._mode_baseline == baseline and model._mode_binding_at_request is binding
    assert model._first_four_request_digest == c['diagnostic']['virtual_receive_underflow']['pending_request_digest']
    proof = state['requests'][-1]['bpi_prefix_proof']
    assert proof['previous_data_writes'] == 2745 and proof['data_writes'] == 2751
    assert proof['intervening_data_writes'] == proof['accounted_intervening_data_writes'] == 1
    assert proof['anchor_request_sha256'] == history_digest(original[-1])
    assert c['bpi'].snapshot() == before_bpi and c['writes'] == [(runtime.REQUEST_PC, runtime.COMMAND_SLOTS[0], 2, 3)]
    assert c['reads'] == [] and bytes(c['cpu'].mem_read(0x08000000, len(c['image']))) == c['image']
    query = model.request_snapshot_for(549)
    query['request']['bpi_prefix_proof']['data_writes'] = 0
    assert model.request_snapshot_for(549)['request']['bpi_prefix_proof']['data_writes'] == 2751
    with pytest.raises(Trap, match='pending without an implemented DSP response'):
        model.read_override(0x500000B0, 2)


@pytest.mark.parametrize('failure', ['missing_gap_count', 'extra_count', 'missing_history', 'gap_value',
    'gap_order', 'prior_prefix', 'latest_prefix', 'control_count', 'prior_credit', 'current_credit', 'native_code'])
def test_549_gap_is_exact_and_failed_admission_preserves_all_records(captured, failure):
    c, model, bpi = captured, captured['model'], captured['bpi']
    if failure == 'missing_gap_count': bpi.data_writes -= 1
    elif failure == 'extra_count': bpi.data_writes += 1
    elif failure == 'missing_history': bpi.recent_writes.clear()
    elif failure == 'gap_value': bpi.recent_writes[-10]['value'] = 1
    elif failure == 'gap_order': bpi.recent_writes[-11], bpi.recent_writes[-10] = bpi.recent_writes[-10], bpi.recent_writes[-11]
    elif failure == 'prior_prefix': model._requests[-1]['bpi_data_words'][0x80230034] ^= 1
    elif failure == 'latest_prefix': bpi.write_slots[1] ^= 1
    elif failure == 'control_count': bpi.control_writes -= 1
    elif failure == 'prior_credit': model._requests[-1]['native_job']['issue_limit'] = 1096
    elif failure == 'current_credit': c['cpu'].mem_write(runtime.JOB + 0x1C, struct.pack('<I', 548))
    else: c['cpu'].mem_write(0x081927B6, b'\x00\x00')
    before = deepcopy(model.snapshot())
    with pytest.raises(Trap):
        admit_native_549(c)
    assert model.snapshot() == before


def test_next_native_five_stores_advance_actual_cursor_and_another_extra_stays_strict(captured):
    c, model = captured, captured['model']
    admit_native_549(c)
    prepare_native_550(c)
    assert c['bpi'].data_writes == 2756
    c['cpu'].emu_start(0x080EE047, 0x080EE050, count=10)
    proof = model.trace_snapshot()['latest_request']['bpi_prefix_proof']
    assert proof['logical_serial'] == 550 and proof['previous_data_writes'] == 2751
    assert proof['data_writes'] == 2756 and proof['intervening_data_writes'] == 0
    assert model.snapshot()['pending_request_count'] == 550 and c['reads'] == []
    assert c['bpi'].snapshot()['recent_writes'][-5:] == [
        dict(address=address, width=2, value=value) for address, value in
        ((0x80230014, 0), (0x80230018, 48), (0x8023001C, 48), (0x80230020, 0), (0x80230094, 0))]
    # A repeated/extra event cannot be normalized into another five-store prefix.
    before = model.snapshot()
    c['bpi'].data_writes += 1
    with pytest.raises(Trap):
        model._bpi_prefix_proof(c['bpi'].snapshot(), before['requests'][-1]['bpi_data_words'], 550,
                                before['requests'][-1]['native_job'])
    assert model.snapshot() == before
