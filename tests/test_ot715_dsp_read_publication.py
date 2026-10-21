"""Publication reuse always rechecks its device inputs and ownership interval."""
from types import SimpleNamespace

import pytest

from ot715.dsp import DspControl
from ot715.dsp_read_cache import DspReadCache
from ot715.factory_resources import EXPECTED_SHA256, EXPECTED_SIZE
from ot715.frame_timer import FrameTimer
from test_ot715_dsp_read_cache import firmware, phones, load, observable  # noqa: F401


class FirmwareExtent:
    def __len__(self):
        return EXPECTED_SIZE


class ScalarTransport:
    scalar_reads_available = True

    def __init__(self):
        self.publications, self.revocations = [], []
        self.active = False
        self.invalidations = 0

    def end_scalar_reads(self):
        self.active = False

    def resume_scalar_reads(self):
        self.active = True

    def invalidate_scalar_reads(self):
        self.invalidations += 1

    def publish_scalar_values(self, values):
        values = tuple(values)
        assert values
        if any(type(value) is not int or not 0 <= value <= 0xFFFF for _, value in values):
            raise ValueError('Scalar MMIO publication requires aligned mapped halfwords')
        self.publications.append(values)

    def clear_scalar_values(self, offsets):
        self.revocations.append(tuple(offsets))


def publication_fixture(adapter_class=DspReadCache):
    dsp = DspControl(offline=True)
    timer = FrameTimer(offline=True)
    owners = {address: dsp for address in DspReadCache.CLOCK_ADDRESSES}
    owners.update({address: timer for address in DspReadCache.ACTION_ADDRESSES + DspReadCache.COUNT_ADDRESSES})
    owners[DspControl.FRAME_STATUS] = dsp
    routes = []

    def device(address, width):
        assert width == 2
        routes.append(address)
        return owners.get(address)

    machine = SimpleNamespace(dsp=dsp, frame_timer=timer,
        firmware=SimpleNamespace(data=FirmwareExtent(), sha256=EXPECTED_SHA256),
        _input_trace=None, irq_gate_reads=SimpleNamespace(enabled=True),
        irq_boundary=SimpleNamespace(replaying=False),
        devices=SimpleNamespace(trace_mmio=False, _device=device))
    transport = ScalarTransport()
    return machine, adapter_class(machine, transport), transport, owners, routes


def interval(adapter):
    adapter.begin_slice()
    values = dict(adapter._published)
    adapter.end_slice()
    return values


def test_unchanged_values_recheck_all_owners_and_derived_clocks_remain_current():
    machine, adapter, transport, owners, routes = publication_fixture()
    expected = interval(adapter)
    for tick in range(1, 8):
        machine.dsp.ticks = tick
        assert interval(adapter) == expected
    assert routes == list(DspReadCache.ADDRESSES) * 8
    assert len(transport.publications) == 1
    machine.dsp.ticks = 8
    current = interval(adapter)
    assert current[DspControl.FRAME_COUNTER_LOW] == current[DspControl.FRAME_T2] == current[DspControl.FRAME_T3] == 1
    assert current[DspControl.FRAME_T1] == 0


@pytest.mark.parametrize('which,attribute,value,low,high', [
    ('frame_timer', 'action_remaining', 0x23456, FrameTimer.ACTION_COUNT_LOW, FrameTimer.ACTION_COUNT_HIGH),
    ('frame_timer', 'remaining', 0x1ABCDEF, FrameTimer.COUNT_LOW, FrameTimer.COUNT_HIGH)])
def test_live_count_changes_refresh_without_clock_or_owner_changes(which, attribute, value, low, high):
    machine, adapter, transport, owners, routes = publication_fixture()
    interval(adapter)
    setattr(getattr(machine, which), attribute, value)
    current = interval(adapter)
    assert (current[low], current[high]) == (value & 0xFFFF, value >> 16)
    setattr(getattr(machine, which), attribute, None)
    current = interval(adapter)
    assert (current[low], current[high]) == (0, 0x8000)


def test_same_ready_value_after_request_revocation_is_published_again():
    machine, adapter, transport, owners, routes = publication_fixture()
    machine.dsp.frame_word = 0x8000
    adapter.begin_slice()
    assert adapter._published[DspControl.FRAME_STATUS] == 0x8000
    # A request followed by a real later completion can return to the same
    # value before the next interval. The intermediate revocation must survive.
    adapter.after_write(DspControl.FRAME_REQUEST, 2, 1)
    assert DspControl.FRAME_STATUS not in adapter._published
    adapter.end_slice()
    current = interval(adapter)
    assert current[DspControl.FRAME_STATUS] == 0x8000
    assert (DspControl.FRAME_STATUS - adapter.BASE, 0x8000) in transport.publications[-1]


def test_repeated_request_release_stores_cannot_relearn_an_absent_ready_value():
    machine, adapter, transport, owners, routes = publication_fixture()
    machine.dsp.frame_word = 0x8000
    adapter.begin_slice()
    adapter.after_write(DspControl.FRAME_REQUEST, 2, 0)
    adapter.after_write(DspControl.FRAME_REQUEST, 2, 1)
    assert transport.revocations == [(DspControl.FRAME_STATUS-adapter.BASE,)]
    adapter.end_slice()
    assert interval(adapter)[DspControl.FRAME_STATUS] == 0x8000
    adapter.begin_slice()
    adapter.after_write(DspControl.FRAME_REQUEST, 2, 0)
    adapter.end_slice()
    assert len(transport.revocations) == 2


@pytest.mark.parametrize('high,attribute', [
    (FrameTimer.ACTION_COUNT_HIGH, 'action_remaining'), (FrameTimer.COUNT_HIGH, 'remaining')])
def test_real_high_programming_store_refreshes_immediate_and_next_interval_values(high, attribute):
    machine, adapter, transport, owners, routes = publication_fixture()
    adapter.begin_slice()
    setattr(machine.frame_timer, attribute, 0x12345)
    adapter.after_write(high, 2, 1)
    assert adapter._published[high] == 1
    adapter.end_slice()
    current = interval(adapter)
    assert current[high] == 1
    assert (high - adapter.BASE, 1) in transport.publications[-1]


@pytest.mark.parametrize('address', [DspControl.FRAME_COUNTER_LOW, FrameTimer.ACTION_COUNT_LOW,
                                   FrameTimer.COUNT_LOW, DspControl.FRAME_STATUS])
def test_live_route_loss_and_recovery_cannot_reuse_missing_authorizations(address):
    machine, adapter, transport, owners, routes = publication_fixture()
    machine.dsp.frame_word = 0x8000
    expected = interval(adapter)
    original = owners[address]
    owners[address] = object()
    current = interval(adapter)
    assert address not in current and transport.invalidations
    owners[address] = original
    assert interval(adapter) == expected
    assert any(offset == address - adapter.BASE for offset, _ in transport.publications[-1])


def test_replaced_owner_lookup_is_called_even_when_all_device_inputs_are_unchanged():
    machine, adapter, transport, owners, routes = publication_fixture()
    interval(adapter)
    calls = []
    original = machine.devices._device

    def override(address, width):
        calls.append((address, width))
        return original(address, width)

    machine.devices._device = override
    interval(adapter)
    assert calls == [(address, 2) for address in DspReadCache.ADDRESSES]


@pytest.mark.parametrize('guard', ['disabled', 'replay', 'dsp-offline', 'timer-offline', 'rollover'])
def test_guard_failure_then_restoration_cannot_leave_old_interval_authorization(guard):
    machine, adapter, transport, owners, routes = publication_fixture()
    expected = interval(adapter)
    if guard == 'disabled':
        machine.irq_gate_reads.enabled = False
    elif guard == 'replay':
        machine.irq_boundary.replaying = True
    elif guard == 'dsp-offline':
        machine.dsp.offline = False
    elif guard == 'timer-offline':
        machine.frame_timer.offline = False
    else:
        machine.dsp.ticks = 1326 * 2048 * 8
    current = interval(adapter)
    assert current != expected and transport.invalidations
    machine.irq_gate_reads.enabled = machine.dsp.offline = machine.frame_timer.offline = True
    machine.irq_boundary.replaying = False
    machine.dsp.ticks = 0
    assert interval(adapter) == expected


@pytest.mark.parametrize('attribute,value', [('ticks', 0.0), ('action_remaining', 1.0),
                                           ('remaining', 1.0)])
def test_numeric_equality_cannot_bypass_original_invalid_value_handling(attribute, value):
    machine, adapter, transport, owners, routes = publication_fixture()
    owner = machine.dsp if attribute in ('ticks', 'frame_word') else machine.frame_timer
    setattr(owner, attribute, int(value))
    interval(adapter)
    setattr(owner, attribute, value)
    with pytest.raises((TypeError, ValueError)):
        interval(adapter)


@pytest.mark.parametrize('component,address,pc', [
    ('dsp', DspControl.FRAME_COUNTER_HIGH, 0x56D8),
    ('frame_timer', FrameTimer.ACTION_COUNT_LOW, 0x8808)])
def test_device_read_override_between_intervals_runs_and_restoration_relearns_history(
        phones, monkeypatch, component, address, pc):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        instance.dsp.advance(65536 * 8)
        for _ in range(8):
            load(instance, address, pc)
        owner = getattr(instance, component)
        original = owner.read
        calls = []

        def replacement(address, width):
            calls.append((address, width))
            return original(address, width)

        before = instance.dsp_read_cache.fast_reads
        with monkeypatch.context() as patch:
            patch.setattr(owner, 'read', replacement)
            for _ in range(6):
                load(instance, address, pc)
        assert calls == [(address, 2)] * 6
        assert instance.dsp_read_cache.fast_reads == before
        for _ in range(6):
            load(instance, address, pc)
        assert instance.pending is None
        assert instance.devices.polls[(pc, address, 2)][1] == 20
        if instance is fast:
            assert before and instance.dsp_read_cache.fast_reads > before
    assert observable(fast) == observable(slow)
