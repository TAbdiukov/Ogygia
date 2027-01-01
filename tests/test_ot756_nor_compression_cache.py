"""Host compression reuse cannot weaken per-operation NOR durability.

Synthetic NOR fixtures authorize an explicit all-FF image only in tests. The
independent golden document specifies the zlib encoding and container fields.
The separate standard-state check uses the real external image and no guest run.
"""
import base64
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile
import zlib

import pytest
from unicorn.arm_const import UC_ARM_REG_CP_REG

from ot756 import flash as module
from ot756.flash import (BASE, SECTOR_SIZE, SECTOR_COUNT, FACTORY_START, FACTORY_SLOT_SIZE,
                         FACTORY_SLOTS, PROGRAM_TICKS, ERASE_TICKS, POLICY)
from phoneemu.errors import Trap
from phoneemu.savestates import CP15,export_context,load_state,save_state
from test_ot756_flash import synthetic_flash,unlock,program  # noqa:F401
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401


COMPRESS=zlib.compress


def architecture(machine):
    result=export_context(machine.cpu.save())
    result['cp15']={name:machine.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return result


def canonical_bytes(flash,sectors=None,*,level=2):
    sectors=flash.sectors if sectors is None else sectors
    document=dict(format='ot756.nor-deltas',version=2,policy=POLICY,
        firmware_sha256=flash.firmware_sha256,base=BASE,sector_size=SECTOR_SIZE,
        sector_count=SECTOR_COUNT,factory_slots=dict(base=FACTORY_START,size=FACTORY_SLOT_SIZE,
        count=FACTORY_SLOTS),sectors=[dict(index=i,
        zlib=base64.b64encode(COMPRESS(data,level)).decode('ascii')) for i,data in sorted(sectors.items())])
    return json.dumps(document,separators=(',',':')).encode('utf-8')


def commit(flash,index=0,offset=0,value=0x1234):
    address=BASE+index*SECTOR_SIZE+offset
    before=flash.completed_operations
    unlock(flash,BASE+index*SECTOR_SIZE)
    program(flash,address,value)
    assert flash.pending is not None and flash.pending['kind']=='program'
    flash.advance(PROGRAM_TICKS)
    assert flash.pending is None and flash.completed_operations==before+1 and flash.status==0x80


def count_compression(monkeypatch):
    calls=[]
    def compress(data,*args,**kwargs):
        calls.append(data)
        return COMPRESS(data,*args,**kwargs)
    monkeypatch.setattr(module.zlib,'compress',compress)
    return calls


def test_only_changed_sector_recompresses_but_every_completion_syncs_and_replaces(
        synthetic_flash,tmp_path,monkeypatch):
    f=synthetic_flash(tmp_path/'cached.nv');calls=count_compression(monkeypatch)
    fsync,replace=module.os.fsync,module.os.replace
    durable=[]
    def sync(fd):durable.append('fsync');return fsync(fd)
    def publish(src,dst):durable.append('replace');return replace(src,dst)
    monkeypatch.setattr(module.os,'fsync',sync);monkeypatch.setattr(module.os,'replace',publish)
    for i in range(3):
        commit(f,i)
        assert len(calls)==i+1  # Previously 1+2+3 compressions for these commits.
        assert f.path.read_bytes()==canonical_bytes(f)
    kept={i:f.sectors[i] for i in (1,2)}
    saved_records={i:f._compressed_sectors[i][2] for i in kept}
    commit(f,0,2,0x0033)
    assert len(calls)==4 and all(f.sectors[i] is data for i,data in kept.items())
    assert all(f._compressed_sectors[i][2] is record for i,record in saved_records.items())
    assert durable==['fsync','replace']*4 and f.completed_operations==4
    assert f.path.read_bytes()==canonical_bytes(f)
    assert set(f._compressed_sectors)==set(f.sectors)
    assert all(entry[0] is f.sectors[i] for i,entry in f._compressed_sectors.items())


def test_identical_program_still_durably_completes_without_changing_disk_format(
        synthetic_flash,tmp_path,monkeypatch):
    f=synthetic_flash(tmp_path/'same.nv');commit(f)
    before=f.path.read_bytes();calls=count_compression(monkeypatch)
    fsync=module.os.fsync;syncs=[]
    def sync(fd):syncs.append(fd);return fsync(fd)
    monkeypatch.setattr(module.os,'fsync',sync)
    commit(f)
    assert f.completed_operations==2 and len(syncs)==1
    assert not calls and f.path.read_bytes()==before==canonical_bytes(f)


def test_first_commit_creates_missing_storage_directory(synthetic_flash, tmp_path):
    path = tmp_path/'storage'/'phone.nv'
    f = synthetic_flash(path)
    commit(f)
    assert path.read_bytes() == canonical_bytes(f)
    assert list(path.parent.iterdir()) == [path]


def test_erased_baseline_sector_is_evicted_without_recompressing_unchanged_sectors(
        synthetic_flash,tmp_path,monkeypatch):
    f=synthetic_flash(tmp_path/'evict.nv');commit(f,0);commit(f,1)
    calls=count_compression(monkeypatch)
    address=BASE+SECTOR_SIZE
    f.write(address,2,0x20);f.write(address,2,0xD0);f.advance(ERASE_TICKS)
    assert set(f.sectors)==set(f._compressed_sectors)=={0}
    assert not calls and f.completed_operations==3
    assert f.path.read_bytes()==canonical_bytes(f)
    for offset in range(2,22,2):
        prior=f.sectors[0];commit(f,0,offset,0x0011)
        assert len(f._compressed_sectors)==1
        assert f._compressed_sectors[0][0] is f.sectors[0]
        assert all(entry[0] is not prior for entry in f._compressed_sectors.values())


def test_document_preview_is_pure_and_mutable_sources_never_use_immutable_cache(
        synthetic_flash,tmp_path,monkeypatch):
    f=synthetic_flash(tmp_path/'preview.nv');commit(f)
    cache=f._compressed_sectors;old=f.path.read_bytes();calls=count_compression(monkeypatch)
    current=f.sectors[0]
    f._document({0:current});assert not calls
    mutable=bytearray(current);mutable[3]=0
    first=f._document({0:mutable})
    mutable[4]=0
    second=f._document({0:mutable})
    assert first!=second and len(calls)==2
    assert f._compressed_sectors is cache and cache[0][0] is current
    assert f.path.read_bytes()==old and f.sectors[0] is current


@pytest.mark.parametrize('stage',('compress','serialise','write','flush','fsync','replace'))
def test_failed_persistence_keeps_cache_disk_and_completion_unpublished(
        synthetic_flash,tmp_path,monkeypatch,stage):
    f=synthetic_flash(tmp_path/'failure.nv');commit(f,0);commit(f,1)
    original_file=f.path.read_bytes();cache=f._compressed_sectors
    entries=dict(cache);program(f,BASE+2,0x0033);before=deepcopy(f.snapshot())
    def fail(*args,**kwargs):
        if stage=='compress':raise zlib.error('controlled compression failure')
        raise OSError('controlled persistence failure')
    with monkeypatch.context() as patch:
        if stage=='compress':patch.setattr(module.zlib,'compress',fail)
        elif stage=='serialise':patch.setattr(module,'_compact_json',fail)
        elif stage in ('write','flush'):
            create = module.tempfile.NamedTemporaryFile
            def broken_stream(*args,**kwargs):
                stream = create(*args,**kwargs)
                if stage == 'write':
                    write = stream.write
                    def partial(payload):
                        write(payload[:len(payload)//2])
                        fail()
                    stream.write = partial
                else:
                    stream.flush = fail
                return stream
            patch.setattr(module.tempfile,'NamedTemporaryFile',broken_stream)
        else:patch.setattr(module.os,stage,fail)
        with pytest.raises(zlib.error if stage=='compress' else Trap):
            f.advance(PROGRAM_TICKS)
    expected=deepcopy(before);expected['elapsed_ticks']+=PROGRAM_TICKS
    expected['pending']['remaining']=0  # Existing failure/retry contract is retained.
    assert f.snapshot()==expected and f._compressed_sectors is cache and cache==entries
    assert f.path.read_bytes()==original_file and not list(tmp_path.glob('*.tmp'))
    f.advance(0)  # The already-due operation retries persistence without extra guest time.
    assert f.completed_operations==before['completed_operations']+1 and f.pending is None
    assert f.path.read_bytes()==canonical_bytes(f)
    assert all(entry[0] is f.sectors[i] for i,entry in f._compressed_sectors.items())


def test_virtual_reset_keeps_committed_identity_and_valid_restore_rebuilds_lazily(
        synthetic_flash,tmp_path,monkeypatch):
    f=synthetic_flash(tmp_path/'restore.nv');commit(f,0);commit(f,1)
    cache=f._compressed_sectors;disk=f.path.read_bytes();calls=count_compression(monkeypatch)
    f.reset();f._document(f.sectors)
    assert f._compressed_sectors is cache and not calls and f.path.read_bytes()==disk
    saved=f.snapshot();bad=deepcopy(saved);bad['policy']='foreign'
    with pytest.raises(ValueError):f.restore(bad)
    assert f.snapshot()==saved and f._compressed_sectors is cache
    f.restore(saved)
    assert f.snapshot()==saved and f._compressed_sectors=={} and f.path.read_bytes()==disk
    commit(f,0,2,0x0033)
    assert len(calls)==2 and f.path.read_bytes()==canonical_bytes(f)


def test_memory_only_and_read_only_persistence_do_not_warm_or_publish_cache(
        synthetic_flash,tmp_path,monkeypatch):
    f=synthetic_flash();calls=count_compression(monkeypatch);commit(f)
    assert f.completed_operations==1 and f._compressed_sectors=={} and not calls
    readonly=synthetic_flash(tmp_path/'readonly.nv',read_only=True)
    before=readonly.snapshot()
    with pytest.raises(Trap,match='read-only'):readonly._persist(f.sectors)
    assert readonly.snapshot()==before and readonly._compressed_sectors=={} and not calls
    assert not readonly.path.exists()


def test_new_host_process_reopens_identical_deltas_with_an_empty_host_cache(
        synthetic_flash,tmp_path):
    f=synthetic_flash(tmp_path/'new-process.nv');commit(f,0);commit(f,2,2,0x0022)
    disk=f.path.read_bytes();assert disk==canonical_bytes(f)
    script='''import json,sys
from ot756 import flash as m
m.validate_image=lambda raw:None
f=m.NorFlash(bytes([255])*0x1000000,sys.argv[1])
print(json.dumps(dict(first=f.read(m.BASE,2),second=f.read(m.BASE+2*m.SECTOR_SIZE+2,2),
    sectors=sorted(f.sectors),cache_empty=f._compressed_sectors=={},pending=f.pending)))
'''
    env=dict(os.environ)
    env['PYTHONPATH']=str(Path(module.__file__).resolve().parents[1])+os.pathsep+env.get('PYTHONPATH','')
    result=subprocess.run([sys.executable,'-c',script,str(f.path)],env=env,
                          capture_output=True,text=True,timeout=30,check=True)
    assert json.loads(result.stdout)==dict(first=0x1234,second=0x22,sectors=[0,2],cache_empty=True,pending=None)
    assert f.path.read_bytes()==disk


@pytest.mark.parametrize('version', (1, 2))
def test_older_default_compression_backing_can_be_reopened_and_updated(synthetic_flash, tmp_path, version):
    path = tmp_path / 'previous.nv'
    sector = b'\x34\x12' + b'\xff' * (SECTOR_SIZE - 2)
    old = json.loads(canonical_bytes(synthetic_flash(), {0: sector}, level=zlib.Z_DEFAULT_COMPRESSION))
    if version == 1:
        old.pop('factory_slots')
        old.update(version=1, policy=module.PREVIOUS_POLICY)
    path.write_text(json.dumps(old), encoding='utf-8')

    reopened = synthetic_flash(path)
    assert reopened.sectors == {0: sector}
    commit(reopened, offset=2, value=0x0022)
    assert path.read_bytes() == canonical_bytes(reopened)
    assert synthetic_flash(path).read(BASE, 4) == 0x00221234


def test_standard_state_excludes_poisoned_host_cache_and_restores_guest_bytes_only(
        controlled_library,tmp_path):
    m=controlled_library;f=m.flash;f.read_only=False
    # Derive legal zero-only program values from both untouched ARRAY words.
    # The second halfword remains unchanged until the replacement's commit.
    old_first,old_second=f.read(BASE,2),f.read(BASE+2,2)
    commit(f,0,value=old_first&0x1234)
    before=architecture(m),f.snapshot()
    # A deliberately invalid host-only string cannot become a persisted field
    # or survive replacement reconstruction; no guest state is altered here.
    f._compressed_sectors={0:(f.sectors[0],'HOST_ONLY_POISONED_COMPRESSION_CACHE')}
    old_cache=f._compressed_sectors
    path=tmp_path/'CONTROLLED-host-cache-excluded.ppst';save_state(m,path)
    with zipfile.ZipFile(path) as archive:
        raw=archive.read('manifest.json');manifest=json.loads(raw)
    node=next(n for n in manifest['graph']['nodes'] if n.get('cls')=='ot756.flash.NorFlash')
    assert '_compressed_sectors' not in node['attrs'] and b'HOST_ONLY_POISONED' not in raw
    restored=load_state(m,path)
    assert restored is not m and restored.flash._compressed_sectors=={}
    assert (architecture(restored),restored.flash.snapshot())==before
    assert f._compressed_sectors is old_cache and (architecture(m),f.snapshot())==before
    commit(restored.flash,0,2,old_second&0x0033)
    assert restored.flash.path.read_bytes()==canonical_bytes(restored.flash)
    assert f._compressed_sectors is old_cache and f.snapshot()==before[1]
