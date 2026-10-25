"""Fresh scalar validation only; controlled IRQ records are not phone boot.

The busy-loop comparison executes every original LDRH/LSLS/BPL instruction.
Its setup/housekeeping prerequisites use the existing declared component fixture.
"""
from copy import deepcopy
from dataclasses import replace
import json
from types import SimpleNamespace
import zipfile

import pytest

from ot756 import clock_history as native
from ot756 import frame_clock as f
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from phoneemu.savestates import export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import (clock,due,first_status,retire,handler,protected,
                                    STATUS,POLL,HANDLER_SP,STACK,SIZE,INTERRUPTED)


@pytest.fixture
def validator():
    value = native.get_validator()
    if value is None:pytest.skip('Optional OT756 clock-history companion unavailable')
    return value


@pytest.fixture
def retired(clock,validator):
    for _ in range(3):due(clock);first_status(clock);retire(clock)
    assert native.accepts(clock.board.frame_clock)
    return clock


def outcome(c,monkeypatch,enabled,validator):
    with monkeypatch.context() as patch:
        patch.setattr(native,'get_validator',lambda:validator if enabled else None)
        try:c._structure()
        except Trap as error:return str(error)
    return None


def equivalent(m,monkeypatch,validator,*,valid):
    c=m.board.frame_clock;before=protected(m)
    slow=outcome(c,monkeypatch,False,validator)
    assert protected(m)==before
    fast=outcome(c,monkeypatch,True,validator)
    assert protected(m)==before and fast==slow
    assert (fast is None)==valid


@pytest.mark.parametrize('kind',('flat','bootstrap','nested','nested-bootstrap'))
def test_fresh_full_scan_matches_python_for_each_retired_geometry(retired,monkeypatch,validator,kind):
    c=retired.board.frame_clock;r=c.history[-1]
    if 'nested'in kind:r.update(irq_depth=2,sp=HANDLER_SP-0x34)
    if 'bootstrap'in kind:r.update(stack_kind='bootstrap',stack_base=0x26CC,stack_size=0x400,interrupted_sp=0x2A80)
    assert native.accepts(c)
    equivalent(retired,monkeypatch,validator,valid=True)


def test_benchmark_status_reports_actual_calls_without_saved_fields(retired,validator):
    c=retired.board.frame_clock;fields=set(vars(c));before=protected(retired)
    first=native.status();assert native.accepts(c);after=native.snapshot()
    assert after['abi']==1 and after['policy']=='native-fresh-retired-history-v1'
    assert after['calls']==first['calls']+1 and after['accepted']==first['accepted']+1
    assert after['declined']==first['declined'] and after['path']==str(validator.path)
    assert set(vars(c))==fields and protected(retired)==before


CHANGES = (
    ('generation',0),('tcb',0x1A3D),('stack_kind','other'),('stack_base',0x2FFFE00),
    ('stack_size',0),('interrupted_sp',STACK+SIZE-0x30),('sp',HANDLER_SP-4),
    ('first_ticks',0),('first_epoch',0),('retired_ticks',0),('retired_epoch',0),
    ('status_first',0),('status_final',0),('status_final',float(0x8000)),
    ('generation',True),('sp',float(HANDLER_SP)),('stack_size',-1),
    ('first_ticks',1<<100),('irq_depth',1),('irq_depth',256),('irq_depth',2.0),
)


@pytest.mark.parametrize('key,value',CHANGES)
def test_each_mutated_row_is_rechecked_and_keeps_original_trap(retired,monkeypatch,validator,key,value):
    c=retired.board.frame_clock
    assert native.accepts(c)  # A successful earlier call must authorize nothing later.
    c.history[-1][key]=value
    assert not native.accepts(c)
    equivalent(retired,monkeypatch,validator,valid=False)


@pytest.mark.parametrize('change',('extra','missing','dict-subclass','bootstrap-bounds','nested-unaligned',
                                  'nested-outside','overlap-time','overlap-epoch'))
def test_schema_geometry_and_cross_row_order_keep_python_failure(retired,monkeypatch,validator,change):
    c=retired.board.frame_clock;r=c.history[-1]
    if change=='extra':r['extra']=0
    elif change=='missing':r.pop('status_final')
    elif change=='dict-subclass':
        class Custom(dict):pass
        c.history[-1]=Custom(r)
    elif change=='bootstrap-bounds':r['stack_kind']='bootstrap'
    elif change=='nested-unaligned':r.update(irq_depth=2,sp=HANDLER_SP-0x35)
    elif change=='nested-outside':r.update(irq_depth=19,sp=f.IRQ_WORKSPACE_LOW+0x48)
    elif change=='overlap-time':r['first_ticks']=c.history[-2]['retired_ticks']-1
    elif change=='overlap-epoch':r['first_epoch']=c.history[-2]['retired_epoch']-1
    assert not native.accepts(c)
    equivalent(retired,monkeypatch,validator,valid=False)


def test_every_row_and_current_mapping_is_revalidated_without_guest_reads(retired,monkeypatch,validator):
    c=retired.board.frame_clock
    assert native.accepts(c)
    retired.memory.descriptors[:]=[replace(r,permissions='rx') if r.base<=STACK<r.base+r.size else r
                                     for r in retired.memory.descriptors]
    assert not native.accepts(c)
    equivalent(retired,monkeypatch,validator,valid=False)


@pytest.mark.parametrize('custom',('ram','frame-sp','descriptor'))
def test_custom_ownership_methods_and_descriptors_retain_python_path(retired,monkeypatch,validator,custom):
    c=retired.board.frame_clock;calls=[]
    if custom=='descriptor':
        retired.memory.descriptors[:]=[SimpleNamespace(**vars(r)) for r in retired.memory.descriptors]
    else:
        name='_ram' if custom=='ram' else '_frame_sp';original=getattr(f.Source1PeriodicClock,name)
        def observe(self,*args):calls.append(args);return original(self,*args)
        monkeypatch.setattr(f.Source1PeriodicClock,name,observe)
    assert not native.accepts(c)
    equivalent(retired,monkeypatch,validator,valid=True)
    if custom!='descriptor':assert calls


@pytest.mark.parametrize('custom',('profile','grid-function','clock-access'))
def test_custom_timebase_accessors_retain_every_original_python_call(retired,monkeypatch,validator,custom):
    c=retired.board.frame_clock;calls=[]
    if custom=='profile':
        values=vars(retired.profile).copy()
        class Profile:
            def __getattribute__(self,name):
                if name=='virtual_frame_timebase':calls.append(name)
                return object.__getattribute__(self,name)
        profile=Profile();profile.__dict__.update(values);retired.profile=profile
    elif custom=='grid-function':
        from ot756 import time_grid
        original=time_grid.corrected
        def observed(profile):calls.append(profile);return original(profile)
        monkeypatch.setattr(time_grid,'corrected',observed)
    else:
        def access(self,name):
            if name=='last_ticks':calls.append(name)
            return object.__getattribute__(self,name)
        monkeypatch.setattr(f.Source1PeriodicClock,'__getattribute__',access)
    assert not native.accepts(c)
    before=protected(retired)
    assert outcome(c,monkeypatch,False,validator) is None
    slow_calls=list(calls);calls.clear()
    assert outcome(c,monkeypatch,True,validator) is None
    assert calls==slow_calls and calls and protected(retired)==before


def test_arbitrary_precision_valid_history_falls_back_without_truncation(retired,monkeypatch,validator):
    c=retired.board.frame_clock;delta=1<<80
    c.last_ticks+=delta;c.last_epoch+=delta;c.next_due+=delta
    c.arm['ticks']+=delta;c.arm['epoch']+=delta
    for r in c.history:
        for key in ('first_ticks','first_epoch','retired_ticks','retired_epoch'):r[key]+=delta
    assert not native.accepts(c)
    equivalent(retired,monkeypatch,validator,valid=True)


@pytest.mark.parametrize('edge',('small-r8','copy-overflow'))
def test_unsigned_edge_inputs_decline_to_python_arbitrary_integer_rules(retired,monkeypatch,validator,edge):
    c=retired.board.frame_clock
    if edge=='small-r8':monkeypatch.setattr(f,'DISPATCH_R8',0)
    else:
        from ot756 import machine
        monkeypatch.setattr(machine,'COPY_RANGES',machine.COPY_RANGES+(((1<<64)-1,0,2),))
    assert not native.accepts(c)
    equivalent(retired,monkeypatch,validator,valid=True)


def test_full32_row_history_scans_middle_rows_after_warming(clock,validator,monkeypatch):
    for _ in range(35):due(clock);first_status(clock);retire(clock)
    c=clock.board.frame_clock
    assert len(c.history)==32 and c.history[0]['generation']==4 and native.accepts(c)
    before=protected(clock)
    with monkeypatch.context() as patch:
        patch.setattr(clock,'read',lambda *args:pytest.fail('Retired history reread expired guest frames'))
        c._structure();c._structure()
    assert protected(clock)==before
    c.history[15]['status_final']=1
    equivalent(clock,monkeypatch,validator,valid=False)


def test_native_declines_foreign_dictionary_keys_before_invoking_equality(retired,validator):
    class Foreign:
        def __hash__(self):return hash('status_final')
        def __eq__(self,other):pytest.fail('Native validation invoked foreign equality')
    c=retired.board.frame_clock;r=c.history[-1]
    r.pop('status_final');r[Foreign()]=0x8000
    assert not native.accepts(c)


def test_native_busy_loop_keeps_every_instruction_read_and_complete_saved_state(retired,validator,monkeypatch,tmp_path):
    m=retired;due(m);first_status(m);handler(m,poll=True,reset_frame=False)
    # The component-only FIRST fixture declares PUSH/shadow housekeeping but
    # has not run the ARM dispatcher's in-service mask store. Keep the actual
    # pending cause and I-clear CPU while declaring that native prerequisite.
    assert m.board.interrupts.causes&2 and m.cpu.cpsr&0x80==0
    m.board.interrupts.mask|=2
    assert m.board.interrupts.causes&2 and not m.board.interrupts.pending_irq
    irq_entries=m.irq_entries
    start=tmp_path/'CONTROLLED-before-poll.ppst';save_state(m,start)
    before_work=(m.instruction_entries,m.board.timers.elapsed_ticks,m.board.timers.epochs)
    with monkeypatch.context() as patch:
        patch.setattr(native,'get_validator',lambda:None)
        m.cpu.run(300)
        slow=save_state(m,tmp_path/'python.ppst')
    slow_cpu=export_context(m.cpu.save(),m.cpu)
    clone=load_state(m,start);original=validator.validate;reads=[]
    def scan(*args):reads.append(len(args[0]));return original(*args)
    with monkeypatch.context() as patch:
        patch.setattr(validator,'validate',scan)
        clone.cpu.run(300)
    assert len(reads)==100 and all(n==3 for n in reads)
    assert clone.instruction_entries-before_work[0]==300
    assert clone.irq_entries==m.irq_entries==irq_entries
    assert (clone.board.timers.elapsed_ticks,clone.board.timers.epochs)==before_work[1:]
    assert clone.cpu.reg(15)==POLL and clone.board.frame_clock.phase=='ack-pending'
    assert export_context(clone.cpu.save(),clone.cpu)==slow_cpu
    fast=save_state(clone,tmp_path/'native.ppst')
    assert {k:v for k,v in fast.items() if k!='created_utc'}=={k:v for k,v in slow.items() if k!='created_utc'}
    with zipfile.ZipFile(tmp_path/'python.ppst') as a,zipfile.ZipFile(tmp_path/'native.ppst') as b:
        assert all(a.read(name)==b.read(name) for name in slow['blobs'])


@pytest.mark.parametrize('changed',('root','code'))
def test_native_history_success_does_not_replace_live_owner_or_code_guards(retired,validator,changed):
    m=retired;c=m.board.frame_clock;assert native.accepts(c)
    due(m);first_status(m);handler(m,poll=True,reset_frame=False)
    if changed=='root':m.w32(0x3C3F8,0)
    else:m.write(0x16E34,bytes((m.read(0x16E34,1)[0]^1,)))
    before=protected(m)
    with pytest.raises(Trap):m.board.read(STATUS,2)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('abi-bool','library-size-bool','source'))
def test_optional_loader_rejects_stale_or_malformed_metadata(validator,tmp_path,changed):
    path=tmp_path/native.DLL_NAME;path.write_bytes(validator.path.read_bytes())
    metadata=deepcopy(validator.metadata)
    if changed=='abi-bool':metadata['abi']=True
    elif changed=='library-size-bool':metadata['library_bytes']=True
    else:metadata['source_sha256']='0'*64
    path.with_name(native.METADATA_NAME).write_text(json.dumps(metadata))
    with pytest.raises(ValueError):native.Validator(path)


def test_missing_or_non_cpython_helper_retains_original_validator(monkeypatch,tmp_path):
    native.get_validator.cache_clear()
    try:
        monkeypatch.setenv('OT756_CLOCK_HISTORY_LIBRARY',str(tmp_path/'absent.dll'))
        assert native.get_validator() is None
        native.get_validator.cache_clear()
        monkeypatch.setattr(native,'sys',SimpleNamespace(implementation=SimpleNamespace(name='pypy')))
        assert native.get_validator() is None
    finally:native.get_validator.cache_clear()


@pytest.mark.parametrize('indicator',('config','abiflags'))
def test_free_threaded_python_never_loads_the_gil_abi_companion(monkeypatch,indicator):
    native.get_validator.cache_clear()
    try:
        monkeypatch.setattr(native,'Validator',lambda *args:pytest.fail('Free-threaded ABI loaded companion'))
        if indicator=='config':monkeypatch.setattr(native.sysconfig,'get_config_var',lambda key:1)
        else:monkeypatch.setattr(native.sys,'abiflags','t',raising=False)
        assert native.get_validator() is None
    finally:native.get_validator.cache_clear()
