"""Observed speakerphone index2 MCU output; no physical audio result."""
from copy import deepcopy
import os
import struct

import pytest

from phoneemu.errors import Trap
from ot208 import dsp_audio_profile_copy as profile
from ot208 import dsp_runtime_audio_copy as audio
from tests.test_ot208_dsp_runtime_audio_copy import fixture, build_fixture
from tests.test_ot208_dsp_audio_profile_copy import configure, retained, SP


def speaker(f):
    configure(f)
    struct.pack_into('<3I', f['low'], SP, 2, 2, 2)
    for source, values in zip(profile._sources(2), f['profile_values']):
        struct.pack_into('<45H', f['low'], source, *values)
    return f


@pytest.fixture
def ready(fixture):
    return speaker(fixture)


def store(f, stage=0, index=0, **changes):
    args = profile._row(stage, index, f['profile_values'][stage][index], SP, 2)
    args.pop('stage'); args.pop('index'); args.update(changes)
    return f['model'].write_override(**args)


def finish(f):
    for stage in range(2):
        for index in range(45):
            assert store(f, stage, index)


def test_index2_keeps_initial90_and_overlays_only_actual_stores(ready):
    m = ready['model']; old = retained(ready); initial = dict(m.registers)
    assert store(ready)
    assert m._profile_copy['source_addresses'] == (0x62542, 0x6275E)
    assert m._profile_copy['initial_registers'] == initial and retained(ready) == old
    assert m.authored_word(audio.DESTINATIONS[0]) == ready['profile_values'][0][0]
    assert m.authored_word(audio.DESTINATIONS[0]+2) == initial[audio.DESTINATIONS[0]+2]
    m.validate_profile_copy()
    for n in range(1, 45): store(ready, 0, n)
    for n in range(45): store(ready, 1, n)
    m.validate_profile_copy()
    view = m.snapshot()['profile_copy']
    assert view['native_selection'] == 2 and view['source_indices'] == [2, 2]
    assert view['sources'] == [0x62542, 0x6275E] and view['complete'] is True
    assert m.total_writes == 90 and m.completed_copies == 1 and retained(ready) == old
    snapshot = m.snapshot(); snapshot['profile_copy']['accepted_stores'].clear()
    assert len(m._profile_copy['stores']) == 90
    m._read = lambda a, n: bytes(n)
    m.validate_profile_copy()  # Never reread an expired MED frame/configuration.


@pytest.mark.parametrize('bad', ['input-index', 'output-index', 'mixed-selection', 'future-selection',
    'source0', 'source1', 'old-frame', 'caller', 'bool-register', 'source-data'])
def test_index2_first_store_requires_matching_observed_selection_and_source(ready, bad):
    m=ready['model']; changes={}
    if bad=='input-index':struct.pack_into('<I',ready['low'],SP,1)
    elif bad=='output-index':struct.pack_into('<I',ready['low'],SP+4,1)
    elif bad=='mixed-selection':struct.pack_into('<I',ready['low'],SP+8,1)
    elif bad=='future-selection':struct.pack_into('<3I',ready['low'],SP,3,3,3)
    elif bad=='source0':changes['r0']=profile.PROFILE_SOURCES[0]+2
    elif bad=='source1':changes['r1']=profile.PROFILE_SOURCES[1]
    elif bad=='old-frame':ready['low'][SP:SP+12]=bytes(12)
    elif bad=='caller':ready['low'][SP+0x4C]^=1
    elif bad=='bool-register':changes['r2']=False
    else:ready['low'][profile._sources(2)[0]]^=1
    old=retained(ready),dict(m.registers)
    with pytest.raises(Trap):store(ready,**changes)
    assert m._profile_copy is None and (retained(ready),m.registers)==old


@pytest.mark.parametrize('bad', ['source-addresses', 'frame-selection', 'row-selection', 'drop-ledger'])
def test_index2_retained_history_cannot_be_relabelled_as_index1(ready,bad):
    m=ready['model'];finish(ready)
    if bad=='source-addresses':m._profile_copy['source_addresses']=profile.PROFILE_SOURCES
    elif bad=='frame-selection':
        frame=bytearray(m._profile_copy['frame']);struct.pack_into('<3I',frame,0,1,1,1);m._profile_copy['frame']=bytes(frame)
    elif bad=='row-selection':m._profile_copy['stores'][0]=profile._row(0,0,ready['profile_values'][0][0],SP)
    else:m._profile_copy=None
    with pytest.raises(ValueError):m.validate_profile_copy()


def test_one_profile_receipt_cannot_be_replaced_or_reset_for_later_copy(ready):
    m=ready['model'];finish(ready);original=deepcopy(m._profile_copy)
    with pytest.raises(Trap,match='later profile'):store(ready,index=1)
    assert m._profile_copy==original and m._profile_copies is None


def test_index1_snapshot_contract_is_unchanged(fixture):
    f=configure(fixture)
    from tests.test_ot208_dsp_audio_profile_copy import finish as initial_finish
    initial_finish(f);p=f['model'].snapshot()['profile_copy']
    assert p['native_selection']==1 and p['source_indices']==[1,1]
    assert p['sources']==list(profile.PROFILE_SOURCES)
    assert p['classification']=='CONFIRMED MCU index1 coefficient outputs; no DSP results or physical audio'
    assert p['current_map_scope']=='observed index1 stores overlay retained initial values; physical readback UNKNOWN'
    assert set(f['model']._profile_copy)==profile.KEYS


def test_original_native_helper_executes_observed_speaker_profile2():
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
    import unicorn.arm_const as arm
    from ot208.variant import load_unlocked
    path=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:pytest.skip('external unlocked image required for original profile2 helper')
    image=load_unlocked(path)[0].data;f=speaker(build_fixture(image));m=f['model'];old=retained(f)
    cpu=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    for base,size in ((0,0x100000),(0x08000000,0x400000),(0x58000000,0x1000),(0x68107000,0x1000)):
        cpu.mem_map(base,size)
    cpu.mem_write(0,bytes(f['low']));cpu.mem_write(0x08000000,image)
    for name,value in dict(R0=0x62542,R1=0x6275E,R4=2,R5=2,R6=2,R7=0x8330,SP=SP+16,LR=0x0819CD1F).items():
        cpu.reg_write(getattr(arm,'UC_ARM_REG_'+name),value)
    m._read=lambda a,n:f['tcb'].to_bytes(4,'little') if (a,n)==(0x40006594,4) else bytes(cpu.mem_read(a,n))
    reads=[];writes=[]
    def output(u,kind,address,width,value,user):
        writes.append((address,width,value))
        if audio.DSPRuntimeAudioCopy._stage(address) is not None:
            assert m.write_override(address,width,value,pc=u.reg_read(arm.UC_ARM_REG_PC),sp=u.reg_read(arm.UC_ARM_REG_SP),
                **{f'r{n}':u.reg_read(getattr(arm,f'UC_ARM_REG_R{n}'))for n in range(4)})
    cpu.hook_add(UC_HOOK_MEM_WRITE,output)
    cpu.hook_add(UC_HOOK_MEM_READ,lambda u,k,a,w,v,d:reads.append((a,w)),begin=0x68107000,end=0x68107FFF)
    cpu.emu_start(0x081854DC|1,0x0818551C,count=1000)
    assert getattr(cpu,'_hook_exception',None) is None and cpu.reg_read(arm.UC_ARM_REG_PC)==0x0818551C
    assert not reads and len(m._profile_copy['stores'])==90 and retained(f)==old
    assert [(a,w,v)for a,w,v in writes if a in (0x58000220,0x58000224)]==[(0x58000220,2,45),(0x58000224,2,45)]
    m.validate_profile_copy()
