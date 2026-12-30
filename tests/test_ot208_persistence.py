"""Cold storage with actual image identity and explicit component fixtures.

The isolated record/flash receipts below are synthetic native-contract fixtures,
not a claim that a settings UI or a complete second boot was executed.
"""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_MEM_WRITE

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from ot208.persistence import OT208PersistentStorage, _pack, _encode
from phoneemu.errors import Trap
from phoneemu.nvram import export_nvram
from tests.test_ot208_nvram_codec import begin, finish, metadata, PLAIN
from tests.test_ot208_shared_cli import install_window


@pytest.fixture(scope='module')
def inputs():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not firmware:
        pytest.skip('external OT208_UNLOCKED_FIRMWARE is required')
    config = Path(__file__).resolve().parents[1] / 'profiles/ot208-unlocked.toml'
    return Path(firmware), load_profile(config), config


def fresh(inputs):
    return OT208Machine(inputs[0], inputs[1])


def storage(m, path, inputs, **changes):
    return OT208PersistentStorage(m.firmware.data, path, firmware_root=inputs[0],
        protected_inputs=(inputs[2],), **changes)


def program(m, offset, data):
    """Explicit isolated bus receipts; use real command/width/restore behavior."""
    m.flash_bus.enabled = True
    sector = offset & ~0xFFFF
    for index in range(0, len(data), 2):
        value = int.from_bytes(data[index:index+2], 'little')
        for target, word in ((sector+0xAAA,0xAA),(sector+0x554,0x55),
                             (sector+0xAAA,0xA0),(offset+index,value)):
            m.flash_bus.write(m.uc, UC_MEM_WRITE, m.flash_bus.base+target, 2, word, None)
            m.flash_bus.restore()
            assert m.pending is None


def populate(m):
    codec = m.security.nvram_codec
    operation = begin(codec)
    finish(codec, operation)
    program(m, 0x3A1000, operation.output_bytes)
    return operation.output_bytes


def test_default_nvram_survives_window_close_and_headless_relaunch(inputs, tmp_path, monkeypatch):
    from ot208 import cli

    user_data = tmp_path / 'user-data'
    path = user_data / 'ot208' / 'ot208.nv'
    monkeypatch.setattr(cli, 'user_data_root', lambda: user_data)
    initial = []

    def close_after_committing_phone_data():
        yield None  # Let the native reset copy finish before using the NOR bus fixture.
        assert not path.exists()
        machine = windows[0].machine
        assert machine.instruction_clock() > 0
        cipher = populate(machine)
        initial.append((cipher, dict(machine.security.nvram_codec._registry)))
        yield 'close'

    first_output = tmp_path / 'first-capture'
    args = [str(inputs[0]), '--mute', '--startup-settings', 'no-action', '--set', 'quantum=2048']
    windows = install_window(monkeypatch, close_after_committing_phone_data())
    assert cli.main(args + ['--window', '--max-quanta', '2', '--output', str(first_output)]) == 0
    diagnostic = json.loads((first_output / 'diagnostic.json').read_bytes())
    assert diagnostic['result'] == 'window_closed'
    assert diagnostic['persistent_storage']['durable_commits'] == 1
    saved = path.read_bytes()

    restored = []

    def inspect_relaunched_phone(machine):
        assert machine.instruction_clock() == 0
        cipher = machine.read(machine.flash_bus.base + 0x3A1000, 8)
        restored.append((cipher, dict(machine.security.nvram_codec._registry)))

    second_output = tmp_path / 'second-capture'
    assert cli.main(args + ['--headless', '--max-quanta', '1', '--output', str(second_output)],
                    retain_machine=inspect_relaunched_phone) == 2
    assert len(initial) == 1 and restored == initial
    assert path.read_bytes() == saved
    diagnostic = json.loads((second_output / 'diagnostic.json').read_bytes())
    assert diagnostic['persistent_storage']['loaded'] is True


@pytest.mark.parametrize('file_backed', [False, True])
def test_nvram_menu_roundtrip_reboots_native_firmware(inputs, tmp_path, monkeypatch, file_backed):
    from ot208 import cli

    path, bundle = tmp_path / 'local.json', tmp_path / 'phone.ppnv'
    corrupt = tmp_path / 'bad.ppnv'
    corrupt.write_bytes(b'invalid portable archive')
    boots = []
    offset = 0x3A1000

    def observe(machine):
        bus = machine.flash_bus
        codec = machine.security.nvram_codec
        sim = machine.virtual_sim_card.card
        boots.append((machine.instruction_clock(), machine.read(bus.base + offset, 8),
                      dict(codec._registry), path.exists(), sim.files[0x6F3A]))

    def actions():
        yield None
        old = windows[0].machine
        assert old.instruction_clock() > 0
        before = path.read_bytes() if path.exists() else None
        cipher = populate(old)
        registry = dict(old.security.nvram_codec._registry)
        sim_file = b'\x11' * len(old.virtual_sim_card.card.files[0x6F3A])
        old.virtual_sim_card.card.files[0x6F3A] = sim_file
        yield 'export_nvram_requested'
        assert windows[0].machine is old and bundle.is_file()
        assert (path.read_bytes() if path.exists() else None) == before
        portable = bundle.read_bytes()
        yield 'import_nvram_requested'
        assert windows[0].machine is old
        assert (path.read_bytes() if path.exists() else None) == before
        assert windows[0].notices[-1][0].startswith('NVRAM import failed:')
        yield 'delete_nvram_requested'
        assert boots[-1] == (0, old.firmware.data[offset:offset + 8], {}, False, sim_file)
        yield 'import_nvram_requested'
        assert boots[-1] == (0, cipher, registry, file_backed, sim_file)
        if file_backed:
            local = json.loads(path.read_bytes())
            assert local['format'] == 'ot208-native-storage'
            assert len(local['virtual_nvram']['records']) == 1
        yield 'reset_requested'
        assert boots[-1] == (0, cipher, registry, file_backed, sim_file)
        assert bundle.read_bytes() == portable

    windows = install_window(monkeypatch, actions(), nvram_paths=(bundle, corrupt, bundle))
    args = [str(inputs[0]), '--config', str(inputs[2]), '--window', '--mute', '--sim',
            '--startup-settings', 'no-action', '--max-quanta', '1', '--set', 'quantum=2048',
            '--trace', 'boot,assertion', '--output', str(tmp_path / 'capture')]
    if file_backed:
        args += ['--storage', str(path)]
        source = fresh(inputs)
        program(source, offset + 0x20, b'\x12\x34')
        assert storage(source, path, inputs).flush(source)
    else:
        args += ['--no-storage']
    assert cli.main(args, retain_machine=observe) == 2  # Each native boot reaches its short budget.
    assert len(boots) == 4
    window, = windows
    assert len(window.rebindings) == 3
    trace = (tmp_path / 'capture' / 'trace.jsonl').read_text(encoding='utf8').splitlines()
    events = [json.loads(line) for line in trace]
    assert sum(event['event'] == 'native_reset_window_copy' and event['passed']
               for event in events) == 4


def test_read_only_backing_allows_portable_export_but_refuses_changes(inputs, tmp_path):
    source = fresh(inputs)
    populate(source)
    store = storage(source, tmp_path / 'local.json', inputs)
    assert store.flush(source)
    before = store.path.read_bytes()
    current = fresh(inputs)
    readonly = storage(current, store.path, inputs, read_only=True)
    assert readonly.restore(current)
    assert export_nvram(current, tmp_path / 'phone.ppnv').is_file()
    for mutate in (readonly.save_import, readonly.reset):
        with pytest.raises(ValueError, match='read-only'):
            mutate(current)
    assert store.path.read_bytes() == before


def test_native_array_and_virtual_registry_survive_cold_restart_together(inputs, tmp_path):
    first = fresh(inputs)
    original = first.firmware.data
    path = tmp_path/'phone-storage.json'
    store = storage(first,path,inputs)
    assert not store.restore(first) and not store.flush(first) and not path.exists()
    cipher = populate(first)
    old_registry = deepcopy(first.security.nvram_codec._registry)
    assert store.flush(first) and not store.flush(first)
    # Warm archives are authoritative: matching read-only attachment checks
    # the existing bytes without attempting a cold restore over live state.
    assert not storage(first,path,inputs,read_only=True).flush(first)
    document = json.loads(path.read_text())
    assert document['sectors'][0]['offset'] == 0x3A0000 and len(document['sectors']) == 1
    assert len(document['virtual_nvram']['records']) == 1
    assert document['firmware_sha256'] == sha256(original).hexdigest()
    assert 'runtime_counters' not in document['virtual_nvram']
    second = fresh(inputs)
    other = storage(second,path,inputs)
    assert other.restore(second)
    codec = second.security.nvram_codec
    assert codec._registry == old_registry and codec._registry_bytes == 16
    assert codec.completed_encryptions == codec.completed_decryptions == codec._sequence == 0
    assert codec._pending is second.security.nvram_operation is None
    assert second.security._phase == 'unarmed'
    assert second.instruction_clock() == second.device_clock() == 0
    assert bytes(second.flash_bus.baseline) == bytes(first.flash_bus.baseline)
    assert second.read(second.flash_bus.base+0x3A1000,8) == cipher
    assert second.firmware.data == first.firmware.data == original
    operation = begin(codec,cipher,action='read')
    assert operation.output_bytes == PLAIN
    finish(codec,operation)
    assert not other.flush(second)  # Reading changes counters, never stored ownership.
    with pytest.raises(Trap,match='ciphertext was not created'):
        begin(codec,bytes(len(cipher)),action='read')


def test_erased_native_sector_and_unprotected_files_need_no_cipher_registration(inputs,tmp_path):
    m=fresh(inputs);store=storage(m,tmp_path/'store.json',inputs)
    program(m,0x3A0020,b'\x12\x34')
    assert store.flush(m)
    # This separate ordinary file data never authorizes a cipher operation.
    n=fresh(inputs);storage(n,store.path,inputs).restore(n)
    assert n.read(0x083A0020,2)==b'\x12\x34'
    assert not n.security.nvram_codec._registry
    with pytest.raises(Trap,match='record path was not created'):
        begin(n.security.nvram_codec,b'\x12\x34\0\0\0\0\0\0',action='read')


@pytest.mark.parametrize('caller', [0, 0x08000001, 0xFFFFFFFF])
def test_unseen_caller_record_ownership_survives_cold_storage(inputs, tmp_path, caller):
    first = fresh(inputs)
    codec = first.security.nvram_codec
    fields, provenance = metadata(PLAIN)
    fields['lr'] = provenance['caller_lr'] = caller
    operation = codec.begin_native_call(fields, PLAIN, provenance=provenance)
    finish(codec, operation)
    program(first, 0x3A1000, operation.output_bytes)
    store = storage(first, tmp_path/'phone-storage.json', inputs)
    assert store.flush(first)
    second = fresh(inputs)
    assert storage(second, store.path, inputs).restore(second)
    restored = second.security.nvram_codec
    assert next(iter(restored._registry.values())).provenance == operation.provenance
    fields, provenance = metadata(operation.output_bytes, action='read')
    fields['lr'] = provenance['caller_lr'] = caller
    decoded = restored.begin_native_call(fields, operation.output_bytes, provenance=provenance)
    assert decoded.output_bytes == PLAIN
    finish(restored, decoded)


@pytest.mark.parametrize('phase',['command','bus','codec','engine','provisioning'])
def test_incomplete_native_work_defers_io_without_resetting_it(inputs,tmp_path,phase):
    m=fresh(inputs);store=storage(m,tmp_path/'store.json',inputs)
    if phase=='command':m.flash.state='AMD_UNLOCK_1'
    elif phase=='bus':m.flash_bus.pending.append((0x083A0000,2))
    elif phase=='codec':begin(m.security.nvram_codec)
    elif phase=='engine':m.security.nvram_operation=object()
    else:m.security._phase='armed'
    before=m.flash.state,list(m.flash_bus.pending),m.security.nvram_codec._pending,m.security.nvram_operation,m.security._phase
    assert not store.flush(m) and not store.path.exists()
    assert before==(m.flash.state,list(m.flash_bus.pending),m.security.nvram_codec._pending,m.security.nvram_operation,m.security._phase)


@pytest.mark.parametrize('failure',['fsync','replace'])
def test_failed_durable_commit_preserves_previous_file_and_retry(inputs,tmp_path,monkeypatch,failure):
    import ot208.persistence as module
    m=fresh(inputs);populate(m);store=storage(m,tmp_path/'store.json',inputs);assert store.flush(m)
    previous=store.path.read_bytes();digest=store._last_digest
    program(m,0x3A2000,b'\x01\x02')
    state=bytes(m.flash_bus.baseline),deepcopy(m.security.nvram_codec._registry)
    def fail(*args,**kwargs):raise OSError('explicit durable-write failure fixture')
    with monkeypatch.context() as patch:
        patch.setattr(module.os,failure,fail)
        with pytest.raises(Trap,match='durable storage commit failed'):store.flush(m)
    assert store.path.read_bytes()==previous and store._last_digest==digest and store.commits==1
    assert not list(tmp_path.glob('*.tmp'))
    assert state==(bytes(m.flash_bus.baseline),m.security.nvram_codec._registry)
    assert store.flush(m) and store.commits==2


@pytest.mark.parametrize('change',[
    lambda d:d.update(firmware_sha256='0'*64),
    lambda d:d.update(version=True),
    lambda d:d.update(policy='hardware-cipher'),
    lambda d:d['sectors'][0].update(offset=0),
    lambda d:d['sectors'].append(deepcopy(d['sectors'][0])),
    lambda d:d['sectors'][0]['data'].update(sha256='0'*64),
    lambda d:d['virtual_nvram']['records'][0].update(seed=True),
    lambda d:d['virtual_nvram']['records'][0]['provenance'].update(basename=1),
    lambda d:d['virtual_nvram']['records'][0]['provenance'].update(created_in_runtime=False),
    lambda d:d['virtual_nvram']['records'][0]['provenance'].update(caller_lr=True),
    lambda d:d['virtual_nvram']['paths'][0].update(packed_record_size=12),
    lambda d:d['virtual_nvram'].update(records=[]),
    lambda d:d['virtual_nvram']['records'].append(deepcopy(d['virtual_nvram']['records'][0])),
])
def test_malformed_or_imported_ownership_never_mutates_fresh_phone(inputs,tmp_path,change):
    m=fresh(inputs);populate(m);store=storage(m,tmp_path/'source.json',inputs);store.flush(m)
    document=json.loads(store.path.read_text());change(document)
    target=tmp_path/'invalid.json';target.write_text(json.dumps(document))
    n=fresh(inputs);before=bytes(n.flash_bus.baseline),n.read(0x083A0000,0x10000),n.security.nvram_codec.snapshot()
    with pytest.raises(ValueError):storage(n,target,inputs).restore(n)
    assert before==(bytes(n.flash_bus.baseline),n.read(0x083A0000,0x10000),n.security.nvram_codec.snapshot())


def test_matching_public_transform_cannot_bypass_native_checksum(inputs,tmp_path):
    m=fresh(inputs);populate(m);store=storage(m,tmp_path/'source.json',inputs);store.flush(m)
    document=json.loads(store.path.read_text());row=document['virtual_nvram']['records'][0]
    wrong=bytes([PLAIN[0]^1])+PLAIN[1:]
    row['plaintext'],row['ciphertext']=_pack(wrong),_pack(_encode(wrong,row['seed']))
    store.path.write_text(json.dumps(document))
    n=fresh(inputs)
    with pytest.raises(ValueError,match='checksum'):storage(n,store.path,inputs).restore(n)
    assert bytes(n.flash_bus.baseline)==n.firmware.data and not n.security.nvram_codec._registry


def test_protected_live_bytes_and_registry_accounting_cannot_be_committed(inputs,tmp_path):
    m=fresh(inputs);store=storage(m,tmp_path/'store.json',inputs)
    m.flash_bus.baseline[0]^=1
    with pytest.raises(ValueError,match='protected'):store.flush(m)
    m.flash_bus.baseline[0]^=1;populate(m);m.security.nvram_codec._registry_bytes+=1
    with pytest.raises(ValueError,match='accounting'):store.flush(m)
    assert not store.path.exists()


def test_readonly_storage_and_restore_into_nonfresh_phone_are_refused(inputs,tmp_path):
    m=fresh(inputs);populate(m);store=storage(m,tmp_path/'store.json',inputs);store.flush(m)
    n=fresh(inputs);readonly=storage(n,store.path,inputs,read_only=True);readonly.restore(n)
    program(n,0x3A2000,b'\0\0');before=store.path.read_bytes()
    with pytest.raises(Trap,match='read-only'):readonly.flush(n)
    assert store.path.read_bytes()==before
    n=fresh(inputs);n._sleep_elapsed_ticks=1
    with pytest.raises(ValueError,match='fresh reset'):storage(n,store.path,inputs).restore(n)


def test_firmware_config_directory_hardlinks_and_repository_are_protected(inputs,tmp_path):
    m=fresh(inputs)
    firmware, _, config = inputs
    repository = Path(__file__).resolve().parents[1]
    protected_paths = [firmware, config, repository / 'storage.json']
    if firmware.is_dir():
        protected_paths.extend([firmware / 'ROM', firmware / 'new-storage.json'])
    for path in protected_paths:
        with pytest.raises(ValueError):
            storage(m, path, inputs)
    protected=tmp_path/'config-copy';protected.write_bytes(b'explicit path fixture')
    alias=tmp_path/'hardlink';os.link(protected,alias)
    with pytest.raises(ValueError,match='aliases'):
        OT208PersistentStorage(m.firmware.data,alias,protected_inputs=(protected,))


def test_container_payload_never_embeds_full_firmware(inputs,tmp_path):
    m=fresh(inputs);populate(m);store=storage(m,tmp_path/'store.json',inputs);store.flush(m)
    document=json.loads(store.path.read_text())
    assert set(document)=={'format','version','policy','firmware_sha256','sectors','virtual_nvram'}
    assert sum(r['size'] for r in document['sectors'])==0x10000
    assert store.path.stat().st_size<0x10000


def test_genuine_home_native_volume_and_codec_registry_restore_to_fresh_phone(inputs,tmp_path):
    """Actual native-created storage; no native second boot is claimed."""
    directory=os.environ.get('OT208_HOME_RETURN_RUN')
    if not directory:
        pytest.skip('genuine OT208_HOME_RETURN_RUN is required')
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state
    from tests.test_ot208_nvram_codec import metadata
    root=Path(directory)
    archive=root/'home-stable.ppst'
    assert sha256(archive.read_bytes()).hexdigest()=='5b4a1f139b0d2fc8e650700834d67fedd16c95551a9624c42e69056f544c46af'
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    old=load_state(OT208Machine(inputs[0],profile),archive)
    registry=deepcopy(old.security.nvram_codec._registry)
    assert registry
    path=tmp_path/'actual-native-storage.json'
    store=storage(old,path,inputs)
    assert store.flush(old)
    new=OT208Machine(inputs[0],profile)
    restored=storage(new,path,inputs)
    assert restored.restore(new)
    assert new.instruction_clock()==new.device_clock()==0
    assert bytes(new.flash_bus.baseline)==bytes(old.flash_bus.baseline)
    assert new.security.nvram_codec._registry==registry
    assert new.security.nvram_codec._paths==old.security.nvram_codec._paths
    for offset,size in new.flash.erase_sectors:
        assert new.read(new.flash_bus.base+offset,size)==bytes(old.flash_bus.baseline[offset:offset+size])
    record=next(iter(registry.values()));provenance=dict(record.provenance)
    fields,source=metadata(record.ciphertext,action='read',basename=provenance['basename'],
        seed=record.seed,record_size=provenance['record_size'],count=1)
    operation=new.security.nvram_codec.begin_native_call(fields,record.ciphertext,provenance=source)
    assert operation.output_bytes==record.plaintext
    finish(new.security.nvram_codec,operation)
    assert not restored.flush(new)
