"""Complete OT208 archives from real reset execution, never diagnostic imports.

The short native continuation covers reset/remap. Full warm NoSIM/application
acceptance uses a separately generated coherent archive, not JSON/RAM fixtures.
"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import zipfile
from dataclasses import replace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from phoneemu import savestates


@pytest.fixture(scope='module')
def firmware():
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:
        pytest.skip('external OT208_UNLOCKED_FIRMWARE is not configured')
    return Path(value)


def machine(firmware):
    return OT208Machine(firmware, load_profile('profiles/ot208-unlocked.toml'))


def fingerprint(m):
    return dict(cpu=savestates.export_context(m.cpu.save(), m.cpu),
        memory=[(region.snapshot(), hashlib.sha256(m.diagnostic_memory_read(region.base, region.size)).hexdigest())
                for region in m.memory.descriptors],
        clock=m.instruction_clock(), device=m.device_clock(), config=deepcopy(m.board.config),
        meter=m.instruction_meter.meter_snapshot() if m.instruction_meter is not None else None,
        nor=hashlib.sha256(m.flash_bus.baseline).hexdigest(),
        irq=deepcopy(vars(m.interrupts)),
        timing={key: deepcopy(value) for key, value in vars(m.timers).items() if not callable(value)})


def rewrite(source, target, change):
    with zipfile.ZipFile(source) as archive:
        items = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(items['manifest.json'])
    change(manifest)
    items['manifest.json'] = json.dumps(manifest).encode()
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, value in items.items(): archive.writestr(name, value)


def object_node(manifest, name):
    return next(node for node in manifest['graph']['nodes'] if node.get('cls') == 'ot208.' + name)


def test_reset_state_roundtrip_uses_new_cpu_and_exact_banked_state(firmware, tmp_path):
    original = machine(firmware)
    saved = fingerprint(original)
    manifest = savestates.save_state(original, tmp_path / 'reset.ppst')
    restored = savestates.load_state(original, tmp_path / 'reset.ppst')
    assert restored is not original and restored.uc is not original.uc
    assert fingerprint(original) == fingerprint(restored) == saved
    assert manifest['identity']['machine'] == 'alcatel-ot208'
    assert manifest['identity']['adapter_version'] == 1
    assert sum(blob['bytes'] for blob in manifest['blobs'].values()) < 12 * 1024 * 1024
    assert not any('_image' in node.get('attrs', {}) for node in manifest['graph']['nodes'])


@pytest.mark.parametrize('admissions', [100000, 8000000])
def test_real_remap_and_identical_native_continuation(firmware, tmp_path, admissions):
    original = machine(firmware)
    while original.instruction_clock() < admissions:
        assert original.run(1, quantum=min(100000, admissions - original.instruction_clock())) == 'budget_exhausted'
    assert original.board.remap_state == 3 and original.instruction_clock() == admissions
    savestates.save_state(original, tmp_path / 'remapped.ppst')
    restored = savestates.load_state(original, tmp_path / 'remapped.ppst')
    assert fingerprint(original) == fingerprint(restored)
    for count in (1, 37, 5000, 10000):
        assert original.run(1, quantum=count) == restored.run(1, quantum=count) == 'budget_exhausted'
        assert fingerprint(original) == fingerprint(restored)
    assert restored.board.config is restored.board.afe.backing is restored.board.power_gates.backing
    assert restored.board.config is restored.analog_audio_power_request.backing
    assert restored.flash_bus.machine is restored and restored.flash_bus.flash is restored.flash
    assert restored.dsp_runtime_request._mode_callbacks[0].__self__ is restored.board.dsp_configuration


def test_configuration_fields_named_config_and_host_callbacks_survive(firmware, tmp_path):
    original = machine(firmware)
    # Explicit isolated model writes exercise shared graph coverage, not boot
    # acceptance or recovered hardware values.
    original.keypad.write(0x80110010, 2, 0x200)
    original.external_interrupts.config[next(iter(original.external_interrupts.config))] = 3
    channel = original.uarts.channels[0]
    channel.config[next(iter(channel.config))] = 7
    savestates.save_state(original, tmp_path / 'config.ppst')
    restored = savestates.load_state(original, tmp_path / 'config.ppst')
    assert restored.keypad.config == 0x200
    assert restored.external_interrupts.config == original.external_interrupts.config
    assert restored.uarts.channels[0].config == channel.config
    assert restored.keypad.on_change.__self__ is restored
    assert restored.timers.clock.__self__ is restored
    assert restored.display.memory_read.__self__ is restored


@pytest.mark.parametrize('kind', ['trap', 'device', 'opaque', 'gate', 'cpu', 'flash-overlay'])
def test_unsafe_boundaries_refuse_before_writing_a_state(firmware, tmp_path, kind):
    m = machine(firmware)
    if kind == 'trap': m.pending = ('trap', 'isolated diagnostic boundary')
    elif kind == 'device': m.device_transaction = (m.board, 0x80020000, 0x80020004)
    elif kind == 'opaque': m._active_opaque_control = m.opaque_audio_control
    elif kind == 'gate': m.deadline_gate.arm()
    elif kind == 'cpu': m.cpu._pending_exception = ('isolated incomplete compatibility transaction',)
    else: m.flash_bus.queue(m.profile.image_base, 2)
    before = fingerprint(m)
    with pytest.raises(ValueError, match='OT208 state'):
        savestates.save_state(m, tmp_path / 'refused.ppst')
    assert not (tmp_path / 'refused.ppst').exists()
    assert fingerprint(m) == before


def test_ordinary_host_stop_is_preserved_without_executing_firmware(firmware, tmp_path):
    m = machine(firmware)
    m.pending = ('stop', 'read-only-native-ready')
    savestates.save_state(m, tmp_path / 'ready.ppst')
    restored = savestates.load_state(m, tmp_path / 'ready.ppst')
    assert restored.pending == m.pending and fingerprint(restored) == fingerprint(m)


@pytest.mark.parametrize('cls, field', [
    ('machine.OT208Machine', '_state_bindings'),
    ('machine.OT208Board', 'config'),
    ('virtual_keytone_start.VirtualKeytoneStart', '_reply'),
    ('virtual_wt_stop_service.VirtualWTStopService', '_inputs'),
    ('virtual_initial_playback_ack.VirtualInitialPlaybackAck', '_issued'),
    ('dsp_runtime_request.DSPRuntimeRequestCapture', '_requests'),
    ('virtual_receive_job_underflow.VirtualReceiveJobUnderflowInputs', '_words'),
])
def test_missing_histories_are_rejected_without_touching_active_guest(firmware, tmp_path, cls, field):
    m = machine(firmware)
    path, bad = tmp_path / 'good.ppst', tmp_path / 'bad.ppst'
    savestates.save_state(m, path)
    rewrite(path, bad, lambda data: object_node(data, cls)['attrs'].pop(field))
    before = fingerprint(m)
    with pytest.raises(ValueError, match='Incomplete OT208 state fields'):
        savestates.load_state(m, bad)
    assert fingerprint(m) == before


@pytest.mark.parametrize('change', [
    lambda data: data['identity'].update(firmware_sha256='0' * 64),
    lambda data: data['identity'].update(configuration_sha256='0' * 64),
    lambda data: data['identity'].update(adapter_version=999),
    lambda data: object_node(data, 'machine.OT208Machine')['attrs'].update(_sleep_elapsed_ticks=-1),
    lambda data: object_node(data, 'keypad.Keypad')['attrs'].update(config=0x10000),
    lambda data: object_node(data, 'timers.GPTTimers')['attrs'].update(last_clock=1),
    lambda data: object_node(data, 'machine.OT208Board')['attrs'].update(remap_state=4),
    lambda data: object_node(data, 'virtual_keytone_start.VirtualKeytoneStart')['attrs'].update(enabled=False),
    lambda data: object_node(data, 'virtual_keytone_start.VirtualKeytoneStart')['attrs'].update(_reply=True),
    lambda data: object_node(data, 'virtual_receive_job_underflow.VirtualReceiveJobUnderflowInputs')['attrs'].update(_words=1),
    lambda data: object_node(data, 'virtual_wt_stop_service.VirtualWTStopService')['attrs'].update(_event=8),
])
def test_wrong_identity_or_incoherent_data_is_atomic(firmware, tmp_path, change):
    m = machine(firmware)
    path, bad = tmp_path / 'good.ppst', tmp_path / 'bad.ppst'
    savestates.save_state(m, path)
    rewrite(path, bad, change)
    before = fingerprint(m)
    with pytest.raises(ValueError): savestates.load_state(m, bad)
    assert fingerprint(m) == before


def test_archive_target_cannot_alias_the_external_input(firmware):
    m = machine(firmware)
    with pytest.raises(ValueError, match='protected firmware'):
        savestates.save_state(m, firmware)


def test_five_slots_reuse_shared_external_archive_paths(firmware, tmp_path):
    m = machine(firmware)
    store = savestates.SlotStore(m, tmp_path)
    assert store.path == tmp_path / 'alcatel-ot208' / m.firmware.sha256 / 'slot1.ppst'
    assert [store.cycle_slot() for _ in range(5)] == [2, 3, 4, 5, 1]
    store.save()
    assert store.load() is store.machine and store.machine is not m


def test_rejected_record_restore_cannot_mutate_live_module_constants(firmware, tmp_path):
    from ot208.opaque_dsp_debug_cache import A4_READ, COMMAND_READ
    m = machine(firmware)
    before = deepcopy((A4_READ, COMMAND_READ, m.opaque_dsp_debug_cache._sites))
    path, bad = tmp_path / 'good.ppst', tmp_path / 'bad.ppst'
    savestates.save_state(m, path)
    rewrite(path, bad, lambda data: object_node(data, 'opaque_dsp_debug_cache._DebugRead')['attrs'].update(name='corrupt'))
    with pytest.raises(ValueError, match='restored device policy'):
        savestates.load_state(m, bad)
    assert (A4_READ, COMMAND_READ, m.opaque_dsp_debug_cache._sites) == before


@pytest.mark.parametrize('change', [
    lambda frame: replace(frame, width=127),
    lambda frame: replace(frame, raw=frame.raw[:-2]),
    lambda frame: replace(frame, rgb=frame.rgb[:-3]),
    lambda frame: replace(frame, metadata={**frame.metadata, 'frame': 2}),
    lambda frame: replace(frame, metadata={**frame.metadata, 'canvas_sha256': '0' * 64}),
    lambda frame: replace(frame, rgb=b'\xFF' * len(frame.rgb), metadata={**frame.metadata,
        'rgb_sha256': hashlib.sha256(b'\xFF' * len(frame.rgb)).hexdigest()}),
])
def test_saved_canvas_validator_refuses_incoherent_pixels_or_geometry(change):
    from ot208.display import LCDFrame
    from ot208.state import validate_frame
    # Synthetic pixel-only fixture; no physical/native GUI acceptance claim.
    raw, rgb = bytes(128 * 128 * 2), bytes(128 * 128 * 3)
    frame = LCDFrame(raw, rgb, 128, 128, dict(frame=1,
        canvas_sha256=hashlib.sha256(raw).hexdigest(), rgb_sha256=hashlib.sha256(rgb).hexdigest()))
    validate_frame(frame, 128, 128, 1)
    with pytest.raises(ValueError, match='LCD canvas'):
        validate_frame(change(frame), 128, 128, 1)


def test_archive_inspects_unknown_bytes_without_making_them_functional(firmware, tmp_path):
    from ot208 import opaque_dsp_word as opaque
    from phoneemu.errors import Trap
    from phoneemu.machine import CoreMachine
    from unicorn.arm_const import UC_ARM_REG_CPSR
    m = machine(firmware)
    assert m.run(1, quantum=100000) == 'budget_exhausted'
    guard = m.opaque_dsp_word
    # Isolated already-issued guard fixture, as in the independent integration
    # suite: tests archive/uncertainty transport, not native boot admission.
    guard._issued, guard._stored, guard._unknown_mask = True, True, 3
    guard._last_pc = opaque.FOLLOWING_PCS[-1]
    before = guard.snapshot()
    with pytest.raises(Trap, match='functional device/model read'):
        m.read(opaque.UNKNOWN_START, 2)
    path = tmp_path / 'unknown.ppst'
    savestates.save_state(m, path)
    restored = savestates.load_state(m, path)
    assert restored.opaque_dsp_word.snapshot() == guard.snapshot() == before
    assert restored.diagnostic_memory_read(opaque.UNKNOWN_START, 2) == m.diagnostic_memory_read(opaque.UNKNOWN_START, 2)
    with pytest.raises(Trap, match='functional device/model read'):
        restored.read(opaque.UNKNOWN_START, 2)
    # Execute the actual immutable Thumb LDRH at the native read site with an
    # explicitly synthetic source register pointing into the guarded RAM.
    # No firmware byte or guest callback is patched/invoked by this test.
    restored.cpu.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    restored.cpu.set_reg(15, opaque.READ_PC | 1)
    restored.cpu.set_reg(0, opaque.UNKNOWN_START)
    with pytest.raises(Trap, match='guest RAM read would consume'):
        CoreMachine.run(restored, 1, quantum=1)
    assert restored.opaque_dsp_word.unknown_byte_mask == 3


@pytest.mark.parametrize('address,size', [(0x80020000, 4), (0, 1), (0, 0), (-1, 4), (False, 4)])
def test_archive_memory_inspection_does_not_open_mmio_or_partial_regions(firmware, address, size):
    from ot208.state import read_memory_for_archive
    m = machine(firmware)
    with pytest.raises(ValueError, match='complete ordinary region'):
        read_memory_for_archive(m, address, size)
