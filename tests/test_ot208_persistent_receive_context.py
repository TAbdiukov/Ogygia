"""The first nine deliberate zero words after actual persisted cold startup."""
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
from ot208.virtual_receive_underflow import VirtualReceiveUnderflowInputs, READS
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare
from tests.test_ot208_savestates import rewrite


@pytest.fixture(scope='module')
def evidence():
    firmware, path = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_PERSISTENT_UNDERFLOW_STATE')
    if not firmware or not path: pytest.skip('external image and genuine persisted-cold pre-underflow archive required')
    path = Path(path)
    assert sha256(path.read_bytes()).hexdigest() == '4939738af5c3b0ed245a9a3302b712496a2261c23101125be534c7e8e4b61e11'
    manifest = json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes'] == manifest['source_changes_during_copy'] == []
    profile = OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))
    return firmware, path, profile


@pytest.fixture(scope='module')
def actual(evidence):
    m = savestates.load_state(OT208Machine(evidence[0], evidence[2]), evidence[1])
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (47479476, 94348714, 0x081835CE)
    assert m.bpi.output == 0 and m.virtual_receive_underflow._cold_context is None
    assert m.virtual_receive_underflow.snapshot()['issued_test_words'] == 0
    assert m.dsp_runtime_request.snapshot()['request_count'] == 4
    return m


@pytest.fixture
def source(actual):
    m = actual
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)), cpsr=m.cpu.cpsr,
        regs=[m.cpu.reg(n) for n in range(16)], requests=deepcopy(m.dsp_runtime_request.snapshot()),
        timing=deepcopy(m.tdma_clock.snapshot()), clock=m.device_clock())
    def read(address, size):
        for begin,data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
            if begin <= address < address+size <= begin+len(data): return bytes(data[address-begin:address-begin+size])
        pytest.fail('context inspected an unbounded or MMIO source')
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], request_snapshot=lambda: f.requests,
        timing_snapshot=lambda: f.timing, device_clock=lambda: f.clock)
    f.owner = VirtualReceiveUnderflowInputs(f.image, **f.kwargs, enabled=True)
    return f


def issue(f):
    return f.owner.read_override(0x500000B0, 2, pc=0x081835CE, sp=0x40005C1C)


def test_fresh_legacy_state_has_no_descriptor_until_the_actual_approved_first_read(source):
    f = source
    before = bytes(f.low), bytes(f.sram), deepcopy(f.requests), deepcopy(f.timing)
    assert 'native_cold_receive_context' not in f.owner.snapshot()
    assert issue(f) == 0
    state = f.owner.snapshot()
    proof = state['native_cold_receive_context']
    assert state['issued_test_words'] == 1
    assert (proof['fifo_producer'], proof['fifo_consumer']) == (414, 411)
    assert (proof['consumed_callback'], proof['deferred_callback']) == (0xB9E94, 0xB9EAC)
    assert proof['tdma_frame'] == 589 and proof['validation_count'] == 590
    assert proof['interrupted_task'] == 0x29798 and proof['callee_saved_registers'] == [0x13, 1, 0x40007BD4]
    assert (bytes(f.low), bytes(f.sram), f.requests, f.timing) == before
    proof['fifo_consumer'] = 0
    assert f.owner.snapshot()['native_cold_receive_context']['fifo_consumer'] == 411


@pytest.mark.parametrize('register', [8, 9])
def test_unused_inherited_high_registers_are_sealed_from_actual_context_not_an_allowlist(source, register):
    f = source
    f.regs[register] = 0x12345678
    assert issue(f) == 0
    assert f.owner._cold_context['callee_saved_registers'][register-8] == 0x12345678
    f.regs[15] = 0x081835E6; f.regs[2] = 0; f.regs[3] = 0x16
    f.regs[register] ^= 1
    with pytest.raises(Trap): f.owner.read_override(0x500000B6, 2, pc=0x081835E6, sp=0x40005C1C)
    assert f.owner.snapshot()['issued_test_words'] == 1


@pytest.mark.parametrize('kind', ['first-proof', 'later-proof', 'request', 'job', 'fifo-producer', 'fifo-consumer',
    'consumed', 'deferred', 'marker', 'delimiter', 'task', 'task-name', 'task-frame', 'frame', 'code',
    'timing-pair', 'timing-count', 'validation', 'clock', 'asserted', 'filter'])
def test_changed_source_context_or_timing_cannot_supply_even_one_word(source, kind):
    f = source
    if kind == 'first-proof': f.requests['requests'][0]['bpi_prefix_proof']['native_initial_history_sha256'] = '0'*64
    elif kind == 'later-proof': f.requests['requests'][2]['bpi_prefix_proof']['data_writes'] += 1
    elif kind == 'request': f.requests['requests'][3]['queue_consumer'] = 3
    elif kind == 'job': f.requests['requests'][0]['native_job']['issued'] = 8
    elif kind in ('fifo-producer', 'fifo-consumer', 'consumed', 'deferred', 'marker', 'delimiter', 'task-name', 'task-frame', 'filter'):
        address = {'fifo-producer': 0xB9E3C, 'fifo-consumer': 0xB9E40, 'consumed': 0xB9E94,
            'deferred': 0xB9EAC, 'marker': 0xB9E9C, 'delimiter': 0xB9EA4,
            'task-name': 0x297A8, 'task-frame': 0x297C0, 'filter': 0xBAA2C}[kind]
        f.low[address] ^= 1
    elif kind == 'task': f.sram[0x6594] ^= 1
    elif kind == 'frame': f.sram[0x5C1C+0x2C] ^= 1
    elif kind == 'code': f.image = f.image[:0xEBEAC]+b'\0\0'+f.image[0xEBEAE:]
    elif kind == 'timing-pair':
        row = next(row for row in f.timing['timed_events']['recent'] if row.get('kind') == 'dtirq_timing_request')
        row['asserted'] = False
    elif kind == 'timing-count': f.timing['timed_events']['dsp_interrupt_request']['event_counts']['asserted'] = 3
    elif kind == 'validation': f.timing['timed_events']['validation_count'] += 1
    elif kind == 'clock': f.clock += 1
    elif kind == 'asserted': f.timing['timed_events']['dsp_interrupt_request']['asserted'] = True
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot()['issued_test_words'] == 0 and f.owner._cold_context is None


def test_original_native_nine_reads_conversion_filters_and_fifo_execute_unchanged(source):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ
    from unicorn import arm_const as arm
    f = source
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for base,data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram), (0x50000000, bytes(0x1000))):
        cpu.mem_map(base, len(data)); cpu.mem_write(base, bytes(data))
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)]+[arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for register,value in zip(ids, f.regs): cpu.reg_write(register,value)
    f.clock -= 1
    def timing():
        f.timing['last_instruction'] = f.clock
        f.timing['counter'] = (f.clock//32)%5000
        f.timing['timed_events']['total_qbits'] = f.clock//32
        return f.timing
    owner = VirtualReceiveUnderflowInputs(f.image, **(f.kwargs | dict(memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), timing_snapshot=timing)), enabled=True)
    reads=[]
    def code(cpu,pc,size,user):
        if pc == 0x400018D0: cpu.emu_stop()
        else: f.clock += 1
    def read(cpu,access,address,width,value,user):
        pc,sp=cpu.reg_read(ids[15]),cpu.reg_read(ids[13])
        value=owner.read_override(address,width,pc=pc,sp=sp)
        assert value == 0;reads.append((address,pc,width));cpu.mem_write(address,value.to_bytes(width,'little'))
    cpu.hook_add(UC_HOOK_CODE,code)
    cpu.hook_add(UC_HOOK_MEM_READ,read,begin=0x50000000,end=0x50000FFF)
    old = deepcopy(f.requests)
    cpu.emu_start(0x081835CF,0,count=100000)
    assert cpu.reg_read(ids[15]) == 0x400018D0
    assert reads == [(a,p,2) for a,p,v in READS]
    assert owner.snapshot()['issued_test_words'] == 9 and owner._cold_context['fifo_consumer'] == 411
    assert bytes(cpu.mem_read(0x458B4,18)) == struct.pack('<3H',0,0,2)*3
    assert struct.unpack('<4h',cpu.mem_read(0xBAA2C,8)) == (-887,-887,-887,-608)
    assert f.requests == old and old['pending_request_count'] == 4
    assert bytes(cpu.mem_read(0x08000000,len(f.image))) == f.image


def test_normal_machine_first_nine_words_and_complete_state_roundtrip(actual,evidence,tmp_path):
    m = savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    original=deepcopy(m.dsp_runtime_request.snapshot()['requests'])
    for _ in range(2000):
        if m.virtual_receive_underflow.snapshot()['issued_test_words'] == 9: break
        assert m.run(1,quantum=1) == 'budget_exhausted'
    else: pytest.fail('native first pass did not execute its nine reads')
    state=m.virtual_receive_underflow.snapshot()
    assert state['native_cold_receive_context']['fifo_consumer'] == 411
    assert m.dsp_runtime_request.snapshot()['requests'] == original
    target=tmp_path/'nine-actual-persistent-words.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],evidence[2]),target)
    assert compare(m,restored)['equal'] and restored.virtual_receive_underflow.snapshot() == state
    bad=tmp_path/'missing-descriptor.ppst'
    def remove(manifest):
        next(row for row in manifest['graph']['nodes'] if row.get('cls') == 'ot208.virtual_receive_underflow.VirtualReceiveUnderflowInputs')['attrs'].pop('_cold_context')
    rewrite(target,bad,remove)
    with pytest.raises(ValueError,match='Incomplete OT208 state fields'):savestates.load_state(OT208Machine(evidence[0],evidence[2]),bad)


def test_old_unissued_archive_cannot_claim_a_previously_issued_cold_word(evidence,tmp_path):
    bad=tmp_path/'lost-first-receipt.ppst'
    def change(manifest):
        node=next(row for row in manifest['graph']['nodes'] if row.get('cls') == 'ot208.virtual_receive_underflow.VirtualReceiveUnderflowInputs')
        assert '_cold_context' not in node['attrs'];node['attrs']['_next']=1
    rewrite(evidence[1],bad,change)
    with pytest.raises(ValueError,match='lack their actual first-input descriptor'):
        savestates.load_state(OT208Machine(evidence[0],evidence[2]),bad)
