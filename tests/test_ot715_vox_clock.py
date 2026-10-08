"""Original stream1 activation4 owns bounded virtual-clock client5 holds."""
from types import MethodType, SimpleNamespace

import pytest

from phoneemu.errors import Trap
from ot715.factory_resources import CLOCK_CLIENT_PCS, VOX_ACTION_CALLBACK_RANGES
from ot715.vox_stream import VoxStream
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, clock_abi, firmware, open_tag  # noqa: F401
from test_ot715_activation_clock import activation  # noqa: F401
from test_ot715_sound_resources import native_mode_parameters
from test_ot715_vox_factory_resources import native_options, prepare_vox_context


@pytest.fixture
def vox_clock(activation):
    machine = activation
    handle = open_tag(machine, 0x17)
    machine.write(0x03084656, handle.to_bytes(2, 'little'))
    prepare_vox_context(machine)
    stream = machine.dsp_mailbox.guard.vox_stream
    stream.discarded_before_control = 0
    stream._serviced_count = MethodType(VoxStream._serviced_count, stream)
    native_options(machine)
    machine.write(0x0307EB98, b'\x0c')
    native_mode_parameters(machine, 12)
    machine.w32(0x25D4, 0x1A20)
    machine.write(0x03098714, b'\1\1')
    machine.write(0x0309872B, b'\1')
    return machine


DRIVER_SP = 0x00100F00


def driver_call(machine, request):
    stop = 0x03CD8D22 if request else 0x03CD8E7C
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original VOX clock driver returned')
        uc.emu_stop()
    hook = machine._code_hook(reached, stop)
    try:
        machine.cpu.set_reg(13, DRIVER_SP)
        machine.cpu.branch((0x03CD8D1C if request else 0x03CD8E76) | 1)
        assert machine.run(1, quantum=2000) == 'original VOX clock driver returned'
    finally:
        machine.uc.hook_del(hook)


def released_context(machine):
    stream = machine.dsp_mailbox.guard.vox_stream
    stream.descriptor, stream.pending_descriptor = stream.pending_descriptor, None
    stream.phase, stream.starts, stream.stops = 'stopped', 1, 1
    machine.write(0x03098715, b'\0')


def action_callback_context(machine, task):
    """Retain the observed source-zero stack around the unchanged driver call.

    This isolated clock fixture supplies the surrounding callback frame, not
    a playback completion. Real-reset/contact captures execute that dispatcher.
    """
    raw = machine.firmware.data
    for start, end, delta in VOX_ACTION_CALLBACK_RANGES:
        machine.write(start, raw[start+delta:end+delta])
    machine.frame_timer = SimpleNamespace(service_snapshot_open=True)
    machine.write(0x03080906, b'\4\0')
    machine.write(0x03093DA4, b'\0')
    machine.write(0x03093DA8, b'\6')
    machine.w32(0x25D4, task)
    for offset, value in ((20, 0x03CD84F9), (28, 0xCB7F),
                          (76, 0x632B), (108, 0x640D)):
        machine.w32(DRIVER_SP+offset, value)


@pytest.mark.parametrize('interrupted_task', [0x1A20, 0x17E0, 0x16E0, 0x1B20])
def test_original_action6_vox_clock_owns_request_and_release_independent_of_interrupted_task(
        vox_clock, interrupted_task):
    machine = vox_clock
    before = machine.read(0x0307EB64, 14)
    action_callback_context(machine, interrupted_task)
    driver_call(machine, True)
    assert machine.read(0x03094FA3, 1) == b'\1'
    assert machine.read(0x0307EB6C, 1) == b'\1'
    released_context(machine)
    # Interrupted task16E0 is not the separately guarded direct1918 route:
    # this retained source-zero callback has no cancellation token.
    driver_call(machine, False)
    assert machine.read(0x03094FA3, 1) == b'\0'
    assert machine.read(0x0307EB64, 14) == before
    assert machine.factory_fallback.clock_client_lookups == 2
    assert_virtual_nor_views(machine)


@pytest.mark.parametrize('is_request', [True, False])
@pytest.mark.parametrize('interrupted_task', [0x1A20, 0x17E0, 0x16E0, 0x1B20])
@pytest.mark.parametrize('change', ['snapshot', 'status', 'pending-action6', 'action',
                                   'driver-return', 'dispatcher-return', 'worker-return', 'handler-return',
                                   'source-zero-code', 'dispatcher-code', 'callback-code'])
def test_vox_clock_rejects_unowned_action_callback_before_native_reference_change(
        vox_clock, is_request, interrupted_task, change):
    machine = vox_clock
    if not is_request:
        driver_call(machine, True)
        released_context(machine)
    action_callback_context(machine, interrupted_task)
    if not is_request and interrupted_task == 0x16E0:
        # Even a valid direct1918 cancellation owner cannot replace this
        # malformed source-zero callback's independently retained provenance.
        stream = machine.dsp_mailbox.guard.vox_stream
        stream.request_id, stream.cancelled = 7, 1
        stream.cancel_candidate = (stream.starts, stream.request_id)
        machine.write(0x03098733, b'\7')
    if change == 'snapshot':
        machine.frame_timer.service_snapshot_open = False
    elif change == 'status':
        machine.write(0x03080906, b'\1\0')
    else:
        address = {'pending-action6': 0x03093DA4, 'action': 0x03093DA8,
                   'driver-return': DRIVER_SP+20, 'dispatcher-return': DRIVER_SP+28,
                   'worker-return': DRIVER_SP+76, 'handler-return': DRIVER_SP+108,
                   'source-zero-code': 0x6326, 'dispatcher-code': 0xCB7A,
                   'callback-code': 0x03CD84F4}[change]
        machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    before = machine.read(0x0307EB64, 14)
    lookups = machine.factory_fallback.clock_client_lookups
    with pytest.raises(Trap, match='VOX clock client5'):
        driver_call(machine, is_request)
    assert machine.factory_fallback.clock_client_lookups == lookups
    assert machine.read(0x0307EB64, 14) == before


def test_two_native_callback_clock_cycles_balance_references_across_interrupted_tasks(vox_clock):
    machine = vox_clock
    stream = machine.dsp_mailbox.guard.vox_stream
    descriptor = stream.pending_descriptor
    before = machine.read(0x0307EB64, 14)
    for generation, task in enumerate((0x1A20, 0x17E0), 1):
        # Supply the endpoint's already-retired/fresh-descriptor boundary;
        # original activation and release instructions own the actual holds.
        stream.phase, stream.pending_descriptor = 'idle', descriptor
        machine.write(0x03098715, b'\1')
        action_callback_context(machine, task)
        driver_call(machine, True)
        assert machine.read(0x0307EB6C, 1) == b'\1'
        released_context(machine)
        stream.starts = stream.stops = generation
        action_callback_context(machine, 0x1B20)
        driver_call(machine, False)
        assert machine.read(0x0307EB64, 14) == before
    assert machine.factory_fallback.clock_client_lookups == 4


@pytest.mark.parametrize('release_task', [0x1A20, 0x17E0, 0x16E0])
def test_original_vox_activation_and_release_preserve_native_reference_counts(vox_clock, release_task):
    machine = vox_clock
    before = machine.read(0x0307EB64, 14)
    driver_call(machine, True)
    assert machine.read(0x03094FA3, 1) == b'\1'
    assert machine.read(0x0307EB6C, 1) == b'\1'
    assert machine.factory_fallback.clock_client_lookups == 1
    driver_call(machine, True)  # Native already-active branch does not increment.
    assert machine.factory_fallback.clock_client_lookups == 1
    released_context(machine)
    machine.w32(0x25D4, release_task)
    if release_task == 0x16E0:
        stream = machine.dsp_mailbox.guard.vox_stream
        stream.request_id, stream.cancelled = 7, 1
        stream.cancel_candidate = (stream.starts, stream.request_id)
        machine.write(0x03098733, b'\7')
    driver_call(machine, False)
    assert machine.read(0x03094FA3, 1) == b'\0'
    assert machine.read(0x0307EB64, 14) == before
    assert machine.factory_fallback.clock_client_lookups == 2
    driver_call(machine, False)  # Already released: no underflow.
    assert machine.factory_fallback.clock_client_lookups == 2
    assert_virtual_nor_views(machine)


@pytest.mark.parametrize('discarded', [0, 1])
def test_native_clock_release_counts_serviced_starts_after_precontrol_retirement(vox_clock, discarded):
    machine = vox_clock
    before = machine.read(0x0307EB64, 14)
    driver_call(machine, True)
    released_context(machine)
    stream = machine.dsp_mailbox.guard.vox_stream
    # The current stopped request follows an actual START retired before
    # CONTROL. That earlier signed cleanup created no synthetic STOP/release.
    stream.starts, stream.stops = 2, 1
    stream.discarded_before_control = discarded
    stream.request_id, stream.cancelled = 7, 1
    stream.cancel_candidate = (2, 7)
    machine.write(0x03098733, b'\7')
    machine.w32(0x25D4, 0x16E0)
    if discarded:
        driver_call(machine, False)
        assert machine.read(0x0307EB64, 14) == before
        assert machine.factory_fallback.clock_client_lookups == 2
    else:
        with pytest.raises(Trap, match='exact native stream1 activation4 ownership'):
            driver_call(machine, False)
        assert machine.read(0x0307EB6C, 1) == b'\1'
        assert machine.factory_fallback.clock_client_lookups == 1
    assert stream.starts == 2 and stream.stops == 1


@pytest.mark.parametrize('change', ['missing-token', 'old-generation', 'old-request',
                                   'not-cancelled', 'native-request', 'phase', 'stop-count'])
def test_vox_preview_release_requires_current_native_cancel_owner(vox_clock, change):
    machine = vox_clock
    driver_call(machine, True)
    released_context(machine)
    machine.w32(0x25D4, 0x16E0)
    stream = machine.dsp_mailbox.guard.vox_stream
    stream.request_id, stream.cancelled = 7, 1
    stream.cancel_candidate = (1, 7)
    machine.write(0x03098733, b'\7')
    if change == 'missing-token':
        stream.cancel_candidate = None
    elif change == 'old-generation':
        stream.cancel_candidate = (0, 7)
    elif change == 'old-request':
        stream.cancel_candidate = (1, 6)
    elif change == 'not-cancelled':
        stream.cancelled = 0
    elif change == 'native-request':
        machine.write(0x03098733, b'\6')
    elif change == 'phase':
        stream.phase = 'controlled'
    else:
        stream.stops = 0
    with pytest.raises(Trap, match='exact native stream1 activation4 ownership'):
        driver_call(machine, False)
    assert machine.factory_fallback.clock_client_lookups == 1
    assert machine.read(0x0307EB6C, 1) == b'\1'


@pytest.mark.parametrize('pc', CLOCK_CLIENT_PCS)
def test_client5_cannot_borrow_arbitrary_or_alternate_bank_callers(activation, pc):
    before = activation.read(0x0307EB64, 14)
    with pytest.raises(Trap, match='exact native request/release'):
        activation.call(pc, 5)
    assert activation.read(0x0307EB64, 14) == before
    assert activation.factory_fallback.clock_client_lookups == 0


@pytest.mark.parametrize('change', ['task', 'selector', 'state', 'descriptor', 'option',
                                   'mode-row', 'stream-phase', 'no-owner', 'release-task-request',
                                   'cancel-task-request',
                                   'driver-code', 'map-byte'])
def test_vox_clock_request_rejects_unproved_stream_or_native_data(vox_clock, change):
    machine = vox_clock
    if change == 'mode-row':
        machine.factory_fallback.sound_resources.active.remove(0)
    elif change == 'stream-phase':
        machine.dsp_mailbox.guard.vox_stream.phase = 'controlled'
    elif change == 'no-owner':
        machine.dsp_mailbox.guard.vox_stream = None
    elif change == 'release-task-request':
        machine.w32(0x25D4, 0x17E0)
    elif change == 'cancel-task-request':
        machine.w32(0x25D4, 0x16E0)
    else:
        address = {'task': 0x25D4, 'selector': 0x0309872B, 'state': 0x03098715,
                   'descriptor': 0x0307EBDC, 'option': 0x0307EBA5,
                   'driver-code': 0x03CD8D1E, 'map-byte': 0x030E33A6}[change]
        machine.write(address, bytes((machine.read(address, 1)[0] ^ 2,)))
    with pytest.raises(Trap, match='VOX|clock client|CPU'):
        driver_call(machine, True)
    assert machine.read(0x0307EB6C, 1) == b'\0'
    assert machine.factory_fallback.clock_client_lookups == 0
