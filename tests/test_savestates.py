"""Resumable guest state, banked exceptions, safe slots and external images."""
from collections import Counter, deque
from dataclasses import dataclass
from hashlib import sha256
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_SPSR, UC_ARM_REG_CP_REG
from phoneemu.cpu import UnicornCPU
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu import savestates as states


@dataclass
class CallableModelFixture:
    history: list

    def __call__(self, value):
        self.history.append(value)
        return value


@dataclass
class IdentityRecordFixture:
    value: str
    owner: object = None


@pytest.mark.parametrize('thumb', [False, True])
def test_json_arm_context_preserves_all_banks_and_real_exception_return(thumb):
    original = UnicornCPU(native_hooks='python')
    original.uc.mem_map(0, 0x4000)
    for mode in states.MODES:
        original.uc.reg_write(UC_ARM_REG_CPSR, mode)
        original.set_reg(13, 0x2000 + mode * 8)
        original.set_reg(14, 0x1000 + mode * 4)
        if mode not in (0x10, 0x1f): original.uc.reg_write(UC_ARM_REG_SPSR, 0x13 | mode << 16)
        if mode == 0x11: original.set_reg(8, 0xf1f1)
    original.uc.reg_write(UC_ARM_REG_CPSR, 0xa0000013 | (32 if thumb else 0))
    original.set_reg(8, 0x1234)
    original.branch(0x1000 | thumb)
    original.set_reg(0, 7)
    data = json.loads(json.dumps(states.export_context(original.save())))
    clone = UnicornCPU(native_hooks='python')
    clone.uc.mem_map(0, 0x4000)
    clone.restore(states.import_context(clone, data))
    assert states.export_context(clone.save()) == data
    assert clone.take_exception('irq')
    clone.uc.mem_write(0x18, (0xe25ef004).to_bytes(4, 'little'))  # SUBS pc,lr,#4
    clone.run(1)
    assert clone.snapshot() == original.snapshot()
    assert original.take_exception('irq')
    original.uc.mem_write(0x18, (0xe25ef004).to_bytes(4, 'little'))
    original.run(1)
    assert states.export_context(clone.save()) == states.export_context(original.save())


@pytest.mark.parametrize('model', ['TI925T', 'ARM926'])
def test_context_preserves_backend_system_registers(model):
    original = UnicornCPU(model, native_hooks='python')
    original.uc.reg_write(UC_ARM_REG_CP_REG, (*states.CP15['contextidr'], 0x12345678))
    snapshot = states.export_context(original.save(), original)
    clone = UnicornCPU(model, native_hooks='python')
    clone.restore(states.import_context(clone, snapshot))
    assert states.export_context(clone.save(), clone) == snapshot


def _toy(tmp_path):
    machine = CoreMachine(native_hooks='python')
    machine.memory.map_shared(MemoryRegion(0x1000, 0x1000, 'code and RAM', 'rwx'))
    machine.memory.map_alias(MemoryRegion(0x3000, 0x1000, 'alias', 'rwx'), 0x1000)
    machine.write(0x1000, bytes.fromhex('010080e2fdffffea'))  # ADD r0,r0,#1; B loop
    machine.cpu.branch(0x1000)
    machine.firmware = SimpleNamespace(sha256=sha256(b'toy').hexdigest(), path=tmp_path/'firmware.bif')
    machine.flash = SimpleNamespace(path=tmp_path/'data.nv', data=bytearray(b'nor'), pending={'ticks': 2})
    machine.queue = deque([{'pending': 1}])
    machine.reference = machine.queue[0]
    return machine


@pytest.fixture
def toy_adapter(monkeypatch, tmp_path):
    adapter = SimpleNamespace(MODEL='test-model', VERSION=1,
        CLASSES=('phoneemu.machine.CoreMachine', 'types.SimpleNamespace'), EXCLUDED={},
        before_save=lambda machine: None, configuration=lambda machine: {'quantum': 8},
        construct=lambda machine: _toy(tmp_path), prepare_memory=lambda machine, manifest: None,
        new_object=lambda cls, machine: cls.__new__(cls),
        after_load=lambda machine: None, dispose=lambda machine: None)
    monkeypatch.setattr(states, 'adapter_for', lambda machine: adapter)
    return adapter


def test_archive_resumes_ram_aliases_queues_nor_and_fresh_cpu(toy_adapter, tmp_path):
    original = _toy(tmp_path)
    original.cpu.run(20)
    original.write(0x3800, b'restored alias')
    original.flash.pending['ticks'] = 1
    original.flash.pending['counts'] = Counter({'received': 3, 'discarded': 0, 'balance': -1})
    path = tmp_path/'slot.ppst'
    states.save_state(original, path)
    with zipfile.ZipFile(path) as archive:
        assert 'manifest.json' in archive.namelist()
        assert all(name.endswith(('.json', '.bin')) for name in archive.namelist())
    clone = states.load_state(original, path)
    assert clone is not original and clone.uc is not original.uc
    assert clone.read(0x1800, 14) == b'restored alias'
    assert clone.queue[0] is clone.reference
    assert clone.flash.pending['ticks'] == 1
    assert isinstance(clone.flash.pending['counts'], Counter)
    assert dict(clone.flash.pending['counts']) == dict(original.flash.pending['counts'])
    clone.cpu.run(10)
    original.cpu.run(10)
    assert clone.cpu.snapshot() == original.cpu.snapshot()
    assert clone.read(0x1000, 0x1000) == original.read(0x1000, 0x1000)


def test_registered_callable_device_retains_data_and_fresh_host_callbacks(toy_adapter, tmp_path):
    toy_adapter.CLASSES += (f'{__name__}.CallableModelFixture',)
    construct = toy_adapter.construct
    def fresh(machine):
        result = construct(machine)
        result.guard = CallableModelFixture([])
        result.guard.callback = lambda: 'fresh host callback'
        return result
    toy_adapter.construct = fresh
    original = fresh(None)
    original.guard('completed boot exchange')
    original.guard.callback = lambda: 'original host callback'
    states.save_state(original, tmp_path/'callable.ppst')
    clone = states.load_state(original, tmp_path/'callable.ppst')
    assert clone.guard.history == original.guard.history == ['completed boot exchange']
    assert clone.guard is not original.guard and clone.guard.history is not original.guard.history
    assert clone.guard.callback() == 'fresh host callback'
    clone.guard('next native request')
    assert original.guard.history == ['completed boot exchange']


@pytest.mark.parametrize('saved_alias', [False, True], ids=['split', 'shared'])
@pytest.mark.parametrize('constructor_alias', [False, True], ids=['separate-constructor', 'aliased-constructor'])
def test_restore_preserves_saved_identity_when_constructor_aliases_differ(
        toy_adapter, tmp_path, saved_alias, constructor_alias):
    toy_adapter.CLASSES += (f'{__name__}.IdentityRecordFixture',)
    construct = toy_adapter.construct

    def fresh(machine):
        result = construct(machine)
        result.left = IdentityRecordFixture('constructor-left')
        result.right = result.left if constructor_alias else IdentityRecordFixture('constructor-right')
        result.third = result.right
        return result

    toy_adapter.construct = fresh
    original = fresh(None)
    original.left = IdentityRecordFixture('saved-left')
    original.right = original.left if saved_alias else IdentityRecordFixture('saved-right')
    original.left.owner = original
    original.right.owner = original
    # Keep the toy's earlier `reference` field unchanged so the primary
    # saved paths really are left/right. A later alias must not allocate one
    # of these nodes early through an unrelated constructor path.
    original.third = original.right
    path = tmp_path / 'identity.ppst'
    states.save_state(original, path)
    clone = states.load_state(original, path)
    assert (clone.left is clone.right) is saved_alias
    assert clone.third is clone.right
    assert clone.left.value == 'saved-left'
    assert clone.right.value == ('saved-left' if saved_alias else 'saved-right')
    assert clone.left.owner is clone.right.owner is clone
    assert original.left.owner is original.right.owner is original


def _modify(path, edit):
    with zipfile.ZipFile(path) as archive:
        entries = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(entries['manifest.json'])
    edit(manifest, entries)
    entries['manifest.json'] = json.dumps(manifest).encode()
    with zipfile.ZipFile(path, 'w') as archive:
        for name, value in entries.items(): archive.writestr(name, value)


@pytest.mark.parametrize('damage', ['model', 'firmware', 'backend', 'configuration', 'class', 'blob', 'host_field', 'enum'])
def test_invalid_state_cannot_mutate_active_guest(toy_adapter, tmp_path, damage):
    original = _toy(tmp_path)
    path = tmp_path/'slot.ppst'
    states.save_state(original, path)
    before = original.cpu.snapshot(), original.read(0x1000, 0x1000)
    def edit(manifest, entries):
        if damage in ('model', 'firmware', 'backend', 'configuration'):
            key = {'model':'machine', 'firmware':'firmware_sha256', 'backend':'backend_version',
                   'configuration':'configuration_sha256'}[damage]
            manifest['identity'][key] = 'different'
        elif damage == 'class': manifest['graph']['nodes'][0]['cls'] = 'os.system'
        elif damage == 'host_field': manifest['graph']['nodes'][0]['attrs']['uc'] = 'bad'
        elif damage == 'enum':
            manifest['graph']['nodes'][0]['attrs']['pending'] = {'enum':'phoneemu.machine.CoreMachine', 'value':'bad'}
        else:
            name = next(iter(manifest['blobs']))
            entries[name] += b'corruption'
    _modify(path, edit)
    with pytest.raises(ValueError): states.load_state(original, path)
    assert (original.cpu.snapshot(), original.read(0x1000, 0x1000)) == before


@pytest.mark.parametrize('damage', [None, 'firmware', 'cpu', 'guest-config'])
def test_adapter_configuration_variants_preserve_other_identity_guards(toy_adapter, tmp_path, damage):
    original = _toy(tmp_path)
    legacy = {'quantum': 8, 'at': {'enabled': True}}
    toy_adapter.configuration_variants = lambda machine: (legacy,)
    path = tmp_path / 'historical.ppst'
    states.save_state(original, path)

    def edit(manifest, entries):
        configuration = dict(legacy)
        if damage == 'guest-config':
            configuration['quantum'] = 9
        manifest['identity']['configuration_sha256'] = sha256(states._json(configuration)).hexdigest()
        if damage in ('firmware', 'cpu'):
            manifest['identity']['firmware_sha256' if damage == 'firmware' else 'cpu'] = 'different'

    _modify(path, edit)
    before = original.cpu.snapshot(), original.read(0x1000, 0x1000)
    if damage is None:
        clone = states.load_state(original, path)
        assert clone.cpu.snapshot() == original.cpu.snapshot()
    else:
        with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
            states.load_state(original, path)
    assert (original.cpu.snapshot(), original.read(0x1000, 0x1000)) == before


@pytest.mark.parametrize('enabled', [True, False])
@pytest.mark.parametrize('matrix_policy', [True, False])
def test_lg_terminal_metadata_requires_current_key_policy(tmp_path, enabled, matrix_policy):
    import struct
    from w5200.config import load_config
    from w5200.trace import Trace
    from w5200.models.lg_w5200.machine import LGW5200Machine
    from w5200 import state as adapter
    from phoneemu.at_interfaces import ATInterfaceManager

    firmware = tmp_path / 'independent.raw'
    data = bytearray(0x5000)
    struct.pack_into('<I', data, 0, 0x01000000)
    firmware.write_bytes(data)
    config = load_config()
    config['boot']['assertions'] = False
    config['audio'].update(playback=False, wav_dump=False)
    config['nvram'].update(path=None, fresh=True, read_only=True)
    original = LGW5200Machine(firmware, config, Trace(tmp_path / 'original', 'none'))
    restored = None
    try:
        original.at.submit('AT+STALE')
        path = tmp_path / 'historical-lg.ppst'
        states.save_state(original, path)
        legacy = dict(adapter.configuration(original), at={'enabled': enabled})
        if not matrix_policy:
            legacy['input'].pop('matrix_policy')

        def edit(manifest, entries):
            manifest['identity']['configuration_sha256'] = sha256(states._json(legacy)).hexdigest()
            node = next(node for node in manifest['graph']['nodes']
                        if node.get('cls') == 'w5200.atconsole.NativeATConsole')
            node['attrs'].update(_io_enabled=enabled, closed=not enabled)
            if not matrix_policy:
                callbacks = next(node for node in manifest['graph']['nodes']
                                 if node.get('cls') == 'w5200.callbacks.NativeCallbacks')
                callbacks['attrs'].pop('matrix_sources')
                callbacks['attrs'].pop('matrix_selected')

        _modify(path, edit)
        if not matrix_policy:
            before = original.cpu.snapshot()
            with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
                states.load_state(original, path)
            assert original.cpu.snapshot() == before
            assert original.callbacks.matrix_sources == []
            return
        restored = states.load_state(original, path)
        interfaces = ATInterfaceManager(restored)
        assert interfaces.state('native')['endpoint'] == 'off'
        assert restored.at_interfaces is interfaces
        assert not restored.at.commands and not restored.at._host_rx and not restored.at._host_tx
        assert not hasattr(restored.at, '_io_enabled') and not hasattr(restored.at, 'closed')
        assert 'at' not in restored.config
        assert states.export_context(restored.cpu.save()) == states.export_context(original.cpu.save())
    finally:
        if restored is not None:
            adapter.dispose(restored)
        adapter.dispose(original)
        original.trace.close()


def test_five_slots_cycle_and_atomic_save_protects_inputs(toy_adapter, tmp_path):
    machine = _toy(tmp_path)
    store = states.SlotStore(machine, tmp_path/'states')
    assert store.path.name == 'slot1.ppst'
    assert [store.cycle_slot() for _ in range(5)] == [2, 3, 4, 5, 1]
    store.save()
    assert store.path.is_file()
    assert not list(store.path.parent.glob('*.tmp'))
    with pytest.raises(ValueError, match='aliases'):
        states.save_state(machine, machine.firmware.path)
    with pytest.raises(ValueError, match='aliases'):
        states.save_state(machine, machine.flash.path)
    config_path = tmp_path/'host.json'
    config_path.write_text('{"rotation":90}')
    with pytest.raises(ValueError, match='aliases'):
        states.save_state(machine, config_path, protected_inputs=(config_path,))
    assert config_path.read_text() == '{"rotation":90}'
    for invalid_slot in (0, 6, True):
        with pytest.raises(ValueError, match='1..5'):
            states.save_state(machine, tmp_path/'invalid.ppst', slot=invalid_slot)
    assert not (tmp_path/'invalid.ppst').exists()


def test_realtime_load_retains_fractional_ticks_without_downtime_catchup():
    clock = states.HostTickClock('650/3', clock_ns=lambda: 1000000000)
    clock.advance(True)
    clock.clock_ns = lambda: 1010000000
    assert clock.advance(True) == 2
    metadata = clock.snapshot()
    resumed = states.RestoredHostClock(metadata, clock_ns=lambda: 900000000000)
    assert resumed.snapshot()['fractional_tick_numerator'] == metadata['fractional_tick_numerator']
    assert resumed.advance(True) == 0
    resumed.clock_ns = lambda: 900005000000
    assert resumed.advance(True) == 1


@pytest.mark.parametrize('fail_write', [False, True])
def test_realtime_save_excludes_compression_latency_and_preserves_clock_source(
        toy_adapter, tmp_path, monkeypatch, fail_write):
    machine = _toy(tmp_path)
    now = [1000000000]
    source = lambda: now[0]
    machine.host_clock = states.HostTickClock('650/3', clock_ns=source)
    machine.host_clock.advance(True)
    now[0] += 10000000
    assert machine.host_clock.advance(True) == 2
    sampled = machine.host_clock.snapshot()
    original_write = states.zipfile.ZipFile.writestr
    def slow_write(*args, **kwargs):
        now[0] += 2000000000
        if fail_write: raise OSError('simulated archive write failure')
        return original_write(*args, **kwargs)
    monkeypatch.setattr(states.zipfile.ZipFile, 'writestr', slow_write)
    if fail_write:
        with pytest.raises(OSError): states.save_state(machine, tmp_path/'slow.ppst')
    else:
        states.save_state(machine, tmp_path/'slow.ppst')
    assert machine.host_clock.clock_ns is source
    assert machine.host_clock.snapshot() == sampled
    assert machine.host_clock.advance(True) == 0
    now[0] += 5000000
    assert machine.host_clock.advance(True) == 1


def _fingerprint(machine):
    digest = sha256()
    for region in sorted(machine.memory.descriptors, key=lambda item: item.base):
        digest.update(region.base.to_bytes(4, 'little'))
        digest.update(machine.read(region.base, region.size))
    return dict(cpu=states.export_context(machine.cpu.save()), ram=digest.hexdigest(),
                nor=sha256(machine.flash.data).hexdigest())


@pytest.mark.parametrize('model,env,budget', [('alcatel-ot715','OT715_FIRMWARE',350), ('lg-w5200','W5200_FIRMWARE',30)])
def test_external_firmware_restore_and_identical_native_continuation(tmp_path, model, env, budget):
    firmware = os.environ.get(env)
    if not firmware: pytest.skip(f'Set {env} to an external firmware image')
    nvram = tmp_path / f'{model}.nv'
    if model == 'alcatel-ot715':
        from ot715.machine import OT715Machine
        original = OT715Machine(firmware, output_dir=tmp_path/'original', fresh_nvram=True,
                               nvram=nvram, read_only_nvram=True)
    else:
        from w5200.config import load_config
        from w5200.trace import Trace
        from w5200.models.lg_w5200.machine import LGW5200Machine
        config = load_config()
        config['audio'].update(playback=False, wav_dump=False)
        config['nvram'].update(fresh=True, path=str(nvram), read_only=True)
        original = LGW5200Machine(firmware, config, Trace(tmp_path/'original','none'))
    original.run(budget)
    states.save_state(original, tmp_path/'slot.ppst')
    # A newly constructed backend must recover suspended native callback
    # contexts and observer return hooks; no process-local context blob exists.
    clone = states.load_state(original, tmp_path/'slot.ppst')
    assert clone.flash.read_only
    assert states.export_context(clone.cpu.save()) == states.export_context(original.cpu.save())
    assert bytes(clone.flash.data) == bytes(original.flash.data)
    assert not nvram.exists()
    if model == 'alcatel-ot715':
        assert clone.irq.snapshot() == original.irq.snapshot()
        assert clone.timers.snapshot() == original.timers.snapshot()
    original.run(5)
    clone.run(5)
    assert clone.cpu.snapshot() == original.cpu.snapshot()
    for region in original.memory.descriptors:
        assert clone.read(region.base, region.size) == original.read(region.base, region.size)
    assert bytes(clone.flash.data) == bytes(original.flash.data)
    # Verify that no Python object identity, callback handle or Unicorn context
    # pointer from this process is needed by the archive.
    child = r'''
import json, sys
from hashlib import sha256
from pathlib import Path
from phoneemu import savestates as states
firmware, path, model, directory = sys.argv[1:]
directory = Path(directory)
nvram = directory / f'{model}.nv'
if model == 'alcatel-ot715':
    from ot715.machine import OT715Machine
    machine = OT715Machine(firmware, output_dir=directory, fresh_nvram=True,
                          nvram=nvram, read_only_nvram=True)
else:
    from w5200.config import load_config
    from w5200.trace import Trace
    from w5200.models.lg_w5200.machine import LGW5200Machine
    config = load_config()
    config['audio'].update(playback=False, wav_dump=False)
    config['nvram'].update(fresh=True, path=str(nvram), read_only=True)
    machine = LGW5200Machine(firmware, config, Trace(directory,'none'))
restored = states.load_state(machine, path)
restored.run(5)
digest = sha256()
for region in sorted(restored.memory.descriptors, key=lambda item: item.base):
    digest.update(region.base.to_bytes(4,'little'))
    digest.update(restored.read(region.base,region.size))
print(json.dumps(dict(cpu=states.export_context(restored.cpu.save()), ram=digest.hexdigest(),
                      nor=sha256(restored.flash.data).hexdigest())))
states.adapter_for(restored).dispose(restored)
states.adapter_for(machine).dispose(machine)
'''
    run = subprocess.run([sys.executable, '-c', child, firmware, str(tmp_path/'slot.ppst'),
                          model, str(tmp_path/'fresh-process')], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout.splitlines()[-1]) == _fingerprint(original)
    states.adapter_for(clone).dispose(clone)
    states.adapter_for(original).dispose(original)


def test_external_suspended_lg_callback_has_resumable_banked_context(tmp_path):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware: pytest.skip('Set W5200_FIRMWARE to an external image')
    from w5200.config import load_config
    from w5200.trace import Trace
    from w5200.models.lg_w5200.machine import LGW5200Machine
    config = load_config()
    config['timer']['enabled'] = False
    config['audio'].update(playback=False, wav_dump=False)
    config['nvram'].update(fresh=True, path=None, read_only=True)
    original = LGW5200Machine(firmware, config, Trace(tmp_path/'original', 'none'))
    for _ in range(40):
        original.run(1)
        if original.callbacks._safe_context() is not None: break
    original.callbacks.queue_tick()
    original.callbacks.queue_key(6, 1, 'Numpad7')
    original.callbacks.queue_key(6, 0, 'Numpad7')
    assert original.callbacks.maybe_start()
    states.save_state(original, tmp_path/'active.ppst')
    clone = states.load_state(original, tmp_path/'active.ppst')
    assert clone.callbacks.active == original.callbacks.active
    assert states.export_context(clone.callbacks._saved_context, clone.cpu) == states.export_context(
        original.callbacks._saved_context, original.cpu)
    original.run(40)
    clone.run(40)
    assert _fingerprint(clone) == _fingerprint(original)
    assert clone.callbacks.completed_keys == original.callbacks.completed_keys == 2
    assert clone.callbacks.ticks == original.callbacks.ticks == 1
    states.adapter_for(clone).dispose(clone)
    states.adapter_for(original).dispose(original)


def test_external_lg_held_matrix_aliases_restore_and_release_identically(tmp_path):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to an external image')
    from w5200.config import load_config
    from w5200.trace import Trace
    from w5200.models.lg_w5200.machine import LGW5200Machine

    config = load_config()
    config['audio'].update(playback=False, wav_dump=False)
    config['nvram'].update(fresh=True, path=None)
    trace = Trace(tmp_path / 'original', 'none')
    original = LGW5200Machine(firmware, config, trace)
    clone = None
    try:
        original.run(30)
        for event in ((24, 1, 'Enter'), (24, 1, 'NumpadEnter'), (24, 0, 'Enter')):
            original.callbacks.queue_key(*event)
        assert original.callbacks.matrix_sources == [dict(code=24, physical='NumpadEnter')]
        # Both host bindings represent one contact. Removing its first host
        # source retains the selected-key record until the contact changes;
        # the archive must preserve that record even outside the source list.
        assert original.callbacks.matrix_selected == dict(code=24, physical='Enter')
        assert original.callbacks.matrix_selected not in original.callbacks.matrix_sources

        path = tmp_path / 'held-matrix.ppst'
        states.save_state(original, path)
        clone = states.load_state(original, path)
        assert clone.callbacks.snapshot() == original.callbacks.snapshot()
        assert _fingerprint(clone) == _fingerprint(original)

        # A second held contact, releasing the restored alias and independent
        # accessory transitions must produce the same future guest work after
        # reconstruction as they do in the original live machine.
        for event in ((26, 1, 'ArrowUp'), (24, 0, 'NumpadEnter'),
                      (26, 0, 'ArrowUp'), (252, 1, 'F5'), (252, 0, 'F5')):
            original.callbacks.queue_key(*event)
            clone.callbacks.queue_key(*event)
            assert clone.callbacks.snapshot() == original.callbacks.snapshot()
        assert not clone.callbacks.matrix_sources
        assert clone.callbacks.matrix_selected is None
        assert [(item['code'], item['action']) for item in clone.callbacks.queue
                if item['kind'] == 'key'] == [
                    (24, 1), (24, 0), (24, 1), (24, 0),
                    (26, 1), (26, 0), (252, 1), (252, 0)]
    finally:
        if clone is not None:
            states.adapter_for(clone).dispose(clone)
        states.adapter_for(original).dispose(original)
        trace.close()


def test_external_ot_native_frame_return_gate_resumes_at_committed_successor(tmp_path):
    firmware = os.environ.get('OT715_FIRMWARE')
    if not firmware: pytest.skip('Set OT715_FIRMWARE to an external image')
    from ot715.machine import OT715Machine
    original = OT715Machine(firmware, output_dir=tmp_path/'original',
                           fresh_nvram=True, read_only_nvram=True)
    original._remap_low_ram()
    # Narrow instruction fixture for the proven handler epilogue. Saving after
    # POP must keep its armed observer until the real successor commits.
    original.memory.write_code(0x61CC, b'\xb0\xb5')  # PUSH {r4,r5,r7,lr}
    original.memory.write_code(0x61F8, b'\xb0\xbd')  # POP {r4,r5,r7,pc}
    original.memory.write_code(0x7000, b'\x01\x30')  # ADD r0,#1
    original.write(0x10000, b''.join(value.to_bytes(4,'little') for value in (4,5,7,0x7001)))
    original.cpu.set_reg(13, 0x10000)
    original.cpu.branch(0x61F9)
    original._frame_service_depth = 1
    original.cpu.run(1)
    assert original._frame_return_pending and original._frame_return_gate.active
    states.save_state(original, tmp_path/'return.ppst')
    clone = states.load_state(original, tmp_path/'return.ppst')
    assert clone._frame_service_depth == 1 and clone._frame_return_pending
    assert clone._frame_return_gate.active
    clone.cpu.run(1)
    original.cpu.run(1)
    assert _fingerprint(clone) == _fingerprint(original)
    assert clone._frame_service_depth == 0 and not clone._frame_return_pending
    assert not clone._frame_return_gate.active
    states.adapter_for(clone).dispose(clone)
    states.adapter_for(original).dispose(original)


def test_external_ot_busy_nor_restores_status_gate_and_command_completion(tmp_path):
    firmware = os.environ.get('OT715_FIRMWARE')
    if not firmware: pytest.skip('Set OT715_FIRMWARE to an external image')
    from ot715.machine import OT715Machine
    original = OT715Machine(firmware, output_dir=tmp_path/'original', fresh_nvram=True)
    original._remap_low_ram()
    target = 0x03A00000
    original.memory.write_code(0x7000, bytes.fromhex('b000d1e1b020d1e1'))  # Two ARM LDRH polls.
    original.cpu.set_reg(1, target)
    original.cpu.branch(0x7000)
    for address, value in ((target+0xAAA, 0xAA), (target+0x554, 0x55),
                           (target+0xAAA, 0xA0), (target, 0)):
        original.flash.write(address, 2, value)
    assert original.flash.pending is not None and original.flash.state == 'BUSY'
    original.cpu.run(1)
    states.save_state(original, tmp_path/'busy.ppst')
    clone = states.load_state(original, tmp_path/'busy.ppst')
    assert clone.flash.pending == original.flash.pending
    assert not any(gate.active for gate in clone.flash_bus._read_gates)
    clone.cpu.run(1)
    original.cpu.run(1)
    clone.flash_bus.restore()
    original.flash_bus.restore()
    assert _fingerprint(clone) == _fingerprint(original)
    assert clone.flash.pending == original.flash.pending
    clone.flash.advance(2)
    original.flash.advance(2)
    assert clone.flash.state == original.flash.state == 'ARRAY'
    assert any(gate.active for gate in clone.flash_bus._read_gates)
    assert _fingerprint(clone) == _fingerprint(original)
    states.adapter_for(clone).dispose(clone)
    states.adapter_for(original).dispose(original)


def test_external_ot_committed_device_wait_restores_with_fresh_disarmed_host_gate(tmp_path):
    firmware = os.environ.get('OT715_FIRMWARE')
    if not firmware: pytest.skip('Set OT715_FIRMWARE to an external image')
    from ot715.machine import OT715Machine
    from ot715.poll_cache import PollReadCache
    original = OT715Machine(firmware, output_dir=tmp_path/'original', fresh_nvram=True,
                           native_hooks='python')
    original._remap_low_ram()
    original.memory.write_code(PollReadCache.PC, PollReadCache.CODE)
    original.dsp.write(original.dsp.FRAME_REQUEST, 2, 1)
    original.cpu.set_reg(3, PollReadCache.ADDRESS - 8)
    original.cpu.branch(PollReadCache.PC | 1)
    original.poll_reads.begin_slice(cooperative=True)
    original._run_cpu(20)
    assert original.pending[0] == 'device_wait' and original.cpu.reg(15) == PollReadCache.PC + 2
    states.save_state(original, tmp_path/'wait.ppst')
    clone = states.load_state(original, tmp_path/'wait.ppst')
    assert clone.pending == original.pending
    assert clone.poll_reads._waiting is None and not clone.poll_reads._wait_gate.active
    assert not clone.poll_reads.cooperative
    clone.cpu.run(1)
    original.cpu.run(1)
    assert _fingerprint(clone) == _fingerprint(original)
    assert clone.dsp.snapshot() == original.dsp.snapshot()
    for machine in (clone, original):
        machine.poll_reads.close()
        machine.poll_reads.close()  # Retired cleanup is idempotent.
        assert machine.poll_reads._wait_gate.hook is None
        assert not machine.poll_reads.enabled and not machine.poll_reads.cache.active
        states.adapter_for(machine).dispose(machine)


def test_external_ot_callable_mailbox_guard_preserves_original_sound_history(tmp_path):
    firmware = os.environ.get('OT715_FIRMWARE')
    if not firmware: pytest.skip('Set OT715_FIRMWARE to an external image')
    from ot715.machine import OT715Machine
    original = OT715Machine(firmware, output_dir=tmp_path/'original', fresh_nvram=True)
    original.run(350)
    guard = original.dsp_mailbox.guard
    # State-coverage fixture for history accumulated by the native startup
    # sound lifecycle. The separate integrated checkpoint boots that lifecycle.
    guard.stream_data_consumed = 8
    guard.sound_cleanup_consumed = 1
    guard.sound_endpoint.packets = 8
    guard.sound_endpoint.completions = guard.sound_endpoint.acknowledgements = 1
    original.dsp_mailbox.sound_cleanup_completions = 1
    states.save_state(original, tmp_path/'history.ppst')
    clone = states.load_state(original, tmp_path/'history.ppst')
    restored = clone.dsp_mailbox.guard
    assert callable(restored) and restored is not guard
    assert restored.machine is clone
    assert restored.stream_data_consumed == guard.stream_data_consumed == 8
    assert restored.sound_cleanup_consumed == guard.sound_cleanup_consumed == 1
    assert restored.sound_endpoint.snapshot() == guard.sound_endpoint.snapshot()
    assert restored.sound_endpoint.acknowledgements == clone.dsp_mailbox.sound_cleanup_completions == 1
    assert restored.key_sound_stream.guard is restored
    assert restored.key_sound_stream.cleanup.stream is restored.key_sound_stream
    original.run(5)
    clone.run(5)
    assert _fingerprint(clone) == _fingerprint(original)
    assert restored.sound_endpoint.snapshot() == guard.sound_endpoint.snapshot()
    states.adapter_for(clone).dispose(clone)
    states.adapter_for(original).dispose(original)


def test_external_lg_pending_hle_wait_preserves_guest_output_and_wakeup(tmp_path):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware: pytest.skip('Set W5200_FIRMWARE to an external image')
    from w5200.config import load_config
    from w5200.kernel import Kernel, Wait
    from w5200.objects import Task, TaskState
    from w5200.trace import Trace
    from w5200.models.lg_w5200.machine import LGW5200Machine
    config = load_config()
    config['audio'].update(playback=False, wav_dump=False)
    config['nvram'].update(fresh=True, path=None, read_only=True)
    original = LGW5200Machine(firmware, config, Trace(tmp_path/'original', 'none'))
    original.kernel = Kernel(original)
    output = config['memory']['ram_base'] + 0x80
    wait = Wait(1, 'queue', 0xFFFEB018, output=output)
    task = Task(1, 'state wait fixture', original.cpu.reg(15), output+0x1000,
                0x1000, 3, output+0x2000, context=original.cpu.save(),
                state=TaskState.BLOCKED_QUEUE, wait=wait)
    original.kernel.tasks[1] = task
    states.save_state(original, tmp_path/'wait-output.ppst')
    clone = states.load_state(original, tmp_path/'wait-output.ppst')
    restored_wait = clone.kernel.tasks[1].wait
    assert restored_wait.output == wait.output == output
    assert clone.kernel.m is clone
    clone.kernel._wake(restored_wait, result=0, output_value=0x12345678)
    original.kernel._wake(wait, result=0, output_value=0x12345678)
    assert clone.u32(output) == original.u32(output) == 0x12345678
    assert clone.kernel.tasks[1].state == original.kernel.tasks[1].state == TaskState.READY
    assert _fingerprint(clone) == _fingerprint(original)
    states.adapter_for(clone).dispose(clone)
    states.adapter_for(original).dispose(original)
