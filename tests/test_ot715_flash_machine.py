"""Original NOR transactions through OT machine permissions, aliases and restart."""
import json

import pytest

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715 import state as state_adapter
from phoneemu.memory import MemoryRegion
from phoneemu.savestates import load_state, save_state
from test_ot715_factory_resources import firmware  # noqa: F401


BASE, END = 0x03A00000, 0x03AF0000
TARGET, OFFSET = 0x03A101FE, 0x101FE


def test_external_default_real_boot_metadata_program_survives_restart(firmware, tmp_path):
    path = tmp_path / 'phone.nv'
    flash_events = []

    def trace(category, event, **fields):
        if category == 'flash' and event in ('begin', 'poll', 'complete'):
            flash_events.append((event, fields))

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path / 'first',
                          nvram=path, trace=trace)
    raw = machine.firmware.data
    mapped_nor = machine.read(BASE, len(raw))
    assert raw[OFFSET:OFFSET + 2] == b'\xff\xff'
    assert machine.flash.writable_ranges == ((BASE, END),)
    assert machine.flash.sector_regions == ((BASE, END, 0x10000),)
    arguments = []

    def native_program_call(uc, address, size, data):
        # Observe the actual filesystem call, without replacing any instruction.
        arguments.append(tuple(machine.cpu.reg(n) for n in range(4)))

    def native_program_return(uc, address, size, data):
        machine.pending = ('stop', 'native_metadata_program_returned')
        uc.emu_stop()

    machine._code_hook(native_program_call, 0x03C12F9C)
    machine._code_hook(native_program_return, 0x03C12FA0)
    assert machine.run(6000, quantum=1000) == 'native_metadata_program_returned'
    assert arguments == [(TARGET, 0, 0x0307041A, 1)]
    assert machine.cpu.reg(0) == 0
    assert machine.read(0x0307041A, 2) == b'\x7f\x0e'
    assert machine.flash.completed == 1 and machine.flash.failed == 0
    assert machine.flash.pending is None and machine.flash.state == 'ARRAY'
    begins = [fields for event, fields in flash_events if event == 'begin']
    assert len(begins) == 1
    assert begins[0]['operation'] == 'program' and begins[0]['address'] == TARGET
    assert begins[0]['size'] == 2 and begins[0]['error'] is None
    assert any(event == 'poll' for event, _ in flash_events)
    expected = raw[:OFFSET] + b'\x7f' + raw[OFFSET + 1:]
    expected_view = mapped_nor[:OFFSET] + b'\x7f' + mapped_nor[OFFSET + 1:]
    assert bytes(machine.flash.data) == expected
    assert machine.read(BASE, len(raw)) == expected_view
    assert machine.read(0x03200000, 0x400000) == mapped_nor[0x200000:]
    assert machine.flash.save()
    state = json.loads(path.read_text())
    assert state['changes'] == [{'offset': OFFSET, 'data': '7f'}]
    assert state['sector_regions'] == [[BASE, END, 0x10000]]
    assert firmware.read_bytes() == raw

    restarted = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path / 'restart',
                             nvram=path)
    assert bytes(restarted.flash.data) == expected
    assert restarted.read(BASE, len(raw)) == expected_view
    assert restarted.read(0x03200000, 0x400000) == mapped_nor[0x200000:]
    # Physical storage is distinct from initialized RAM, even at matching offsets.
    assert restarted.read(0x030101FE, 2) == raw[OFFSET:OFFSET + 2]
    assert restarted.read(0x03FFE000, 0x2000) == mapped_nor[0x5FE000:]
    assert not restarted.flash.dirty and not restarted.flash.save()


def _call_original_programmer(machine):
    """Run the original aligned programmer without requiring unrelated boot HLE."""
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture stack/source/return', 'rwx', 0))
    machine.write(0x00100200, b'\x7f\xff')
    machine.w32(0x03000018, TARGET)
    machine.w32(0x0300001C, 0x00100200)
    # Retained external-memory timing configuration is isolated caller setup.
    # Native commands, device status and return values execute unchanged.
    machine.devices.write(0x06002018, 2, 0x108)
    machine.devices.write(0x0600201C, 2, 0x108)
    machine.cpu.set_reg(0, 1)
    machine.cpu.set_reg(13, 0x00100F00)
    machine.cpu.set_reg(14, 0x00100001)

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original_programmer_returned')
        uc.emu_stop()

    machine._code_hook(returned, 0x00100000)
    machine.cpu.branch(0x035FD0AF)
    assert machine.run(8, quantum=1000) == 'original_programmer_returned'
    return machine.cpu.reg(0)


@pytest.mark.parametrize('policy', ['explicit-empty', 'strict-default', 'read-only'])
def test_external_machine_protection_reaches_native_failure_without_mutation(firmware, tmp_path, policy):
    profile = {'explicit-empty': OT715Profile(flash_writable_ranges=()),
               'strict-default': OT715Profile(factory_resource_fallback=False),
               'read-only': OT715Profile()}[policy]
    path = tmp_path / 'protected.nv'
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=profile, nvram=path, read_only_nvram=policy == 'read-only')
    mapped_nor = machine.read(BASE, len(machine.firmware.data))
    if policy == 'strict-default':
        assert machine.flash.sector_sizes is None and machine.flash.sector_regions is None
    if policy != 'read-only':
        assert machine.flash.writable_ranges == ()
    assert _call_original_programmer(machine) == 0x81
    assert machine.flash.completed == 0 and machine.flash.failed == 1
    assert machine.flash.pending is None and machine.flash.state == 'ARRAY'
    assert bytes(machine.flash.data) == machine.firmware.data
    assert machine.read(BASE, len(machine.firmware.data)) == mapped_nor
    if policy == 'read-only':
        assert not machine.flash.save() and not path.exists()
    else:
        assert machine.flash.save()
        assert json.loads(path.read_text())['changes'] == []


def test_external_machine_inflight_nor_archive_preserves_device_time_and_staged_bytes(firmware, tmp_path):
    storage = tmp_path / 'phone.nv'
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path / 'source',
                          nvram=storage, profile=OT715Profile(nor_deadline_clock=True))
    raw = machine.firmware.data
    assert machine.flash.busy_reads is None
    pending_irqs = machine.irq.pending
    for offset, value in ((0xaaa, 0xaa), (0x554, 0x55), (0xaaa, 0xa0)):
        machine.flash.write((TARGET & ~0xfff) + offset, 2, value)
    machine.flash.write(TARGET, 2, 0xff7f)
    machine._advance_devices(None)
    assert machine.flash.time == machine.time == 1
    pending = machine.flash.pending
    assert pending.ready_at == 2 and pending.reads_remaining is None
    assert pending.staged == b'\x7f\xff' and not pending.finished
    for _ in range(100):
        machine.flash.read(TARGET, 2)
    assert machine.flash.pending is pending and machine.flash.completed == 0
    assert machine.read(TARGET, 2) == b'\xff\xff'
    assert machine.flash.save()
    assert json.loads(storage.read_text())['changes'] == []
    persisted = storage.read_bytes()
    archive = tmp_path / 'in-flight.ppst'
    save_state(machine, archive)
    clone = load_state(machine, archive)
    try:
        assert storage.read_bytes() == persisted
        assert clone.flash.busy_reads is None and clone.flash.time == clone.time == 1
        assert clone.flash.pending is not pending
        assert clone.flash.pending.ready_at == 2 and clone.flash.pending.reads_remaining is None
        assert clone.flash.pending.staged == pending.staged and not clone.flash.pending.finished
        for _ in range(100):
            clone.flash.read(TARGET, 2)
        assert clone.flash.completed == 0 and clone.read(TARGET, 2) == b'\xff\xff'
        assert clone.irq.pending == pending_irqs
        # One remaining board phase completes the same in-flight operation
        # automatically, keeping source CPU/device state and storage separate.
        clone._advance_devices(None)
        assert clone.flash.time == clone.time == 2 and clone.flash.pending is None
        assert clone.flash.completed == 1 and clone.flash.failed == 0
        assert clone.read(TARGET, 2) == b'\x7f\xff'
        assert clone.irq.pending == pending_irqs
        assert clone.flash.save()
        assert json.loads(storage.read_text())['changes'] == [{'offset': OFFSET, 'data': '7f'}]
        assert machine.flash.pending is pending and machine.flash.completed == 0
        assert machine.read(TARGET, 2) == b'\xff\xff'
        assert firmware.read_bytes() == raw
    finally:
        state_adapter.dispose(clone)


def test_external_machine_previous_nor_completion_policy_archive_rejects_before_construct(
        firmware, tmp_path, monkeypatch):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path / 'source',
                          profile=OT715Profile(nor_deadline_clock=True))
    assert state_adapter.configuration(machine)['nor_completion_clock'] == 'board-time'
    archive = tmp_path / 'previous-nor-clock.ppst'
    current_configuration = state_adapter.configuration
    def previous_configuration(phone):
        value = current_configuration(phone)
        value.pop('nor_completion_clock')
        return value
    with monkeypatch.context() as previous:
        previous.setattr(state_adapter, 'configuration', previous_configuration)
        save_state(machine, archive)
    original = (machine.time, bytes(machine.flash.data), machine.irq.pending)
    def must_not_construct(_):
        pytest.fail('An older status-read completion policy must reject before construction')
    monkeypatch.setattr(state_adapter, 'construct', must_not_construct)
    with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
        load_state(machine, archive)
    assert (machine.time, bytes(machine.flash.data), machine.irq.pending) == original


def test_external_machine_loaded_status_read_completion_policy_is_rejected(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(nor_deadline_clock=True))
    machine.flash.busy_reads = 4
    with pytest.raises(ValueError, match='NOR.*board-time'):
        state_adapter.after_load(machine)


def test_external_default_retains_bounded_reads_and_no_cooperative_nor_wait(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path)
    try:
        assert machine.profile.nor_deadline_clock is False and machine.flash.busy_reads == 4
        assert state_adapter.configuration(machine)['nor_completion_clock'] == 'status-polls-or-board-time'
        assert _call_original_programmer(machine) == 0x80
        assert machine.flash.completed == 1 and machine.flash.time == 0
        assert machine.nor_poll_wait.cooperative_yields == 0 and not machine.nor_poll_wait.cooperative
    finally:
        state_adapter.dispose(machine)


def test_external_default_archive_retains_remaining_status_budget(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path / 'source')
    clone = None
    try:
        for offset, value in ((0xaaa, 0xaa), (0x554, 0x55), (0xaaa, 0xa0)):
            machine.flash.write((TARGET & ~0xfff) + offset, 2, value)
        machine.flash.write(TARGET, 2, 0xff7f)
        machine.flash.read(TARGET, 2)
        assert machine.flash.pending.reads_remaining == 3 and machine.flash.time == 0
        archive = tmp_path / 'default-nor-poll-budget.ppst'
        save_state(machine, archive)
        clone = load_state(machine, archive)
        assert clone.profile.nor_deadline_clock is False and clone.flash.busy_reads == 4
        assert clone.flash.pending.reads_remaining == 3 and clone.flash.pending.ready_at == 2
        for _ in range(3):
            clone.flash.read(TARGET, 2)
        assert clone.flash.pending.reads_remaining == 0 and clone.flash.completed == 0
        clone.flash.read(TARGET, 2)
        assert clone.flash.completed == 1 and clone.flash.time == 0
        assert clone.read(TARGET, 2) == b'\x7f\xff'
        assert machine.flash.pending.reads_remaining == 3 and machine.flash.completed == 0
    finally:
        if clone is not None:
            state_adapter.dispose(clone)
        state_adapter.dispose(machine)


@pytest.mark.parametrize('source_deadline', [False, True])
def test_external_nor_policy_archive_rejects_opposite_profile_before_construct(
        firmware, tmp_path, monkeypatch, source_deadline):
    source = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path / 'source',
                         profile=OT715Profile(nor_deadline_clock=source_deadline))
    target = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path / 'target',
                         profile=OT715Profile(nor_deadline_clock=not source_deadline))
    try:
        archive = tmp_path / 'opposite-nor-clock.ppst'
        save_state(source, archive)
        original = (target.time, bytes(target.flash.data), target.irq.pending)
        def must_not_construct(_):
            pytest.fail('Opposite NOR policies must reject before construction')
        monkeypatch.setattr(state_adapter, 'construct', must_not_construct)
        with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
            load_state(target, archive)
        assert (target.time, bytes(target.flash.data), target.irq.pending) == original
    finally:
        state_adapter.dispose(source)
        state_adapter.dispose(target)


@pytest.mark.parametrize('deadline,mutation', [(False, 'device'), (False, 'operation'),
                                             (True, 'device'), (True, 'operation')])
def test_external_loaded_nor_policy_rejects_device_and_operation_mismatch(
        firmware, tmp_path, deadline, mutation):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(nor_deadline_clock=deadline))
    try:
        for offset, value in ((0xaaa, 0xaa), (0x554, 0x55), (0xaaa, 0xa0)):
            machine.flash.write((TARGET & ~0xfff) + offset, 2, value)
        machine.flash.write(TARGET, 2, 0xff7f)
        if mutation == 'device':
            machine.flash.busy_reads = 4 if deadline else None
        else:
            machine.flash.pending.reads_remaining = 4 if deadline else None
        with pytest.raises(ValueError, match='Saved OT715 NOR'):
            state_adapter.after_load(machine)
    finally:
        state_adapter.dispose(machine)
