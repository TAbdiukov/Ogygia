"""Actual cycle3 nonzero/low2 archives and labelled isolated guard fixtures.

No test patches a running firmware or supplies a DSP result, zero read,
interrupt, callback or additional virtual input.
"""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace
import zipfile

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.analog_audio_power_request import AnalogAudioPowerRequest
from ot208.analog_shutdown_output_cycle import AnalogShutdownOutputCycle
from ot208.opaque_analog_audio_power_read import ADDRESS, READ_PC, FRAME_SP, PATH
from ot208.opaque_analog_audio_power_low2_clear import (
    READ_PC as LOW2_PC, FRAME_SP as LOW2_SP, STORE_PC, PATH as LOW2_PATH)
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare, fingerprint


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
PARENTS = dict(stop='virtual_third_wt_stop_service', off='opaque_third_audio_off_control',
    afe='afe_pending_audio_start', prior_read='opaque_second_analog_audio_power_read',
    prior_low2='opaque_second_analog_audio_power_low2_clear',
    zero='analog_second_keytone_queued_zero', ff='analog_second_keytone_queued_ff')


@pytest.fixture(scope='module')
def evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_ANALOG_SHUTDOWN_CYCLE_CHECKPOINT')
    if not firmware or not capture:
        pytest.skip('external unlocked image and actual cycle3 pre-D8EE8 checkpoint are required')
    root = Path(capture)
    d = json.loads((root / 'boundary-diagnostic.json').read_text())
    assert (d['instruction_admissions'], d['device_clock_ticks']) == (199045609, 365869261)
    assert d['registers']['registers'][15] == READ_PC
    manifest = json.loads((root / 'execution-source-manifest.json').read_text())
    assert manifest['source_changes'] == []
    hashes = json.loads((root / 'capture-hashes.json').read_text())
    for name in ('boundary-diagnostic.json', 'low-ram.bin', 'sram.bin', 'next-boundary.ppst'):
        assert sha256((root / name).read_bytes()).hexdigest() == hashes[name]
    # The runner's standalone RAM files describe its later1000-step observation.
    # The genuine pre-read archive is the coherent memory source for this PC.
    with zipfile.ZipFile(root / 'next-boundary.ppst') as archive:
        low = archive.read('memory/00000000.bin')
        sram = archive.read('memory/40000000.bin')
    return SimpleNamespace(root=root, diagnostic=d, image=load_unlocked(firmware)[0].data,
                           low=low, sram=sram)


@pytest.fixture
def f(evidence):
    d = evidence.diagnostic
    c = SimpleNamespace(image=evidence.image, diagnostic=d, low=bytearray(evidence.low),
        sram=bytearray(evidence.sram), regs=d['registers']['registers'][:], backing={ADDRESS: 0xFF},
        **{name: deepcopy(d[key]) for name, key in PARENTS.items()})
    def read(a, n):
        if 0x08000000 <= a < a+n <= 0x08400000:
            return c.image[a-0x08000000:a-0x08000000+n]
        source, offset = (c.sram, a-0x40000000) if a >= 0x40000000 else (c.low, a)
        return bytes(source[offset:offset+n])
    c.read = read
    c.analog = AnalogAudioPowerRequest(c.image, c.backing, memory_read=read,
        registers=lambda n: c.regs[n], afe_start_snapshot=lambda: c.afe,
        vbi_snapshot=lambda: d['vbi_pending_audio_notification'], enabled=True)
    # Actual host output records, copied solely into this isolated component.
    for private, public in (('_request', 'captured_request'),
            ('_pending_ff_restart', 'captured_pending_ff_restart'),
            ('_second_shutdown_low2', 'captured_second_shutdown_low2_clear'),
            ('_second_keytone_zero', 'captured_second_keytone_zero'),
            ('_second_keytone_ff', 'captured_second_keytone_ff')):
        setattr(c.analog, private, deepcopy(d['analog_audio_power_request'][public]))
    assert c.analog.snapshot() == d['analog_audio_power_request']
    c.kwargs = dict(memory_read=read, registers=lambda n: c.regs[n],
        authored_power_word=lambda: c.backing[ADDRESS], analog_power_snapshot=c.analog.snapshot,
        stop_snapshot=lambda: c.stop, audio_off_snapshot=lambda: c.off,
        afe_start_snapshot=lambda: c.afe, prior_read_snapshot=lambda: c.prior_read,
        prior_low2_snapshot=lambda: c.prior_low2, zero_snapshot=lambda: c.zero,
        ff_snapshot=lambda: c.ff, record_partial_clear=c.analog.record_shutdown_cycle_low2)
    c.owner = AnalogShutdownOutputCycle(c.image, **c.kwargs)
    return c


def issue(f, **changes):
    f.owner.enabled = True
    args = dict(address=ADDRESS, width=2, pc=READ_PC, sp=FRAME_SP, r2=0)
    args.update(changes)
    return f.owner.read_override(**args)


def cpu_for(f):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image),
                             (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(base, size)
        cpu.mem_write(base, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs):
        cpu.reg_write(reg, value)
    return cpu


def run_nonzero(f):
    cpu = cpu_for(f)
    owner = AnalogShutdownOutputCycle(f.image, **dict(f.kwargs,
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n]), enabled=True))
    paths, reads, writes = [], [], []
    def read(uc, offset, width, user):
        pc = uc.reg_read(REGS[15])
        reads.append((0x80500000+offset, width, pc))
        return owner.read_override(0x80500000+offset, width, pc=pc,
            sp=uc.reg_read(REGS[13]), r2=uc.reg_read(REGS[2]))
    def write(uc, offset, width, value, user):
        owner.write_override(0x80500000+offset, width, value,
            pc=uc.reg_read(REGS[15]), sp=uc.reg_read(REGS[13]))
    def global_write(uc, access, address, size, value, user):
        writes.append((address, size, value))
        owner.observe_guest_write(address, size, value, pc=uc.reg_read(REGS[15]))
    def code(uc, pc, width, user):
        paths.append(pc)
        if owner.sequence_pending:
            owner.observe_instruction(pc, r0=uc.reg_read(REGS[0]), r1=uc.reg_read(REGS[1]),
                r2=uc.reg_read(REGS[2]), cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR), sp=uc.reg_read(REGS[13]))
        if pc == PATH[-1]: uc.emu_stop()
    cpu.mmio_map(0x80500000, 0x1000, read, None, write, None)
    cpu.hook_add(UC_HOOK_MEM_WRITE, global_write)
    hook = cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(READ_PC | 1, 0, count=32)
    cpu.hook_del(hook)
    return cpu, owner, paths, reads, writes


def constructed_low2(f):
    """Explicit synthetic next-context fixture; not a captured L1AUDIO arrival."""
    cpu, owner, *_ = run_nonzero(f)
    for offset, value in ((0x20, 0x45B74), (0x34, 0x080E9673),
                           (0x54, 0x081D79E1), (0x5C, 0x08101AE3)):
        cpu.mem_write(LOW2_SP+offset, struct.pack('<I', value))
    values = [4, 0x80500200, 0, 0, 0x45BA4, 0x45B24, 0, 0, 19, 1,
              0x400054B0, 0x40007BD4, 0, LOW2_SP, 0x081AD6EB, LOW2_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x60000033)
    for reg, value in zip(REGS, values): cpu.reg_write(reg, value)
    return cpu, owner


def test_intrinsic_off_and_unproved_stop_do_not_observe_guest_or_supply_data(f):
    f.owner._read = f.owner._regs = lambda *a: pytest.fail('unproved read consulted guest state')
    before = f.owner.snapshot()
    assert f.owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP) is None
    assert f.owner.snapshot() == before
    f.owner.enabled = True
    f.stop['native_state2_observed'] = False
    assert f.owner.read_override(ADDRESS, 2, pc=0, sp=0) is None
    assert not f.owner.snapshot()['nonzero_read']['issued']


def test_actual_cycle3_admits_known_low5_only_and_preserves_every_prior_record(f):
    before = deepcopy((f.analog.snapshot(), f.stop, f.off, f.afe, f.prior_read,
                       f.prior_low2, f.zero, f.ff)), bytes(f.low), bytes(f.sram)
    assert issue(f) == 0x1F and f.owner.pending
    assert f.owner.snapshot()['known_mask'] == 0x1F and f.owner.snapshot()['unknown_mask'] == 0xFFE0
    assert before == (deepcopy((f.analog.snapshot(), f.stop, f.off, f.afe, f.prior_read,
                               f.prior_low2, f.zero, f.ff)), bytes(f.low), bytes(f.sram))


@pytest.mark.parametrize('bad', ('width', 'bool_width', 'pc', 'sp', 'r2arg', 'r0', 'r1', 'r2',
    'queue', 'AM', 'flags', 'object', 'ring', 'frame', 'copy', 'word', 'stop', 'stop_binding',
    'stop_source', 'stop_event', 'off_mask', 'off_complete', 'old_read', 'old_clear', 'zero',
    'ff', 'gain', 'cursor', 'zero_hash', 'source_hash', 'authority'))
def test_changed_actual_proof_rejects_without_admission_or_publication(f, bad):
    args = {}
    if bad == 'width': args['width'] = 4
    elif bad == 'bool_width': args['width'] = True
    elif bad == 'pc': args['pc'] = READ_PC+2
    elif bad == 'sp': args['sp'] = FRAME_SP+4
    elif bad == 'r2arg': args['r2'] = 1
    elif bad in ('r0', 'r1', 'r2'): f.regs[int(bad[1:])] ^= 1
    elif bad in ('queue', 'AM', 'flags', 'object', 'ring'):
        address = dict(queue=0x45B80, AM=0x45BB8, flags=0x45B74, object=0x12748, ring=0x6B63C)[bad]
        f.low[address] ^= 1
    elif bad in ('frame', 'copy'):
        address = FRAME_SP+0x44 if bad == 'frame' else 0x40003200
        f.sram[address-0x40000000] ^= 1
    elif bad == 'word': f.backing[ADDRESS] = 0
    elif bad == 'stop': f.stop['issued_notifications'] = 8
    elif bad == 'stop_binding': f.stop['request']['parents']['analog'] = '0'*64
    elif bad == 'stop_source': f.stop['request']['source'] = 'reconstructed'
    elif bad == 'stop_event': f.stop['virtual_inputs'][-1]['control'] = 2
    elif bad == 'off_mask': f.off['known_mask'] = 0xFFFF
    elif bad == 'off_complete': f.off['completed'] = False
    elif bad == 'old_read': f.prior_read['completed'] = False
    elif bad == 'old_clear': f.prior_low2['representative'] = 0
    elif bad == 'zero': f.zero['mcu_zero_requests'] = 2
    elif bad == 'ff': f.ff['captured_request']['value'] = 0
    elif bad == 'gain': f.ff['captured_request']['proof']['known_gain_word'] = True
    elif bad == 'cursor': f.ff['captured_request']['proof']['keytone_observed_write_count'] = 0
    elif bad == 'zero_hash': f.ff['captured_request']['proof']['zero_request_sha256'] = '0'*64
    elif bad == 'source_hash': f.zero['captured_request']['proof']['source_analog_history_sha256'] = '0'*64
    elif bad == 'authority': f.analog._second_keytone_ff['value'] = 0
    before = f.owner.snapshot(), f.analog.snapshot(), dict(f.backing)
    with pytest.raises(Trap): issue(f, **args)
    assert (f.owner.snapshot(), f.analog.snapshot(), f.backing) == (dict(before[0], enabled=True), before[1], before[2])


def test_actual_native_nine_instruction_branch_converges_without_ram_or_parent_changes(f):
    before = deepcopy((f.analog.snapshot(), f.stop, f.off, f.prior_read, f.prior_low2, f.zero, f.ff))
    cpu, owner, paths, reads, writes = run_nonzero(f)
    assert paths == [READ_PC, *PATH] and reads == [(ADDRESS, 2, READ_PC)] and writes == []
    assert owner.snapshot()['nonzero_read']['completed'] and not owner.pending
    assert not owner.snapshot()['low2_clear']['issued']
    assert cpu.reg_read(REGS[0]) == 1 and cpu.reg_read(REGS[1]) == 0
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x60000033
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert before == (f.analog.snapshot(), f.stop, f.off, f.prior_read, f.prior_low2, f.zero, f.ff)


def test_constructed_low2_fragment_runs_original_thirteen_instructions_and_publishes_only_masked_output(f):
    cpu, owner = constructed_low2(f)
    source = deepcopy(f.analog.snapshot())
    reads, writes, path = [], [], []
    # Replace the previous mapping with this same owner's normal dispatch.
    cpu.mem_unmap(0x80500000, 0x1000)
    def read(uc, offset, width, user):
        reads.append((offset, width))
        return owner.read_override(0x80500000+offset, width, pc=uc.reg_read(REGS[15]),
            sp=uc.reg_read(REGS[13]), r2=uc.reg_read(REGS[2]))
    def write(uc, offset, width, value, user):
        writes.append((offset, width, value))
        assert owner.write_override(0x80500000+offset, width, value,
            pc=uc.reg_read(REGS[15]), sp=uc.reg_read(REGS[13]))
    cpu.mmio_map(0x80500000, 0x1000, read, None, write, None)
    def code(uc, pc, width, user):
        path.append(pc)
        if owner.sequence_pending:
            owner.observe_instruction(pc, r0=uc.reg_read(REGS[0]), r1=uc.reg_read(REGS[1]),
                r2=uc.reg_read(REGS[2]), cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR), sp=uc.reg_read(REGS[13]))
        if pc == LOW2_PATH[-1]: uc.emu_stop()
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(LOW2_PC | 1, 0, count=32)
    assert path == [LOW2_PC, *LOW2_PATH] and reads == [(0x208, 2)]
    assert writes == [(0x208, 2, 0x1C)]
    expected = deepcopy(source)
    expected.update(authored_configuration_word=0x1C, mcu_shutdown_cycle_low2_clears=1,
        captured_shutdown_cycle_low2=[owner._publication()],
        partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
    assert f.analog.snapshot() == expected and f.backing[ADDRESS] == 0x1C
    assert owner.snapshot()['nonzero_read']['completed'] and owner.snapshot()['low2_clear']['completed']
    assert owner.snapshot()['unknown_mask'] == 0xFFE0 and not owner.pending
    with pytest.raises(Trap): f.analog.read_override(ADDRESS, 2)


@pytest.mark.parametrize('changes', ({'cycle_serial': True}, {'cycle_serial': 2}, {'cycle_serial': 4},
    {'value': True}, {'value': 0}, {'value': 0xFF}, {'pc': STORE_PC+2}))
def test_authoritative_helper_rejects_other_cycles_values_and_sites_atomically(f, changes):
    before = f.analog.snapshot(), dict(f.backing)
    with pytest.raises(Trap): f.analog.record_shutdown_cycle_low2(**changes)
    assert (f.analog.snapshot(), f.backing) == before


def test_authority_publication_is_one_append_and_old_public_schema_remains_exact_before_it(f):
    source = f.analog.snapshot()
    assert 'mcu_shutdown_cycle_low2_clears' not in source
    f.analog.record_shutdown_cycle_low2()
    after = f.analog.snapshot()
    for key, value in source.items():
        if key not in ('authored_configuration_word', 'partial_control_word'):
            assert after[key] == value
    detached = after['captured_shutdown_cycle_low2']
    detached[0]['value'] = 0
    assert f.analog.snapshot()['captured_shutdown_cycle_low2'][0]['value'] == 0x1C
    with pytest.raises(Trap): f.analog.record_shutdown_cycle_low2()


@pytest.mark.parametrize('serial', (True, 0, 2, 4, None, 3.0))
def test_future_or_untyped_descriptors_are_not_generic_permission(f, serial):
    with pytest.raises(ValueError): AnalogShutdownOutputCycle(f.image, cycle_serial=serial, **f.kwargs)


def actual_followup(evidence, name):
    root = evidence.root.parent / name
    diagnostic = json.loads((root / 'boundary-diagnostic.json').read_text())
    manifest = json.loads((root / 'execution-source-manifest.json').read_text())
    assert manifest['source_changes'] == []
    expected = {
        'third-analog-nonzero-20261103-191602': '3c58eb6b7b8a9a018d8b4f31f1f6740d8bb8cf2960db4e1b476df12768d0bc0f',
        'fourth-fir-boundary-20261103-191633': '2f4577f81f451d4f49a5253970861bb83da32525a2fde13207a402d286560b27',
    }
    assert sha256((root / 'next-boundary.ppst').read_bytes()).hexdigest() == expected[name]
    return root, diagnostic


def restored_followup(evidence, root, diagnostic, archive=None):
    profile = OT208Profile(**diagnostic['settings'])
    firmware = Path(os.environ['OT208_UNLOCKED_FIRMWARE'])
    return load_state(OT208Machine(firmware, profile), archive or root / 'next-boundary.ppst')


def preserved_budgets(machine):
    return (machine.virtual_initial_playback_ack.snapshot()['issued_test_inputs'],
        *(getattr(machine, field).snapshot()['issued_notifications'] for field in
          ('virtual_wt_stop_service', 'virtual_second_wt_stop_service', 'virtual_third_wt_stop_service')),
        machine.virtual_keytone_start.snapshot()['issued_test_inputs'],
        machine.virtual_second_keytone_start.snapshot()['issued_test_inputs'],
        machine.dsp_runtime_request.snapshot()['pending_request_count'],
        machine.virtual_receive_job_underflow.snapshot()['issued_test_words'],
        machine.keypad.edge_count, machine.native_key_event_count)


def test_real_pre_low2_archive_roundtrip_and_native_continuation_match_completely(evidence, tmp_path):
    root, d = actual_followup(evidence, 'third-analog-nonzero-20261103-191602')
    assert (d['instruction_admissions'], d['device_clock_ticks']) == (199048189, 365871841)
    assert d['registers']['registers'][15] == LOW2_PC
    left = restored_followup(evidence, root, d)
    owner = left.analog_shutdown_output_cycle
    assert owner.snapshot()['nonzero_read']['completed'] and not owner.snapshot()['low2_clear']['issued']
    before, inputs = fingerprint(left), preserved_budgets(left)
    path = tmp_path / 'actual-cycle3-pre-low2.ppst'
    save_state(left, path)
    assert compare(before, left)['equal']
    right = restored_followup(evidence, root, d, path)
    result = compare(left, right)
    assert result['equal'], result['differences']
    for machine in (left, right):
        start = machine.instruction_clock()
        for _ in range(20):
            assert machine.run(1, quantum=13-(machine.instruction_clock()-start)) == 'budget_exhausted'
            if machine.instruction_clock()-start >= 13: break
        else: pytest.fail('native low2 fragment did not advance')
        state = machine.analog_shutdown_output_cycle.snapshot()
        assert state['nonzero_read']['completed'] and state['low2_clear']['completed']
        assert state['low2_clear']['board_store_validated'] and state['low2_clear']['global_store_observed']
        assert state['representative'] == 0x1C and state['known_mask'] == 0x1F and state['unknown_mask'] == 0xFFE0
        assert preserved_budgets(machine) == inputs
    result = compare(left, right)
    assert result['equal'], result['differences']


def test_real_fourth_fir_boundary_preserves_completed_outputs_and_prior_histories(evidence):
    root, d = actual_followup(evidence, 'fourth-fir-boundary-20261103-191633')
    assert d['registers']['registers'][15] == 0x080D97C4
    assert d['instruction_admissions'] == 199056400  # Post-trap diagnostic admits one more.
    m = restored_followup(evidence, root, d)
    state = m.analog_shutdown_output_cycle.snapshot()
    assert state['nonzero_read']['completed'] and state['low2_clear']['completed']
    analog = m.analog_audio_power_request.snapshot()
    assert analog['mcu_shutdown_cycle_low2_clears'] == 1
    assert analog['captured_shutdown_cycle_low2'] == [m.analog_shutdown_output_cycle._publication()]
    assert analog['partial_control_word'] == dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0)
    for key in ('captured_request', 'captured_pending_ff_restart', 'captured_second_shutdown_low2_clear',
                'captured_second_keytone_zero', 'captured_second_keytone_ff'):
        assert analog[key] == evidence.diagnostic['analog_audio_power_request'][key]
    assert preserved_budgets(m)[:8] == (1, 7, 7, 7, 2, 2, 2740, 8208)


@pytest.mark.parametrize('bad', ('missing_ledger', 'unobserved_store', 'wrong_mask', 'bool_serial'))
def test_normal_loader_rejects_synthetic_ledger_owner_mismatch_without_repair(evidence, tmp_path, bad):
    # Deliberately malformed archive fixtures; no such state was observed live.
    root, d = actual_followup(evidence, 'fourth-fir-boundary-20261103-191633')
    broken = restored_followup(evidence, root, d)
    if bad == 'missing_ledger': broken.analog_audio_power_request._shutdown_cycle_low2 = None
    elif bad == 'unobserved_store': broken.analog_shutdown_output_cycle._global_store = False
    elif bad == 'wrong_mask': broken.analog_audio_power_request._shutdown_cycle_low2[0]['known_mask'] = 0xFFFF
    elif bad == 'bool_serial': broken.analog_shutdown_output_cycle.cycle_serial = True
    archive = tmp_path / ('invalid-' + bad + '.ppst')
    save_state(broken, archive)
    fresh = OT208Machine(Path(os.environ['OT208_UNLOCKED_FIRMWARE']), OT208Profile(**d['settings']))
    before = fingerprint(fresh)
    with pytest.raises(ValueError, match='analog shutdown'):
        load_state(fresh, archive)
    result = compare(before, fresh)
    assert result['equal'], result['differences']
