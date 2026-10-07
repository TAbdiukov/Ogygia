"""Original matching1919 signed producer and successful native queue tokens."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.sound_cleanup import SoundCleanupGuard
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import firmware  # noqa: F401


STACK, MESSAGE, SLOT = 0x0306EF08, 0x0300AC08, 0x0307ECDE


def prepare_cleanup(machine, guard, *, release_completed=False):
    """Captured lifecycle preconditions; queue production itself is native."""
    machine.dsp_mailbox.guard = guard
    endpoint = guard.sound_endpoint
    endpoint.request_id = 0
    endpoint.packets = 8
    endpoint.completions = endpoint.acknowledgements = 1
    endpoint.reply_pending = False
    machine.dsp_mailbox.stream_stop = 2
    machine.dsp_mailbox.stream_stop_completions = 1
    guard.stream_release_consumed = 1
    guard.stream_release_inflight = None if release_completed else guard.STREAM_RELEASE
    machine.dsp_mailbox.stream_release = guard.STREAM_RELEASE if release_completed else None
    machine.dsp_mailbox.stream_release_completions = int(release_completed)
    machine.write(0x0307EB98, b'\x0b')
    machine.write(0x0307EBA7, b'\1')
    machine.write(MESSAGE, bytes(17))
    machine.write(MESSAGE + 12, b'\x19\x19')
    machine.w32(STACK, 3)
    machine.w32(STACK + 4, MESSAGE)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(14, 0x03C046A9)
    for register, value in ((0, 0), (1, 0xFFFFFFE7), (4, MESSAGE + 16),
                            (5, 0x0307EC14), (6, 0x0307EB84), (7, 0x1919)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(SoundCleanupGuard.ENTRY | 1)


@pytest.fixture
def cleanup(guarded):
    machine, guard = guarded
    # Original scatterloaded queue, memcpy and critical-section instructions.
    machine._remap_low_ram()
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    prepare_cleanup(machine, guard)
    return machine, guard, machine.factory_fallback.sound_cleanup


def original_enqueue(machine, *, full=False, wrap=False):
    machine.write(0x0307EF90, bytes(16))
    machine.w32(0x0307EF98, 0x0307EF8C if wrap else SLOT)
    machine.w32(0x0307EF94, SLOT + (4 if full else 8))
    machine.write(0x0307EBA7, b'\0')
    machine.cpu.branch(0x03C0468F)
    observed = []

    def returned(uc, address, size, data):
        observed.append(machine.cpu.reg(0))
        machine.pending = ('stop', 'original matching1919 enqueue returned')
        uc.emu_stop()

    hook = machine._code_hook(returned, SoundCleanupGuard.RETURN)
    try:
        result = machine.run(1, quantum=3000)
        assert result == 'original matching1919 enqueue returned', (result, machine.cpu.snapshot())
        assert len(observed) == 1
        return observed[0]
    finally:
        machine.uc.hook_del(hook)


@pytest.mark.parametrize('full,wrap', [(False, False), (True, False), (False, True)])
def test_original_id_match_parameter_and_queue_success_full_or_wrap(cleanup, full, wrap):
    machine, _, observer = cleanup
    result = original_enqueue(machine, full=full, wrap=wrap)
    assert machine.read(0x0307EBA7, 1) == b'\1'  # Original comparison/increment.
    assert observer.requests == 1 and observer.candidate is None
    assert observer.enqueued == (0 if full else 1)
    pointer = observer.QUEUE_BASE if wrap else SLOT
    assert observer.queued == ([] if full else [pointer])
    assert result == (0x10003800 if full else 0)
    if not full:
        assert machine.read(pointer, 4) == observer.PACKET_BYTES
    assert machine.cpu.reg(13) == STACK
    # This independent producer does not borrow or modify mode11 authorization.
    assert machine.factory_fallback.sound_resources.signed_requests == 0
    assert machine.factory_fallback.sound_resources.signed_queue == []


def test_original_mismatched_id_skips_parameter_without_authorization(cleanup):
    machine, _, observer = cleanup
    machine.write(0x0307EBA7, b'\1')
    machine.cpu.branch(0x03C0468F)

    def skipped(uc, address, size, data):
        machine.pending = ('stop', 'original mismatch branch')
        uc.emu_stop()

    hook = machine._code_hook(skipped, 0x03C046E0)
    try:
        assert machine.run(1, quantum=100) == 'original mismatch branch'
    finally:
        machine.uc.hook_del(hook)
    assert observer.requests == observer.enqueued == 0 and observer.queued == []


@pytest.mark.parametrize('completed', [False, True])
def test_release_can_be_active_or_completed_when_native_producer_runs(cleanup, completed):
    machine, guard, observer = cleanup
    prepare_cleanup(machine, guard, release_completed=completed)
    observer.parameter(None, observer.ENTRY, 2, None)
    assert observer.requests == 1 and observer.candidate == (STACK, False)


def test_native_byte_state_does_not_require_unwritten_stack_padding_to_be_zero(cleanup):
    machine, _, observer = cleanup
    # C383D8->C41B30->9DB8 stores only STRB at9DCE into the caller's stack.
    machine.write(STACK + 1, b'\xA5\x5A\xCC')
    observer.parameter(None, observer.ENTRY, 2, None)
    assert observer.requests == 1


@pytest.mark.parametrize('mutation', ['r0', 'r1', 'r4', 'r5', 'r6', 'r7', 'stack',
    'state', 'message_pointer', 'event', 'payload_id', 'incremented_id', 'mode', 'arm', 'irq'])
def test_other_caller_registers_message_and_mode_cannot_authorize(cleanup, mutation):
    machine, _, observer = cleanup
    if mutation.startswith('r') and mutation[1:].isdigit():
        register = int(mutation[1:])
        machine.cpu.set_reg(register, machine.cpu.reg(register) ^ 1)
    elif mutation == 'stack': machine.cpu.set_reg(13, 0xFFFFFFFC)
    elif mutation == 'state': machine.w32(STACK, 4)
    elif mutation == 'message_pointer': machine.w32(STACK + 4, MESSAGE + 4)
    elif mutation == 'event': machine.write(MESSAGE + 12, b'\x18\x19')
    elif mutation == 'payload_id': machine.write(MESSAGE + 16, b'\1')
    elif mutation == 'incremented_id': machine.write(0x0307EBA7, b'\0')
    elif mutation == 'mode': machine.write(0x0307EB98, b'\x1a')
    elif mutation == 'arm': machine.cpu.branch(observer.ENTRY)
    else:
        machine.uc.reg_write(UC_ARM_REG_CPSR, (machine.cpu.cpsr & ~31) | 0x12)
        machine.cpu.set_reg(14, 0x03C046A9)  # LR is banked when changing CPU mode.
    with pytest.raises(Trap, match='sound cleanup|exact native Thumb'):
        observer.parameter(None, observer.ENTRY, 2, None)
    assert observer.requests == 0 and observer.candidate is None


@pytest.mark.parametrize('owner,field,value', [
    ('endpoint', 'request_id', 1), ('endpoint', 'packets', 7),
    ('endpoint', 'completions', 0), ('endpoint', 'acknowledgements', 0),
    ('endpoint', 'reply_pending', True), ('mailbox', 'stream_stop', 3),
    ('mailbox', 'stream_stop_completions', 0), ('guard', 'stream_release_consumed', 0),
    ('guard', 'stream_release_inflight', None),
])
def test_cleanup_requires_its_acknowledged_native_lifecycle(cleanup, owner, field, value):
    machine, guard, observer = cleanup
    target = {'endpoint': guard.sound_endpoint, 'mailbox': machine.dsp_mailbox, 'guard': guard}[owner]
    setattr(target, field, value)
    with pytest.raises(Trap, match='acknowledged startup and accepted release'):
        observer.parameter(None, observer.ENTRY, 2, None)
    assert observer.requests == 0


def test_unrelated_signed_caller_is_untouched(cleanup):
    machine, _, observer = cleanup
    machine.cpu.set_reg(14, 0x03C052CD)
    before = machine.cpu.snapshot(), machine.read(0x0307EC98, 0x308)
    observer.parameter(None, observer.ENTRY, 2, None)
    assert observer.requests == 0 and observer.queued == []
    assert before == (machine.cpu.snapshot(), machine.read(0x0307EC98, 0x308))


def test_one_successful_token_reserved_once_survives_mutable_cleanup_and_completes(cleanup):
    machine, guard, observer = cleanup
    original_enqueue(machine)
    with pytest.raises(Trap, match='one successful native queue token'):
        observer.reserve(SLOT + 2)
    observer.reserve(SLOT)
    assert observer.queued == [] and observer.inflight == SLOT
    machine.write(0x0307EB84, bytes(0x90))
    machine.write(MESSAGE, bytes(17))
    machine.write(SLOT, bytes(4))
    guard.stream_release_inflight = None
    machine.cpu.branch(0x03C0442B)
    assert observer.validate()
    with pytest.raises(Trap, match='one successful native queue token'):
        observer.reserve(SLOT)
    observer.complete()
    assert observer.inflight is None and observer.completions == 1
    with pytest.raises(Trap, match='no reserved native queue token'):
        observer.complete()


def test_failed_native_enqueue_cannot_authorize_later_identical_packet(cleanup):
    machine, _, observer = cleanup
    original_enqueue(machine, full=True)
    machine.write(SLOT, observer.PACKET_BYTES)
    with pytest.raises(Trap, match='one successful native queue token'):
        observer.reserve(SLOT)


@pytest.mark.parametrize('address', [0x03C04698, 0x03C046A4, 0x03C029E8,
    0x03C02B64, 0x03C04864, 0x03C413D0, 0x5758, 0x57C2, 0x5934, 0xC5FC])
def test_original_code_remains_checked_through_reserved_delay(cleanup, address):
    machine, _, observer = cleanup
    original_enqueue(machine)
    observer.reserve(SLOT)
    original = machine.read(address, 1)
    try:
        machine.write(address, bytes((original[0] ^ 1,)))
        with pytest.raises(Trap, match='original code changed'):
            observer.complete()
    finally:
        machine.write(address, original)
    assert observer.inflight == SLOT and observer.completions == 0


def test_close_removes_only_owned_hooks_and_is_idempotent(cleanup):
    machine, _, observer = cleanup
    previous_mode_hooks = list(machine.factory_fallback.sound_resources.hooks)
    observer.close()
    observer.close()
    assert observer.hooks == []
    assert machine.factory_fallback.sound_resources.hooks == previous_mode_hooks


def setup_copy_boundary(machine, observer):
    observer.parameter(None, observer.ENTRY, 2, None)
    machine.cpu.set_reg(13, STACK - 40)
    machine.cpu.set_reg(4, SLOT)
    machine.cpu.set_reg(5, 0x0307EF98)
    machine.cpu.set_reg(6, 0x0307EF58)
    machine.w32(STACK - 36, STACK - 8)
    machine.w32(STACK - 32, 2)
    machine.w32(STACK - 12, 0x03C02A01)
    machine.write(STACK - 8, observer.PACKET_BYTES)
    machine.write(SLOT, observer.PACKET_BYTES)
    machine.cpu.branch(observer.COPIED | 1)


@pytest.mark.parametrize('mutation', ['source', 'count', 'return', 'payload', 'copy',
    'slot', 'alignment', 'queue_register', 'duplicate'])
def test_successful_copy_requires_exact_source_destination_and_native_stack(cleanup, mutation):
    machine, _, observer = cleanup
    setup_copy_boundary(machine, observer)
    if mutation == 'source': machine.w32(STACK - 36, STACK)
    elif mutation == 'count': machine.w32(STACK - 32, 3)
    elif mutation == 'return': machine.w32(STACK - 12, 0x03C02A03)
    elif mutation == 'payload': machine.write(STACK - 8, b'\0')
    elif mutation == 'copy': machine.write(SLOT, b'\0')
    elif mutation == 'slot': machine.cpu.set_reg(4, observer.QUEUE_END)
    elif mutation == 'alignment': machine.cpu.set_reg(4, SLOT + 1)
    elif mutation == 'queue_register': machine.cpu.set_reg(5, 0x0307EF94)
    else: observer.copied(None, observer.COPIED, 2, None)
    before = observer.enqueued, list(observer.queued)
    with pytest.raises(Trap, match='native successful queue copy changed'):
        observer.copied(None, observer.COPIED, 2, None)
    assert before == (observer.enqueued, observer.queued)


def test_unrelated_task_copy_or_return_does_not_consume_candidate(cleanup):
    machine, _, observer = cleanup
    setup_copy_boundary(machine, observer)
    machine.cpu.set_reg(13, STACK - 0x100)
    observer.copied(None, observer.COPIED, 2, None)
    machine.cpu.branch(observer.RETURN | 1)
    observer.returned(None, observer.RETURN, 2, None)
    assert observer.candidate == (STACK, False) and observer.queued == []


@pytest.mark.parametrize('copied,result', [(False, 0), (False, 1), (True, 0x10003800)])
def test_return_result_must_match_successful_copy_or_exact_full_queue(cleanup, copied, result):
    machine, _, observer = cleanup
    setup_copy_boundary(machine, observer)
    if copied: observer.copied(None, observer.COPIED, 2, None)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(0, result)
    machine.cpu.branch(observer.RETURN | 1)
    with pytest.raises(Trap, match='native enqueue result changed'):
        observer.returned(None, observer.RETURN, 2, None)


@pytest.mark.parametrize('full,wrap', [(False, False), (True, False), (False, True)])
def test_original_cleanup_queue_on_native_hook_backend(firmware, tmp_path, full, wrap):
    machine = OT715Machine(firmware, native_hooks='native', output_dir=tmp_path,
                          profile=OT715Profile(auto_power_on=False))
    try:
        machine._remap_low_ram()
        machine.write(0, machine.firmware.data[0x507188:0x567188])
        prepare_cleanup(machine, machine.dsp_mailbox.guard)
        observer = machine.factory_fallback.sound_cleanup
        result = original_enqueue(machine, full=full, wrap=wrap)
        assert result == (0x10003800 if full else 0)
        assert observer.queued == ([] if full else [observer.QUEUE_BASE if wrap else SLOT])
        assert observer.candidate is None
        assert_virtual_nor_views(machine)
    finally:
        machine.factory_fallback.close()
        machine.power_idle.close()


def test_strict_ot_machine_has_no_cleanup_observer_or_fallback(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=False, auto_power_on=False))
    assert machine.factory_fallback is None and machine.dsp_mailbox is None
