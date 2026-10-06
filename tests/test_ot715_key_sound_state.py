"""Synthetic170C changes absolute resource pointers; older OT states reject."""
from hashlib import sha256

import pytest

from ot715 import state
from phoneemu.savestates import export_context, load_state, save_state
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401


@pytest.mark.parametrize('previous_version', [1, 2])
def test_previous_ot_resource_layout_rejects_before_constructing_or_mutating_phone(
        guarded, tmp_path, monkeypatch, previous_version):
    machine, _ = guarded
    assert state.VERSION == 3
    path = tmp_path / 'older-resource-layout.ppst'
    # Isolate the preceding archive identity. Private historical images and
    # saved state are not test inputs and no address translation is attempted.
    with monkeypatch.context() as older:
        older.setattr(state, 'VERSION', previous_version)
        save_state(machine, path)
    before = (export_context(machine.cpu.save(), machine.cpu), machine.time,
              sha256(machine.read(0x03000000, 0x200000)).hexdigest(),
              sha256(machine.flash.data).hexdigest(),
              machine.host_audio, machine.host_audio.snapshot())
    def must_not_construct(_):
        pytest.fail('An incompatible OT resource layout must reject before construction')
    monkeypatch.setattr(state, 'construct', must_not_construct)
    with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
        load_state(machine, path)
    assert before == (export_context(machine.cpu.save(), machine.cpu), machine.time,
                      sha256(machine.read(0x03000000, 0x200000)).hexdigest(),
                      sha256(machine.flash.data).hexdigest(),
                      machine.host_audio, machine.host_audio.snapshot())


def test_key_resource_layout_version_is_device_local():
    from w5200 import state as lg_state
    assert state.VERSION == 3
    assert lg_state.VERSION == 1


def test_default_elapsed_work_pacing_has_separate_archive_identity_from_legacy_and_roundtrips(guarded, tmp_path):
    machine, _ = guarded
    default = state.configuration(machine)
    assert machine.elapsed_work_pacing is True
    assert default['elapsed_work_pacing'] is True
    path = tmp_path / 'default-elapsed-work.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        assert clone.elapsed_work_pacing is True
        assert state.configuration(clone) == default
    finally:
        state.dispose(clone)
    machine.elapsed_work_pacing = False
    legacy = state.configuration(machine)
    assert legacy == {key: value for key, value in default.items()
                      if key != 'elapsed_work_pacing'}
    with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
        load_state(machine, path)
    legacy_path = tmp_path / 'legacy-elapsed-work.ppst'
    save_state(machine, legacy_path)
    clone = load_state(machine, legacy_path)
    try:
        assert clone.elapsed_work_pacing is False
        assert state.configuration(clone) == legacy
    finally:
        state.dispose(clone)
    machine.elapsed_work_pacing = True
    with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
        load_state(machine, legacy_path)


@pytest.mark.parametrize('enabled', [False, True])
def test_elapsed_policy_fractional_cpu_accounting_and_unspent_host_debt_roundtrip(guarded, tmp_path, enabled):
    from dataclasses import replace
    from ot715.clock import VirtualClock

    machine, _ = guarded
    machine.elapsed_work_pacing = enabled
    machine.profile = replace(machine.profile, cpu_slice_divisor=3, cpu_work_scale='4/3')
    machine.virtual_clock = VirtualClock(work_scale='4/3', slice_divisor=3)
    assert machine.virtual_clock.next_budget(1000, 0x10) == 2666
    assert machine.virtual_clock.advance_slice(1) == 0
    machine._board_tick_debt = 137
    before = machine.virtual_clock.snapshot()
    assert before['work_remainder'] == 6 and before['phase_remainder'] == 1
    path = tmp_path / 'fractional-work.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        assert clone.elapsed_work_pacing is enabled
        assert clone.virtual_clock.snapshot() == before
        assert clone._board_tick_debt == 137
        assert clone.virtual_clock.next_budget(1000, 0x10) == machine.virtual_clock.next_budget(1000, 0x10)
        assert clone.virtual_clock.advance_slice(2) == machine.virtual_clock.advance_slice(2) == 1
        assert clone.virtual_clock.snapshot() == machine.virtual_clock.snapshot()
    finally:
        state.dispose(clone)


@pytest.mark.parametrize('value', [0, 1, None, 'true'])
def test_saved_elapsed_work_pacing_requires_a_boolean(guarded, value):
    machine, _ = guarded
    machine.elapsed_work_pacing = value
    with pytest.raises(ValueError, match='must be boolean'):
        state.configuration(machine)
    with pytest.raises(ValueError, match='must be boolean'):
        state.after_load(machine)


def test_compact_and_cached_mmio_history_roundtrips_with_original_context(guarded, tmp_path):
    machine, _ = guarded
    bus = machine.devices
    machine.cpu.branch(0x03C04C2B)
    bus.write(0x0600FE00, 2, 0x1234)  # Explicit harmless unknown-write shadow.
    assert bus.read(0x0600FE00, 2) == 0x1234
    cached = bus.last_access
    bus.record_cached(cached | {'repeat': 17})
    before = bus.snapshot()
    assert isinstance(bus._recent[0], tuple) and isinstance(bus._recent[-1], dict)
    path = tmp_path / 'bounded-mmio-history.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        assert clone.devices.snapshot() == before
        assert clone.devices.last_access['pc'] == 0x03C04C2A
        assert clone.devices.last_access['state'] == 'Thumb'
        assert clone.devices.last_access['width'] == 2
        assert clone.devices.last_access['repeat'] == 17
    finally:
        state.dispose(clone)


@pytest.mark.parametrize('value', [0, 1, None, 'true'])
def test_saved_native_irq_gate_requires_boolean_selection(guarded, value):
    machine, _ = guarded
    machine.native_irq_gate = value
    with pytest.raises(ValueError, match='native IRQ gate selection must be boolean'):
        state.configuration(machine)
    with pytest.raises(ValueError, match='native IRQ gate selection must be boolean'):
        state.after_load(machine)


@pytest.mark.parametrize('value', [0, 1, None, 'true'])
def test_saved_native_poll_cache_policy_requires_boolean_selection(guarded, value):
    machine, _ = guarded
    machine.native_poll_cache_enabled = value
    with pytest.raises(ValueError, match='native poll cache selection must be boolean'):
        state.configuration(machine)
    with pytest.raises(ValueError, match='native poll cache selection must be boolean'):
        state.after_load(machine)


@pytest.fixture
def native_gate(firmware, tmp_path):
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile
    machine = OT715Machine(firmware, output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False), nvram=tmp_path / 'phone.nv',
        fresh_nvram=True, audio_config={'playback': False})
    try:
        if not machine.irq_gate_reads.enabled:
            pytest.skip('Native counted MMIO helper unavailable')
        yield machine
    finally:
        state.dispose(machine)


@pytest.mark.parametrize('saved_enabled', [False, True])
def test_saved_host_policy_overrides_live_toggle_and_preserves_nonzero_depth(
        native_gate, tmp_path, saved_enabled):
    machine = native_gate
    assert machine.native_irq_gate is True
    assert machine.native_poll_cache_enabled is True
    machine.irq.gate_depth = 9
    machine.irq.raise_irq(3)
    machine.irq.mask &= ~(1 << 3)
    machine.configure_host({'native_poll_cache': saved_enabled})
    assert machine.irq_gate_reads.enabled is saved_enabled
    assert machine.poll_reads.enabled is saved_enabled
    identity = state.configuration(machine)
    assert 'native_poll_cache_enabled' not in identity  # Host toggle, same guest model.
    before = machine.devices.snapshot(), machine.irq.snapshot()
    path = tmp_path / 'host-policy.ppst'
    save_state(machine, path)
    machine.configure_host({'native_poll_cache': not saved_enabled})
    assert state.configuration(machine) == identity
    clone = load_state(machine, path)
    try:
        assert clone.native_poll_cache_enabled is saved_enabled
        assert clone.irq_gate_reads.enabled is saved_enabled
        assert clone.poll_reads.enabled is saved_enabled
        assert clone.irq.gate_depth == clone.irq.__dict__['gate_depth'] == 9
        assert clone.irq._gate_counter is (
            clone.irq_gate_reads.cache.counter if saved_enabled else None)
        assert (clone.devices.snapshot(), clone.irq.snapshot()) == before
        clone.cpu.branch(0x344)
        clone._run_cpu(2)
        assert clone.cpu.reg(0) == clone.irq.gate_depth == 10
        assert clone.time == 0 and not clone.irq.irq_asserted
        # Restored disabled state can enable later without reseeding from zero.
        clone.configure_host({'native_poll_cache': not saved_enabled})
        assert clone.irq.gate_depth == 10
        clone.cpu.branch(0x344)
        clone._run_cpu(2)
        assert clone.cpu.reg(0) == clone.irq.gate_depth == 11
    finally:
        state.dispose(clone)


def test_explicit_slow_backend_selection_is_part_of_identity_and_roundtrips(firmware, tmp_path):
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile
    machine = OT715Machine(firmware, native_irq_gate=False, output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False), nvram=tmp_path / 'slow.nv',
        fresh_nvram=True, audio_config={'playback': False})
    try:
        assert machine.irq_gate_reads is None
        assert state.configuration(machine)['native_irq_gate'] is False
        machine.irq.gate_depth = 4
        path = tmp_path / 'explicit-slow.ppst'
        save_state(machine, path)
        clone = load_state(machine, path)
        try:
            assert clone.native_irq_gate is False and clone.irq_gate_reads is None
            assert clone.irq.gate_depth == 4
        finally:
            state.dispose(clone)
        machine.native_irq_gate = True
        with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
            load_state(machine, path)
    finally:
        state.dispose(machine)


@pytest.mark.parametrize('field, value, error', [
    ('native_poll_cache_enabled', 1, 'Saved OT715 native poll cache selection must be boolean'),
    ('native_irq_gate', False, 'Saved OT715 native IRQ gate selection differs from its constructed backend'),
])
def test_invalid_archived_host_policy_rejects_without_changing_live_phone(
        native_gate, tmp_path, field, value, error):
    import json
    import zipfile
    machine = native_gate
    machine.irq.gate_depth = 5
    path = tmp_path / 'invalid-host-policy.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        entries = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(entries['manifest.json'])
    root = manifest['graph']['root']['ref']
    manifest['graph']['nodes'][root]['attrs'][field] = value
    entries['manifest.json'] = json.dumps(manifest).encode('utf8')
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    before = (export_context(machine.cpu.save(), machine.cpu), machine.time,
              machine.devices.snapshot(), machine.irq.snapshot())
    with pytest.raises(ValueError, match=error):
        load_state(machine, path)
    assert machine.native_poll_cache_enabled is True
    assert machine.irq_gate_reads.enabled and machine.irq._gate_counter is not None
    assert before == (export_context(machine.cpu.save(), machine.cpu), machine.time,
                      machine.devices.snapshot(), machine.irq.snapshot())


def test_native_gate_capture_drains_real_fast_reads_and_rebinds_saved_depth(native_gate, tmp_path):
    import json
    import zipfile
    machine = native_gate
    adapter = machine.irq_gate_reads
    assert machine._input_trace is None and not machine.devices.trace_mmio
    assert state.configuration(machine)['native_irq_gate'] is True
    machine.irq.raise_irq(3)
    machine.irq.mask &= ~(1 << 3)
    machine.irq_boundary.running = True
    adapter.begin_slice()
    try:
        # Execute the original low344 LDR/literal and low348 LDRH twice.
        # First ordinary transaction proves the context; second is native.
        for _ in range(2):
            machine.cpu.branch(0x344)
            machine.cpu.run(2)
        assert machine.cpu.reg(0) == adapter.cache.counter.value == 2
        assert adapter.cache.pending_reads == 1
        assert machine.irq.__dict__['gate_depth'] == 1  # Pending scalar has not drained.
        machine.irq_boundary.running = False
        path = tmp_path / 'pending-native-gate.ppst'
        save_state(machine, path)
        assert adapter.cache.pending_reads == 0
        assert machine.irq.__dict__['gate_depth'] == 2
        before = machine.devices.snapshot()
        with zipfile.ZipFile(path) as archive:
            nodes = json.loads(archive.read('manifest.json'))['graph']['nodes']
        forbidden = {'irq_gate_reads', '_gate_reads', '_gate_counter', '_input_trace'}
        assert all(not forbidden.intersection(node.get('attrs', {})) for node in nodes)
        clone = load_state(machine, path)
        try:
            assert clone._input_trace is None and not clone.devices.trace_mmio
            assert clone.irq_gate_reads.enabled
            assert clone.irq_gate_reads.cache is not adapter.cache
            assert clone.irq._gate_counter is clone.irq_gate_reads.cache.counter
            assert clone.irq.gate_depth == clone.irq.__dict__['gate_depth'] == 2
            assert clone.irq.pending == machine.irq.pending == 1 << 3
            assert clone.irq.mask == machine.irq.mask
            assert clone.devices.snapshot() == before
            clone.cpu.branch(0x344)
            clone._run_cpu(2)
            assert clone.cpu.reg(0) == clone.irq.gate_depth == 3
            assert clone.time == machine.time == 0  # Counter reads advance no time.
            assert not clone.irq.irq_asserted  # Restored nesting still gates pending IRQ.
        finally:
            state.dispose(clone)
        machine.native_irq_gate = False
        with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
            load_state(machine, path)
    finally:
        machine.irq_boundary.running = False
        adapter.end_slice()


@pytest.mark.parametrize('trace_kind', ['all', 'callable'])
def test_explicit_full_trace_restores_its_binding_without_enabling_native_gate(firmware, tmp_path, trace_kind):
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile
    from phoneemu.trace import Trace
    trace = Trace(tmp_path / 'trace') if trace_kind == 'all' else (lambda *a, **k: None)
    machine = OT715Machine(firmware, trace=trace, native_irq_gate=True, output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False), nvram=tmp_path / 'phone.nv',
        fresh_nvram=True, audio_config={'playback': False})
    try:
        assert machine.devices.trace_mmio and not machine.irq_gate_reads.enabled
        machine.irq.gate_depth = 7
        path = tmp_path / 'traced-gate.ppst'
        save_state(machine, path)
        clone = load_state(machine, path)
        try:
            assert clone._input_trace is trace and clone.trace is trace
            assert clone.devices.trace_mmio and not clone.irq_gate_reads.enabled
            assert clone.irq.gate_depth == 7
            assert clone.irq._gate_counter is None
        finally:
            state.dispose(clone)
    finally:
        state.dispose(machine)
        if isinstance(trace, Trace): trace.close()


@pytest.mark.parametrize('current_trace', [False, True])
def test_loading_state_keeps_current_host_trace_and_position_support(
        firmware, tmp_path, current_trace):
    import json
    import zipfile
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile
    events = []
    def trace(category, event, **fields):
        events.append((category, event, fields))
    options = dict(profile=OT715Profile(auto_power_on=False), fresh_nvram=True,
                   audio_config={'playback': False})
    saved = OT715Machine(firmware, trace=None if current_trace else trace,
                        output_dir=tmp_path / 'saved', **options)
    live = clone = None
    try:
        saved.irq.gate_depth = 9
        path = tmp_path / 'early-version2-host-policy.ppst'
        save_state(saved, path)
        with zipfile.ZipFile(path) as archive:
            entries = {name: archive.read(name) for name in archive.namelist()}
        manifest = json.loads(entries['manifest.json'])
        bus = next(node for node in manifest['graph']['nodes']
                   if node.get('cls') == 'ot715.devices.Devices')
        assert 'trace_mmio' not in bus['attrs'] and '_position_supported' not in bus['attrs']
        live = OT715Machine(firmware, trace=trace if current_trace else None,
                            output_dir=tmp_path / 'live', **options)
        clone = load_state(live, path)
        assert state.VERSION == 3
        assert clone._input_trace is live._input_trace
        assert clone.devices.trace_mmio is current_trace
        assert clone.devices._position_supported is True
        assert clone.irq.gate_depth == 9
        assert clone.irq_gate_reads.supported is live.irq_gate_reads.supported
        if current_trace:
            assert not clone.irq_gate_reads.enabled
        events.clear()
        assert clone.device_read(clone.devices, 0x060028C4, 2) == 9
        assert bool([event for event in events if event[0] == 'mmio']) is current_trace
        assert clone.devices.last_access['pc'] == clone.cpu.reg(15)
    finally:
        for machine in (clone, live, saved):
            if machine is not None:
                state.dispose(machine)


@pytest.mark.parametrize('field', ['trace_mmio', '_position_supported'])
def test_early_development_archive_host_bus_fields_reject_atomically(native_gate, tmp_path, field):
    import json
    import zipfile
    machine = native_gate
    path = tmp_path / 'development-host-field.ppst'
    machine.irq.gate_depth = 5
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        entries = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(entries['manifest.json'])
    bus = next(node for node in manifest['graph']['nodes']
               if node.get('cls') == 'ot715.devices.Devices')
    # These host fields were present only in unreleased development captures.
    # Retain the graph's strict host-resource rejection, without a new version
    # or a migration exception to the published version1 incompatibility.
    bus['attrs'][field] = False
    entries['manifest.json'] = json.dumps(manifest).encode('utf8')
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    before = (export_context(machine.cpu.save(), machine.cpu), machine.time,
              machine.devices.snapshot(), machine.irq.snapshot())
    with pytest.raises(ValueError, match='Archive attempts to restore a host resource'):
        load_state(machine, path)
    assert before == (export_context(machine.cpu.save(), machine.cpu), machine.time,
                      machine.devices.snapshot(), machine.irq.snapshot())
    assert machine._input_trace is None and not machine.devices.trace_mmio
    assert machine.devices._position_supported and machine.irq_gate_reads.enabled
