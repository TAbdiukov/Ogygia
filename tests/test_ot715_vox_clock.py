"""Original stream1 activation4 owns bounded virtual-clock client5 holds."""
import pytest

from phoneemu.errors import Trap
from ot715.factory_resources import CLOCK_CLIENT_PCS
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
    native_options(machine)
    machine.write(0x0307EB98, b'\x0c')
    native_mode_parameters(machine, 12)
    machine.w32(0x25D4, 0x1A20)
    machine.write(0x03098714, b'\1\1')
    machine.write(0x0309872B, b'\1')
    return machine


def driver_call(machine, request):
    stop = 0x03CD8D22 if request else 0x03CD8E7C
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original VOX clock driver returned')
        uc.emu_stop()
    hook = machine._code_hook(reached, stop)
    try:
        machine.cpu.set_reg(13, 0x00100FC0)
        machine.cpu.branch((0x03CD8D1C if request else 0x03CD8E76) | 1)
        assert machine.run(1, quantum=2000) == 'original VOX clock driver returned'
    finally:
        machine.uc.hook_del(hook)


def released_context(machine):
    stream = machine.dsp_mailbox.guard.vox_stream
    stream.descriptor, stream.pending_descriptor = stream.pending_descriptor, None
    stream.phase, stream.starts, stream.stops = 'stopped', 1, 1
    machine.write(0x03098715, b'\0')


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
    assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data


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
