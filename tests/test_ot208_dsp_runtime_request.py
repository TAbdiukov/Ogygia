"""MCU command3 capture never replays boot acknowledgements or DSP results."""
import hashlib
import os
import struct

import pytest

from ot208 import dsp_runtime_request as runtime
from ot208.bsi import CONTROL_OFFSETS, PASSIVE_TIMED_SLOT_CONTROLS
from phoneemu.errors import Trap


@pytest.fixture
def context(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    image[runtime.ROW - 0x08000000:runtime.ROW - 0x08000000 + 10] = bytes((0, 1, 2, 3, 0, 2, 4, 6, 9, 99))
    monkeypatch.setattr(runtime, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(image).hexdigest())
    return build_context(image)


def build_context(image):
    low, sram, reads = bytearray(0x100000), bytearray(0xA000), []
    sp = 0x40005BAC
    for offset, value in ((0x38, 0xBB5C4), (0x64, 0xBB5D4), (0x68, 0xBB5E4), (0x7C, 0x40003575)):
        struct.pack_into('<I', sram, sp - 0x40000000 + offset, value)
    for index in range(4):
        struct.pack_into('<3I', low, 0xBB628 + 12 * index, 0x8302 | (index << 16), 0x731586 + (index << 16), 0)
    regs = {}
    peer = dict(firmware_sha256=runtime.UNLOCKED_IMAGE_SHA256, phase='complete',
        completed_control_exchange=True, post_ready_table_applied=129, post_ready_table_complete=True)
    bsi = dict(control=0xA7, pair_count=44,
        write_controls=dict.fromkeys((0x80220000 + offset for offset in CONTROL_OFFSETS), 20), data_registers={},
        passive_timed_slot_configuration=dict(enabled=True, selected_bank='write', control_write_count=0))
    bpi, enables = dict(petev=0, write_slots={}), {0x80200158: 0, 0x8020015C: 0}
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('runtime request read a device or unbounded source')
    args = dict(memory_read=read, registers=regs.__getitem__, peer_snapshot=lambda: peer,
                bsi_snapshot=lambda: bsi, bpi_snapshot=lambda: bpi, tdma_enable_snapshot=lambda: enables)
    model = runtime.DSPRuntimeRequestCapture(image, enabled=True, **args)
    result = dict(image=image, low=low, sram=sram, regs=regs, peer=peer, bsi=bsi,
                  bpi=bpi, enables=enables, reads=reads, args=args, model=model, sp=sp)
    prepare(result, 0)
    return result


def prepare(context, index):
    sp, low, sram = context['sp'], context['low'], context['sram']
    context['regs'].update({0: 3, 1: 0x50000080 + 4 * index, 2: 0x50000080,
        4: index, 5: index, 6: index, 7: 0xBB544, 12: 0x080EDE11,
        13: sp, 14: 0x080EE047, 15: runtime.REQUEST_PC})
    struct.pack_into('<I', sram, sp - 0x40000000 + 0x28, runtime.ROW + 5 + index)
    struct.pack_into('<I', sram, sp - 0x40000000 + 0x2C, runtime.ROW + 1 + index)
    sram[sp - 0x40000000 + 0x18:sp - 0x40000000 + 0x24] = low[0xBB628 + 12 * index:0xBB628 + 12 * index + 12]
    struct.pack_into('<2I', low, 0xBB620, 4, index + 1)
    low[0x45A28], low[0x45A2A] = index, index
    bsi, bpi = context['bsi'], context['bpi']
    bsi['passive_timed_slot_configuration']['control_write_count'] = 5 * (index + 1)
    for group in range(index + 1):
        for slot in (3 * group, 3 * group + 1, 3 * group + 2, 12 + 2 * group, 13 + 2 * group):
            offset = 4 + 8 * slot
            bsi['write_controls'][0x80220000 + offset] = PASSIVE_TIMED_SLOT_CONTROLS[offset]
            bsi['data_registers'][0x80220004 + offset] = 0x100 + slot
        for slot in (*range(4 * group, 4 * group + 4), 35 + group):
            bpi['write_slots'][slot] = slot


def request(context, **changes):
    index = context['regs'][5]
    args = dict(address=runtime.COMMAND_SLOTS[index], width=2, value=3,
                pc=runtime.REQUEST_PC, sp=context['sp'])
    args.update(changes)
    return context['model'].write_override(**args)


def test_capture_is_only_mcu_output_with_pending_unserviced_state(context):
    before = bytes(context['image']), bytes(context['low']), bytes(context['sram'])
    assert request(context)
    state = context['model'].snapshot()
    assert state['request_count'] == state['pending_request_count'] == 1 and state['pending']
    assert not state['sequence_pending'] and not context['model'].sequence_pending
    assert state['command3_algorithm_and_result_layout'] == 'UNKNOWN'
    assert state['dsp_execution_acknowledgements_readiness_results_irqs'] == 'unsupported'
    first = state['requests'][0]
    assert first['command'] == 3 and first['queue_producer'] == 4 and first['queue_consumer'] == 1
    assert len(first['bsi_data_words']) == len(first['bpi_data_words']) == 5
    first['bsi_data_words'].clear()
    assert len(context['model'].snapshot()['requests'][0]['bsi_data_words']) == 5
    assert (bytes(context['image']), bytes(context['low']), bytes(context['sram'])) == before


def test_default_off_and_other_pcs_delegate_without_provenance_reads(context):
    model = runtime.DSPRuntimeRequestCapture(context['image'], **context['args'])
    context['model'] = model
    assert not request(context) and context['reads'] == []
    for word in runtime.COMMAND_SLOTS:
        assert model.read_override(word, 2) is None
    model.enabled = True
    for pc in (0x081979B6, 0x080EBC20, runtime.REQUEST_PC + 2, 0):
        assert not request(context, pc=pc)
    assert context['reads'] == []


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(width=2.0),
    dict(value=0), dict(value=4), dict(value=True), dict(address=0x5000008C),
    dict(address=True), dict(sp=0x40005BAE), dict(sp=0x40009F84)])
def test_wrong_bus_command_slot_or_frame_cannot_capture_a_request(context, changes):
    with pytest.raises(Trap):
        request(context, **changes)
    assert context['model'].snapshot()['request_count'] == 0


@pytest.mark.parametrize('register,value', [(0, 4), (1, 0x50000084), (2, 0x50000084),
    (4, 1), (5, 1), (6, 1), (7, 0), (12, 0), (13, 0x40005BB0), (14, 0), (15, 0)])
def test_required_native_registers_and_prefix_cannot_be_substituted(context, register, value):
    context['regs'][register] = value
    with pytest.raises(Trap, match='registers'):
        request(context)
    assert context['model'].snapshot()['request_count'] == 0


@pytest.mark.parametrize('failure', ['caller', 'row', 'selector', 'mode', 'row_pointer', 'return',
    'queue_producer', 'queue_consumer', 'queue_record', 'published_index'])
def test_actual_code_frame_queue_and_row_evidence_are_required(context, failure):
    if failure in ('caller', 'row'):
        address = runtime.CALLER if failure == 'caller' else runtime.ROW
        context['image'][address - 0x08000000] ^= 1
    elif failure == 'selector':
        context['low'][0xBB58A] = 1
    elif failure == 'mode':
        context['low'][0xBB5F0] = 1
    elif failure in ('row_pointer', 'return'):
        offset = 0x28 if failure == 'row_pointer' else 0x7C
        context['sram'][context['sp'] - 0x40000000 + offset] ^= 1
    elif failure in ('queue_producer', 'queue_consumer'):
        context['low'][0xBB620 if failure == 'queue_producer' else 0xBB624] ^= 1
    elif failure == 'queue_record':
        context['low'][0xBB628] ^= 1
    else:
        context['low'][0x45A2A] = 1
    with pytest.raises(Trap):
        request(context)
    assert context['model'].snapshot()['request_count'] == 0


@pytest.mark.parametrize('field,value', [('phase', 'patches'), ('completed_control_exchange', False),
    ('post_ready_table_complete', False), ('post_ready_table_applied', 128), ('post_ready_table_applied', True),
    ('firmware_sha256', 'wrong')])
def test_boot_phase_metadata_does_not_authorize_runtime_without_complete_proof(context, field, value):
    context['peer'][field] = value
    with pytest.raises(Trap, match='completed boot'):
        request(context)


@pytest.mark.parametrize('failure', ['missing_tdma', 'active_tdma', 'unknown_tdma', 'bsi_bank', 'pair_count',
    'bsi_prefix', 'bsi_control', 'bsi_data', 'bsi_missing_peer', 'bpi_bank', 'bpi_unknown_bank', 'bpi_data'])
def test_each_preceding_native_parameter_batch_and_disabled_gate_is_required(context, failure):
    if failure == 'missing_tdma':
        del context['enables'][0x80200158]
    elif failure == 'active_tdma':
        context['enables'][0x8020015C] = 1
    elif failure == 'unknown_tdma':
        context['enables'][0x80200158] = False
    elif failure == 'bsi_bank':
        context['bsi']['control'] = 0x1A7
    elif failure == 'pair_count':
        context['bsi']['pair_count'] = 40
    elif failure == 'bsi_prefix':
        context['bsi']['passive_timed_slot_configuration']['control_write_count'] = 4
    elif failure == 'bsi_control':
        context['bsi']['write_controls'][0x80220004] = 20
    elif failure == 'bsi_data':
        del context['bsi']['data_registers'][0x80220008]
    elif failure == 'bsi_missing_peer':
        del context['bsi']['write_controls'][0x80220014]
    elif failure == 'bpi_bank':
        context['bpi']['petev'] = 1
    elif failure == 'bpi_unknown_bank':
        context['bpi']['petev'] = False
    else:
        del context['bpi']['write_slots'][35]
    with pytest.raises(Trap):
        request(context)
    assert context['model'].snapshot()['request_count'] == 0


def test_each_fresh_slot_is_a_pending_request_not_a_completion_and_reuse_is_rejected(context):
    for index in range(4):
        prepare(context, index)
        assert request(context)
        state = context['model'].snapshot()
        assert state['pending_request_count'] == index + 1
        assert [entry['address'] for entry in state['requests']] == list(runtime.COMMAND_SLOTS[:index + 1])
    with pytest.raises(Trap, match='already captured'):
        request(context)
    assert context['model'].snapshot()['pending_request_count'] == 4


@pytest.mark.parametrize('address,width', [(0x5000008A, 2), (0x5000008C, 2), (0x500000A2, 2),
    (0x500000B0, 2), (0x500000FC, 2), (0x500000FD, 1), (0x50000088, 4),
    (0x50000000, 2), (0x50000002, 2), (0x58000002, 2), (0x58000000, 4)])
def test_prior_command_buffer_and_boot_controls_never_answer_after_runtime_request(context, address, width):
    assert request(context)
    context['model'].enabled = False
    with pytest.raises(Trap, match='prior boot/calibration words are not fresh'):
        context['model'].read_override(address, width, pc=0x08197572)
    assert context['model'].snapshot()['blocked_reads'] == 1


@pytest.mark.parametrize('width', [0, -1, True, 2.0, None])
def test_invalid_width_cannot_reenable_command_or_boot_data(context, width):
    assert request(context)
    with pytest.raises(Trap, match='invalid access'):
        context['model'].read_override(0x5000008A, width)


@pytest.mark.parametrize('address,width', [(0x500000FE, 2), (0x50000088, 2), (0x58000004, 2),
    (0x58000038, 2), (0x50000004, 2), (0, 4)])
def test_unowned_words_remain_delegated_not_zero_filled(context, address, width):
    assert request(context)
    assert context['model'].read_override(address, width) is None


def test_external_native_command_stores_follow_same_four_slot_prefix_without_dsp_reads():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    image = load_unlocked(path)[0].data
    context = build_context(image)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000),
                          (0x40000000, 0xA000), (0x50000000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    # Bind the model to actual CPU registers during each unchanged native store.
    from unicorn import arm_const
    register_ids = [getattr(arm_const, f'UC_ARM_REG_R{index}') for index in range(13)] + [
        arm_const.UC_ARM_REG_SP, arm_const.UC_ARM_REG_LR, arm_const.UC_ARM_REG_PC]
    context['model']._regs = lambda index: cpu.reg_read(register_ids[index])
    writes, reads = [], []
    def write(cpu, access, address, width, value, user):
        pc, sp = cpu.reg_read(arm_const.UC_ARM_REG_PC), cpu.reg_read(arm_const.UC_ARM_REG_SP)
        writes.append((pc, address, width, value))
        assert context['model'].write_override(address, width, value, pc=pc, sp=sp)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x50000000, end=0x50000FFF)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda cpu, access, address, width, value, user: reads.append(address),
                 begin=0x50000000, end=0x50000FFF)
    for index in range(4):
        prepare(context, index)
        for register, value in context['regs'].items():
            cpu.reg_write(register_ids[register], value)
        cpu.emu_start(0x080EE047, 0x080EE050, count=10)
    assert writes == [(runtime.REQUEST_PC, address, 2, 3) for address in runtime.COMMAND_SLOTS]
    assert not reads and context['model'].snapshot()['pending_request_count'] == 4
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image


def configure_fresh_mode(context, *, calls=1, returned=0):
    config = dict(firmware_sha256=runtime.UNLOCKED_IMAGE_SHA256, writes=12, expected_writes=12,
        complete=True, parent_writes=18, parent_expected_writes=18, parent_configuration_complete=True,
        runtime_zero_mode_configured=True, runtime_zero_mode_pending_index=0,
        runtime_zero_mode_calls=calls, runtime_zero_mode_validated_requests=4 * calls)
    delegated = []
    def guarded_getter(address, width, **kwargs):
        # Independent delegate fixture. The existing calibration suite and the
        # Machine composition test exercise its full native getter guard.
        delegated.append((address, width, kwargs))
        return returned
    callbacks = dict(configuration_snapshot=lambda: config, fresh_mode_readback=guarded_getter)
    context.update(config=config, delegated=delegated, mode_callbacks=callbacks)
    context['model'] = runtime.DSPRuntimeRequestCapture(context['image'], enabled=True, **context['args'], **callbacks)
    return context


def read_fresh_mode(context, **changes):
    args = dict(address=runtime.MODE_WORD, width=2, pc=runtime.MODE_READ_PC, sp=0x40002000, r2=9)
    args.update(changes)
    return context['model'].read_override(**args)


def test_fresh_mode_baseline_is_first_request_only_and_does_not_complete_any_pending_request(context):
    configure_fresh_mode(context)
    assert request(context)
    assert context['model'].snapshot()['fresh_mode_readback']['baseline'] == [1, 4]
    context['config'].update(runtime_zero_mode_calls=2, runtime_zero_mode_validated_requests=8)
    for index in range(1, 4):
        prepare(context, index)
        assert request(context)
    before = context['model'].snapshot()
    assert read_fresh_mode(context) == 0
    assert context['delegated'] == [(runtime.MODE_WORD, 2, dict(pc=runtime.MODE_READ_PC, sp=0x40002000, r2=9))]
    after = context['model'].snapshot()
    assert before['requests'] == after['requests']
    assert after['pending_request_count'] == 4 and after['pending'] and not after['sequence_pending']
    assert after['fresh_mode_readback']['baseline'] == [1, 4] and after['fresh_mode_readback']['reads'] == 1
    assert after['invalidated_command_buffer_range'] == before['invalidated_command_buffer_range']


def test_known_fresh_mcu_word_can_be_read_again_without_refreshing_baseline_or_acknowledging(context):
    configure_fresh_mode(context)
    assert request(context)
    context['config'].update(runtime_zero_mode_calls=2, runtime_zero_mode_validated_requests=8)
    assert read_fresh_mode(context) == read_fresh_mode(context) == 0
    assert context['model'].snapshot()['fresh_mode_readback']['reads'] == 2
    context['config'].update(runtime_zero_mode_calls=1, runtime_zero_mode_validated_requests=4)
    with pytest.raises(Trap, match='post-first-request'):
        read_fresh_mode(context)
    assert len(context['delegated']) == 2
    assert context['model'].snapshot()['pending_request_count'] == 1


@pytest.mark.parametrize('calls,writes,pending', [(1, 4, 0), (0, 0, 0), (2, 7, 0), (2, 8, 1),
    (2, 12, 0), (False, 0, 0), (2, True, 0), (2, 8, False)])
def test_old_partial_inexact_or_untyped_mode_producer_never_reaches_delegate(context, calls, writes, pending):
    configure_fresh_mode(context)
    assert request(context)
    context['config'].update(runtime_zero_mode_calls=calls, runtime_zero_mode_validated_requests=writes,
                             runtime_zero_mode_pending_index=pending)
    with pytest.raises(Trap):
        read_fresh_mode(context)
    assert context['delegated'] == [] and context['model'].snapshot()['fresh_mode_readback']['reads'] == 0


@pytest.mark.parametrize('field', ['firmware_sha256', 'complete', 'parent_configuration_complete',
    'runtime_zero_mode_configured', 'runtime_zero_mode_pending_index', 'runtime_zero_mode_calls',
    'runtime_zero_mode_validated_requests'])
def test_missing_mode_producer_provenance_cannot_authorize_readback(context, field):
    configure_fresh_mode(context)
    assert request(context)
    context['config'].update(runtime_zero_mode_calls=2, runtime_zero_mode_validated_requests=8)
    del context['config'][field]
    with pytest.raises(Trap):
        read_fresh_mode(context)
    assert context['delegated'] == []


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(width=2.0),
    dict(pc=runtime.MODE_READ_PC + 2), dict(address=0x500000A0), dict(address=0x500000B0)])
def test_fresh_mode_exception_covers_only_exact_halfword_a2_at_the_native_getter(context, changes):
    configure_fresh_mode(context)
    assert request(context)
    context['config'].update(runtime_zero_mode_calls=2, runtime_zero_mode_validated_requests=8)
    with pytest.raises(Trap):
        read_fresh_mode(context, **changes)
    assert context['delegated'] == []


@pytest.mark.parametrize('returned', [None, False, 1, 0x5555, 0.0])
def test_missing_wrong_or_noninteger_delegate_value_is_not_a_mode_word(context, returned):
    configure_fresh_mode(context, returned=returned)
    assert request(context)
    context['config'].update(runtime_zero_mode_calls=2, runtime_zero_mode_validated_requests=8)
    with pytest.raises(Trap, match='exact MCU word zero'):
        read_fresh_mode(context)
    assert context['model'].snapshot()['fresh_mode_readback']['reads'] == 0


def test_default_stays_strict_and_late_callback_attachment_cannot_backfill_first_baseline(context):
    assert request(context)
    with pytest.raises(Trap, match='runtime request is pending'):
        read_fresh_mode(context)
    context['model']._mode_callbacks = (lambda: {}, lambda *args, **kwargs: 0)
    with pytest.raises(Trap, match='pre-first-request baseline'):
        read_fresh_mode(context)
    assert context['model'].snapshot()['fresh_mode_readback']['baseline'] is None


def test_replacing_original_callback_binding_after_first_request_is_rejected(context):
    configure_fresh_mode(context)
    assert request(context)
    context['config'].update(runtime_zero_mode_calls=2, runtime_zero_mode_validated_requests=8)
    callbacks = context['model']._mode_callbacks
    context['model']._mode_callbacks = (callbacks[0], callbacks[1])
    with pytest.raises(Trap, match='callback binding'):
        read_fresh_mode(context)
    assert context['delegated'] == []


def test_incomplete_baseline_or_failed_native_request_never_arms_fresh_mode(context):
    configure_fresh_mode(context)
    context['config']['runtime_zero_mode_pending_index'] = 1
    with pytest.raises(Trap, match='zero-mode provenance'):
        request(context)
    assert context['model'].snapshot()['request_count'] == 0
    assert context['model'].snapshot()['fresh_mode_readback']['baseline'] is None
    context['config']['runtime_zero_mode_pending_index'] = 0
    context['regs'][4] = 1
    with pytest.raises(Trap, match='registers'):
        request(context)
    assert context['model'].snapshot()['fresh_mode_readback']['baseline'] is None


def test_original_delegate_guard_failure_remains_diagnostic(context):
    configure_fresh_mode(context)
    callbacks = context['mode_callbacks']
    def rejected_getter(*args, **kwargs):
        raise Trap('native full getter/frame guard failed')
    callbacks['fresh_mode_readback'] = rejected_getter
    context['model'] = runtime.DSPRuntimeRequestCapture(context['image'], enabled=True, **context['args'], **callbacks)
    assert request(context)
    context['config'].update(runtime_zero_mode_calls=2, runtime_zero_mode_validated_requests=8)
    with pytest.raises(Trap, match='full getter/frame'):
        read_fresh_mode(context)
    assert context['model'].snapshot()['fresh_mode_readback']['reads'] == 0


def test_provenance_cannot_change_during_delegated_getter(context):
    configure_fresh_mode(context)
    def changed_getter(*args, **kwargs):
        context['config'].update(runtime_zero_mode_calls=3, runtime_zero_mode_validated_requests=12)
        return 0
    callbacks = context['mode_callbacks'] | dict(fresh_mode_readback=changed_getter)
    context['model'] = runtime.DSPRuntimeRequestCapture(context['image'], enabled=True, **context['args'], **callbacks)
    assert request(context)
    context['config'].update(runtime_zero_mode_calls=2, runtime_zero_mode_validated_requests=8)
    with pytest.raises(Trap, match='provenance changed'):
        read_fresh_mode(context)
    assert context['model'].snapshot()['fresh_mode_readback']['reads'] == 0
    assert context['model'].snapshot()['pending_request_count'] == 1


def test_disabling_new_capture_retains_other_alias_retirement_with_fresh_mode_configured(context):
    configure_fresh_mode(context)
    assert request(context)
    context['model'].enabled = False
    context['config'].update(runtime_zero_mode_calls=2, runtime_zero_mode_validated_requests=8)
    assert read_fresh_mode(context) == 0
    for address in (0x5000008A, 0x500000B0, 0x50000000):
        with pytest.raises(Trap, match='runtime request is pending'):
            context['model'].read_override(address, 2, pc=runtime.MODE_READ_PC)
    assert context['model'].snapshot()['pending_request_count'] == 1


@pytest.mark.parametrize('options', [dict(configuration_snapshot=lambda: {}),
    dict(fresh_mode_readback=lambda *args, **kwargs: 0),
    dict(configuration_snapshot=False, fresh_mode_readback=lambda *args, **kwargs: 0),
    dict(configuration_snapshot=lambda: {}, fresh_mode_readback=0)])
def test_fresh_mode_callbacks_must_be_paired_and_callable_at_construction(context, options):
    with pytest.raises(ValueError, match='paired callable'):
        runtime.DSPRuntimeRequestCapture(context['image'], **context['args'], **options)
