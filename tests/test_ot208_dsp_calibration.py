"""Initial MCU calibration request never promotes stale boot data to results."""
import hashlib
import os
import struct

import pytest

from ot208 import dsp_calibration as calibration
from phoneemu.errors import Trap


@pytest.fixture
def context(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    struct.pack_into('<HH', image, calibration.TABLE - 0x08000000, 7, 0)
    monkeypatch.setattr(calibration, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    return build_context(image)


def build_context(image):
    low, sram = bytearray(0x100000), bytearray(0xA000)
    for offset, value in ((0x38, 0x080EB3FF), (0x80, 0x400018D1), (0xA8, 0x400017B3)):
        struct.pack_into('<I', sram, 0x1000 + offset, value)
    regs = {0: 0, 1: calibration.TABLE, 2: 7, 3: 0x50000080, 13: 0x40001000}
    setup = dict(enabled=True, issued=True, phase='complete', sequence_pending=False,
        completed_register_windows=3, unknown_byte_mask=2, unknown_bit_mask=0xE000,
        known_overwrite_bytes=0, read_only_echo_board_validated=True,
        unknown_range=[0x40001008, 0x4000100A])
    reads = []
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('request capture read an unbounded/device source')
    args = dict(memory_read=read, registers=regs.__getitem__, setup_snapshot=lambda: setup)
    capture = calibration.DSPCalibrationRequestCapture(image, enabled=True, **args)
    return dict(image=image, low=low, sram=sram, regs=regs, setup=setup, reads=reads,
                args=args, capture=capture)


def request(context, **changes):
    args = dict(address=calibration.COMMAND, width=2, value=7,
                pc=calibration.REQUEST_PC, sp=0x40001000)
    args.update(changes)
    return context['capture'].write_override(**args)


def test_capture_records_one_native_mcu_request_without_ack_measurement_or_pending_sequence(context):
    capture = context['capture']
    assert request(context)
    state = capture.snapshot()
    assert state['requests'] == 1 and state['request']['command'] == 7
    assert state['request']['state'] == 0 and state['request']['external_table'] == calibration.TABLE
    assert not capture.sequence_pending and not state['following_native_argument']['observed']
    assert state['response_acknowledgement_and_measurements'] == 'not supplied'
    state['request']['command'] = 0
    assert capture.snapshot()['request']['command'] == 7
    with pytest.raises(Trap, match='already captured'):
        request(context)


def test_disabled_default_delegates_boot_requests_and_never_consults_runtime_state(context):
    def unexpected(*args):
        raise AssertionError('disabled request capture accessed runtime state')
    capture = calibration.DSPCalibrationRequestCapture(context['image'], memory_read=unexpected,
        registers=unexpected, setup_snapshot=unexpected)
    context['capture'] = capture
    assert not request(context)
    for word in calibration.RESULT_WORDS:
        assert capture.read_override(word, 2) is None
    assert capture.snapshot()['requests'] == 0


@pytest.mark.parametrize('pc', [0x081979AE, 0x081979B4, 0x080EBC22, 0])
def test_other_native_command_pcs_remain_owned_by_existing_strict_boot_protocol(context, pc):
    assert not request(context, pc=pc)
    assert context['reads'] == [] and context['capture'].snapshot()['requests'] == 0


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(width=2.0),
    dict(value=0), dict(value=0x1007), dict(value=True), dict(sp=0x40001002), dict(sp=0x40009F58)])
def test_only_exact_initial_halfword_command_and_bounded_frame_are_supported(context, changes):
    with pytest.raises(Trap):
        request(context, **changes)
    assert context['capture'].snapshot()['requests'] == 0


@pytest.mark.parametrize('register,value', [(0, 4), (0, False), (1, calibration.TABLE + 4),
    (2, 8), (3, 0x5000008A), (13, 0x40002000)])
def test_native_register_provenance_cannot_be_substituted(context, register, value):
    context['regs'][register] = value
    with pytest.raises(Trap, match='registers'):
        request(context)


@pytest.mark.parametrize('field,value', [('completed_register_windows', 2), ('completed_register_windows', True),
    ('phase', 'echo'), ('sequence_pending', True), ('issued', False), ('enabled', False),
    ('unknown_bit_mask', 0), ('unknown_byte_mask', 0), ('known_overwrite_bytes', 1),
    ('read_only_echo_board_validated', False), ('unknown_range', [0x40002008, 0x4000200A])])
def test_all_three_completed_opaque_setup_windows_are_required(context, field, value):
    context['setup'][field] = value
    with pytest.raises(Trap, match='three scoped'):
        request(context)


@pytest.mark.parametrize('source', ['helper', 'caller', 'table', 'return', 'outer_return', 'state'])
def test_live_code_table_caller_or_state_changes_reject_before_request_capture(context, source):
    if source in ('helper', 'caller', 'table'):
        address = {'helper': calibration.HELPER, 'caller': calibration.CALLER, 'table': calibration.TABLE}[source]
        context['image'][address - 0x08000000] ^= 1
    elif source in ('return', 'outer_return'):
        context['sram'][0x1038 if source == 'return' else 0x10A8] ^= 1
    else:
        context['low'][0x459EC] = 1
    with pytest.raises(Trap):
        request(context)


@pytest.mark.parametrize('address,width', [(0x500000B0, 2), (0x500000B1, 1), (0x500000AF, 4),
    (0x500000B6, 2), (0x500000B5, 8), (0x500000B8, 2), (0x500000B0, 4)])
def test_request_invalidates_all_overlapping_measurement_reads_before_historical_fallback(context, address, width):
    capture = context['capture']
    assert capture.read_override(address, width) is None  # Boot protocol still owns its staging buffer.
    assert request(context)
    with pytest.raises(Trap, match='historical boot patch data is not a DSP result'):
        capture.read_override(address, width, pc=0x080EB408)
    assert capture.snapshot()['blocked_measurement_reads'] == 1
    capture.enabled = False
    with pytest.raises(Trap, match='measurement is unavailable'):
        capture.read_override(address, width)


def test_unrelated_data_and_following_mcu_argument_delegate_without_synthetic_completion(context):
    capture = context['capture']
    assert request(context)
    assert not capture.write_override(0x58000038, 2, 0, pc=0x080EBC28, sp=0x40001000)
    assert capture.read_override(0x58000038, 2) is None
    assert capture.read_override(0x50000100, 2) is None
    assert not capture.snapshot()['following_native_argument']['observed']


def test_entire_old_command_and_patch_window_is_invalidated_without_ack_or_posttable_zero(context):
    capture = context['capture']
    addresses = range(calibration.INVALIDATED_START, calibration.INVALIDATED_END, 2)
    for address in addresses:
        assert capture.read_override(address, 2) is None
    assert request(context)
    for address in addresses:
        with pytest.raises(Trap, match='unavailable after native command7'):
            capture.read_override(address, 2)
    assert capture.blocked_measurement_reads == len(calibration.RESULT_WORDS)
    assert capture.blocked_staging_reads == len(addresses) - len(calibration.RESULT_WORDS)
    assert capture.snapshot()['invalidated_command_buffer_range'] == [0x5000008A, 0x500000FE]
    assert capture.snapshot()['fresh_writer_or_result_provenance'].startswith('not established')


@pytest.mark.parametrize('address,width', [(0x50000089, 2), (0x50000086, 8), (0x500000FC, 4),
                                          (0x500000AB, 1)])
def test_overlaps_at_old_command_buffer_boundaries_cannot_fall_through(context, address, width):
    assert request(context)
    with pytest.raises(Trap, match='command/staging read is unavailable'):
        context['capture'].read_override(address, width)
    assert context['capture'].read_override(0x50000088, 2) is None
    assert context['capture'].read_override(0x500000FE, 2) is None


@pytest.mark.parametrize('width', [0, -1, True, 2.0])
def test_invalid_width_inside_invalidated_history_never_delegates(context, width):
    assert request(context)
    with pytest.raises(Trap, match='invalid command/staging access width'):
        context['capture'].read_override(0x5000008C, width)


def test_disabling_capture_cannot_make_old_patch_acknowledgements_readable_again(context):
    assert request(context)
    capture = context['capture']
    capture.enabled = False
    for address in (calibration.COMMAND, 0x5000008C, 0x500000AA, 0x500000FC):
        with pytest.raises(Trap, match='command/staging read is unavailable'):
            capture.read_override(address, 2)


def configure_mode_context(context, *, baseline_calls=0):
    config = dict(firmware_sha256=calibration.UNLOCKED_SHA256, writes=12, expected_writes=12,
        complete=True, parent_writes=18, parent_expected_writes=18, parent_configuration_complete=True,
        runtime_zero_mode_configured=True, runtime_zero_mode_pending_index=0,
        runtime_zero_mode_calls=baseline_calls, runtime_zero_mode_validated_requests=4 * baseline_calls)
    words = {calibration.MODE_WORD: 0}
    args = context['args'] | dict(configuration_snapshot=lambda: config, configuration_words=lambda: dict(words))
    context['capture'] = calibration.DSPCalibrationRequestCapture(context['image'], enabled=True, **args)
    context['config'], context['words'] = config, words
    return context


def prepare_mode_read(context, *, later_calls=1):
    context['config'].update(runtime_zero_mode_calls=later_calls, runtime_zero_mode_validated_requests=4 * later_calls)
    context['regs'].update({4: 0x5FAA, 6: 0xB9F68, 7: 0x500000A0, 12: 0x080ED305, 13: 0x40002000})
    for destination, source, size in ((calibration.MODE_CALLER, calibration.MODE_CALLER_SOURCE, calibration.MODE_CALLER_SIZE),
                                      (calibration.MODE_VENEER, calibration.MODE_VENEER_SOURCE, 12)):
        offset = destination - 0x40000000
        context['sram'][offset:offset + size] = context['image'][source - 0x08000000:source - 0x08000000 + size]
    struct.pack_into('<I', context['sram'], 0x201C, 0x4000182B)


def read_mode(context, **changes):
    args = dict(address=calibration.MODE_WORD, width=2, pc=calibration.MODE_READ_PC, sp=0x40002000)
    args.update(changes)
    return context['capture'].read_override(**args)


def test_known_mode_read_requires_a_complete_post_request_producer_and_uses_current_word(context):
    configure_mode_context(context, baseline_calls=2)
    assert request(context)
    assert context['capture'].snapshot()['fresh_mode_readback']['baseline'] == [2, 8]
    prepare_mode_read(context, later_calls=2)
    with pytest.raises(Trap, match='post-request'):
        read_mode(context)
    prepare_mode_read(context, later_calls=3)
    assert read_mode(context) == 0 and not context['capture'].sequence_pending
    assert context['capture'].snapshot()['fresh_mode_readback']['reads'] == 1
    prepare_mode_read(context, later_calls=4)
    assert read_mode(context) == 0
    for word in calibration.RESULT_WORDS:
        with pytest.raises(Trap, match='measurement is unavailable'):
            context['capture'].read_override(word, 2, pc=calibration.MODE_READ_PC, sp=0x40002000)


def test_default_callbacks_leave_a2_strict_and_late_callback_attachment_cannot_invent_baseline(context):
    assert request(context)
    with pytest.raises(Trap, match='command/staging read is unavailable'):
        read_mode(context)
    context['capture']._configuration_snapshot = lambda: {}
    context['capture']._configuration_words = lambda: {calibration.MODE_WORD: 0}
    with pytest.raises(Trap, match='pre-command baseline'):
        read_mode(context)


@pytest.mark.parametrize('failure', ['partial', 'inexact_count', 'old_boot', 'unknown_word', 'nonzero_word',
    'bool_word', 'wrong_pc', 'wrong_width', 'caller', 'veneer', 'getter', 'return', 'register'])
def test_fresh_mode_read_rejects_incomplete_provenance_or_changed_getter_context(context, failure):
    configure_mode_context(context)
    assert request(context)
    prepare_mode_read(context)
    changes = {}
    if failure == 'partial': context['config']['runtime_zero_mode_pending_index'] = 1
    elif failure == 'inexact_count': context['config']['runtime_zero_mode_validated_requests'] = 3
    elif failure == 'old_boot': context['config'].update(runtime_zero_mode_calls=0, runtime_zero_mode_validated_requests=0)
    elif failure == 'unknown_word': context['words'].clear()
    elif failure == 'nonzero_word': context['words'][calibration.MODE_WORD] = 1
    elif failure == 'bool_word': context['words'][calibration.MODE_WORD] = False
    elif failure == 'wrong_pc': changes['pc'] = calibration.MODE_READ_PC + 2
    elif failure == 'wrong_width': changes['width'] = 4
    elif failure == 'caller': context['sram'][calibration.MODE_CALLER - 0x40000000] ^= 1
    elif failure == 'veneer': context['sram'][calibration.MODE_VENEER - 0x40000000] ^= 1
    elif failure == 'getter': context['image'][calibration.MODE_GETTER - 0x08000000] ^= 1
    elif failure == 'return': context['sram'][0x201C] ^= 2
    else: context['regs'][7] += 2
    with pytest.raises(Trap):
        read_mode(context, **changes)
    assert context['capture'].fresh_mode_reads == 0


@pytest.mark.parametrize('options', [dict(configuration_snapshot=lambda: {}),
    dict(configuration_words=lambda: {}), dict(configuration_snapshot=False, configuration_words=lambda: {})])
def test_configuration_mode_callbacks_must_be_paired_and_callable(context, options):
    with pytest.raises(ValueError, match='paired configuration'):
        calibration.DSPCalibrationRequestCapture(context['image'], **(context['args'] | options))


def test_incomplete_configuration_cannot_be_used_as_a_request_baseline(context):
    configure_mode_context(context)
    context['config']['runtime_zero_mode_pending_index'] = 1
    with pytest.raises(Trap, match='zero-mode provenance'):
        request(context)
    assert context['capture'].snapshot()['requests'] == 0


def test_constructor_identity_options_and_callbacks_are_validated(context):
    with pytest.raises(ValueError, match='identity'):
        calibration.DSPCalibrationRequestCapture(context['image'][:-1], **context['args'])
    with pytest.raises(ValueError, match='external'):
        calibration.DSPCalibrationRequestCapture(None, **context['args'])
    for change in (dict(enabled=1), dict(memory_read=None), dict(registers=None), dict(setup_snapshot=None)):
        with pytest.raises(ValueError):
            calibration.DSPCalibrationRequestCapture(context['image'], **(context['args'] | change))


def test_external_native_request_pair_records_mcu_command_and_leaves_dsp_results_unavailable():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_PC, UC_ARM_REG_SP
    image = load_unlocked(path)[0].data
    context = build_context(image)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (0, 0x100000),
                       (0x50000000, 0x1000), (0x58000000, 0x1000)):
        cpu.mem_map(base, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0x40000000, bytes(context['sram']))
    # The three-window metadata is an independent fixture; its actual native
    # execution is covered by the opaque-setup component/integration suite.
    from unicorn import arm_const
    capture = calibration.DSPCalibrationRequestCapture(image,
        memory_read=lambda address, size: bytes(cpu.mem_read(address, size)),
        registers=lambda n: cpu.reg_read(UC_ARM_REG_SP if n == 13 else getattr(arm_const, f'UC_ARM_REG_R{n}')),
        setup_snapshot=lambda: context['setup'], enabled=True)
    stores = []
    def write(cpu, kind, address, width, value, user):
        pc = cpu.reg_read(UC_ARM_REG_PC)
        stores.append((pc, address, width, value))
        claimed = capture.write_override(address, width, value, pc=pc, sp=cpu.reg_read(UC_ARM_REG_SP))
        assert claimed == (address == calibration.COMMAND)
    for base in (0x50000000, 0x58000000):
        cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=base, end=base + 0xFFF)
    cpu.reg_write(UC_ARM_REG_R0, 0)
    cpu.reg_write(UC_ARM_REG_SP, 0x40001000)
    cpu.emu_start(0x080EBC19, 0x080EBC2A, count=20)
    assert stores == [(0x080EBC20, calibration.COMMAND, 2, 7), (0x080EBC28, 0x58000038, 2, 0)]
    assert capture.snapshot()['requests'] == 1 and not capture.sequence_pending
    with pytest.raises(Trap, match='measurement is unavailable'):
        capture.read_override(0x500000B0, 2)


def test_external_peer_historical_posttable_word_cannot_escape_request_guard():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from ot208.dsp_boot_peer import VirtualDSPBootPeer
    image = load_unlocked(path)[0].data
    context = build_context(image)
    peer = VirtualDSPBootPeer(image, memory_read=lambda *args: None, patch_backing={})
    aliases = [(address, value) for address, value in peer._post_records
               if calibration.INVALIDATED_START <= address < calibration.INVALIDATED_END]
    assert len(aliases) == 12 and calibration.COMMAND not in peer._post_addresses
    assert peer._buffer_end == 0x500000FC
    # Independent historical-state setup demonstrates the former fallback.
    # It does not stand in for executing the boot exchange.
    address, value = aliases[0]
    peer.phase = 'complete'
    peer._authored[address] = value
    assert peer.read_override(address, 2, pc=0x080EB408) == value
    assert request(context)
    with pytest.raises(Trap, match='command/staging read is unavailable'):
        context['capture'].read_override(address, 2, pc=0x080EB408)
    assert peer.mcu_authored_words()[address] == value  # Diagnostic history stays intact.


def test_external_native_mode_getter_reads_only_fresh_post_request_mcu_word():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, arm_const
    image = load_unlocked(path)[0].data
    context = configure_mode_context(build_context(image))
    assert request(context)
    prepare_mode_read(context)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (0, 0x100000), (0x50000000, 0x1000)):
        cpu.mem_map(base, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0x40000000, bytes(context['sram']))
    cpu.mem_write(0xB9F6C, b'\x01\0')  # Independent prior cached mode, forcing native cache update.
    register_ids = {n: arm_const.UC_ARM_REG_SP if n == 13 else getattr(arm_const, f'UC_ARM_REG_R{n}')
                    for n in (4, 6, 7, 12, 13)}
    capture = context['capture']
    capture._read = lambda address, size: bytes(cpu.mem_read(address, size))
    capture._regs = lambda n: cpu.reg_read(register_ids[n])
    for n, value in {4: 0x5FAA, 6: 0xB9F68, 12: 0x080ED305, 13: 0x40002000}.items():
        cpu.reg_write(register_ids[n], value)
    reads = []
    def read(cpu, kind, address, width, value, user):
        pc = cpu.reg_read(arm_const.UC_ARM_REG_PC)
        known = capture.read_override(address, width, pc=pc, sp=cpu.reg_read(arm_const.UC_ARM_REG_SP))
        assert known == 0
        reads.append((pc, address, width, known))
        cpu.mem_write(address, known.to_bytes(width, 'little'))
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x50000000, end=0x50000FFF)
    cpu.emu_start(0x080ED3D9, 0x080ED3F6, count=40)
    assert reads == [(calibration.MODE_READ_PC, calibration.MODE_WORD, 2, 0)]
    assert bytes(cpu.mem_read(0xB9F6C, 2)) == b'\0\0'
    assert capture.fresh_mode_reads == 1 and not capture.sequence_pending
