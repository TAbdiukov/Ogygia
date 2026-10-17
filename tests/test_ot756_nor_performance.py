"""OT756 batching bytes/register-query contracts; no boot/FPS claim."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from ot756.flash import BASE, BANK_SIZE, SECTOR_SIZE, VOLUME_END
from ot756.flash_execute import FlashExecute, EXEC_BASE, EXEC_END, MODES
from phoneemu.errors import Trap
from test_ot756_flash import synthetic_flash  # noqa: F401
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import (controlled_library, enter, architectural_state,
    assert_success_preserves_call_state, DESTINATION, set_nor_blocker)  # noqa: F401


@pytest.mark.parametrize('offset,size', ((0,1),(3,17),(SECTOR_SIZE-3,11),
    (2*SECTOR_SIZE-5,2*SECTOR_SIZE+19),(VOLUME_END-BASE-3,11),(BANK_SIZE-19,19)))
def test_array_span_matches_old_byte_oracle_across_baseline_modified_and_protected_boundaries(
        synthetic_flash, offset, size):
    # Pure device fixture, never an authorized external firmware image.
    baseline = bytes(range(256))*((2*BANK_SIZE)//256)
    flash = synthetic_flash(baseline=baseline)
    for sector,value in ((0,0x19),(1,0xA3),(3,0x5C)):
        flash.sectors[sector] = bytes([value])*SECTOR_SIZE
    address = BASE+offset
    expected = bytes(flash.read(address+i,1) for i in range(size))
    before = flash.snapshot()
    assert flash.read_array_bytes(address,size) == expected
    assert flash.snapshot() == before


@pytest.mark.parametrize('address,size', ((BASE,0),(BASE,-1),(BASE,True),(float(BASE),8),
    (BASE-1,1),(BASE+BANK_SIZE-3,4),(BASE, BANK_SIZE+1)))
def test_array_span_rejects_invalid_exact_extent_without_state_change(synthetic_flash,address,size):
    flash=synthetic_flash(); before=flash.snapshot()
    with pytest.raises(Trap):flash.read_array_bytes(address,size)
    assert flash.snapshot()==before


@pytest.mark.parametrize('changed', ('status','phase','phase-address','pending','suspended'))
def test_array_span_does_not_bypass_command_or_busy_semantics(synthetic_flash,changed):
    flash=synthetic_flash()
    if changed=='status':flash.mode='status'; flash.status_address=BASE
    elif changed=='phase':flash.phase='program'
    elif changed=='phase-address':flash.phase_address=BASE
    else:flash.pending={'suspended':changed=='suspended'}
    before=flash.snapshot()
    with pytest.raises(Trap):flash.read_array_bytes(BASE,8)
    assert flash.snapshot()==before


def test_rom_import_batches_owned_bytes_without_bus_clock_history_or_abi_change(controlled_library,monkeypatch):
    machine=controlled_library; flash=machine.flash
    address=BASE+SECTOR_SIZE-3; size=19
    flash.sectors[1]=b'Q'*SECTOR_SIZE
    expected=bytes(flash.read(address+i,1) for i in range(size))
    before=(flash.snapshot(),machine.board.interrupts.snapshot(),deepcopy(machine.board.transactions),
        machine.board.timers.elapsed_ticks,machine.board.timers.epochs)
    calls=[]; span=flash.read_array_bytes
    def owned_span(source,count):
        calls.append((source,count)); return span(source,count)
    monkeypatch.setattr(flash,'read_array_bytes',owned_span)
    def forbidden(*args):pytest.fail('Batched import must not use per-byte/device mutation path')
    for method in ('read','write','advance','_persist'):monkeypatch.setattr(flash,method,forbidden)
    site=enter(machine,'copy8',source=address,count=size)
    assert_success_preserves_call_state(machine,site)
    assert calls==[(address,size)]
    assert machine.read(DESTINATION-1,size+2)==b'G'+expected+b'G'
    assert (flash.snapshot(),machine.board.interrupts.snapshot(),machine.board.transactions,
        machine.board.timers.elapsed_ticks,machine.board.timers.epochs)==before
    assert machine.rom_library.history[-1]['size']==size


@pytest.mark.parametrize('blocker', ('status','program-phase','program-pending','erase-suspended',
    'bus-write','owner','foreign-owner'))
def test_batched_import_retains_prepare_finish_foreign_owner_checks(controlled_library,blocker):
    machine=controlled_library; site=enter(machine,'copy8',source=BASE,count=19)
    prepared=machine.rom_library.prepare(site,2)
    set_nor_blocker(machine,blocker)
    before=(architectural_state(machine),machine.read(DESTINATION,19),machine.flash.snapshot(),
        deepcopy(machine.rom_library.summary()))
    with pytest.raises(Trap):machine.rom_library.apply(prepared)
    assert (architectural_state(machine),machine.read(DESTINATION,19),machine.flash.snapshot(),
        machine.rom_library.summary())==before


def test_bulk_source_failure_cannot_publish_partial_destination_or_success(controlled_library,monkeypatch):
    machine=controlled_library; site=enter(machine,'copy8',source=BASE,count=19)
    prepared=machine.rom_library.prepare(site,2)
    before=(architectural_state(machine),machine.read(DESTINATION,19),machine.flash.snapshot(),
        deepcopy(machine.rom_library.summary()))
    def failed(*args):raise Trap('controlled ARRAY-span failure')
    monkeypatch.setattr(machine.flash,'read_array_bytes',failed)
    with pytest.raises(Trap,match='controlled ARRAY-span failure'):machine.rom_library.apply(prepared)
    assert (architectural_state(machine),machine.read(DESTINATION,19),machine.flash.snapshot(),
        machine.rom_library.summary())==before


@pytest.mark.parametrize('malformed', (b'short', bytearray(SECTOR_SIZE)))
def test_late_malformed_sector_cannot_publish_an_earlier_valid_span(controlled_library,malformed):
    machine=controlled_library
    # The first three bytes can be assembled, but the following committed
    # sector is invalid. The import must publish no prefix or success result.
    machine.flash.sectors[1]=malformed
    site=enter(machine,'copy8',source=BASE+SECTOR_SIZE-3,count=11)
    prepared=machine.rom_library.prepare(site,2)
    before=(architectural_state(machine),machine.read(DESTINATION,19),
        machine.flash.snapshot(),deepcopy(machine.rom_library.summary()))
    with pytest.raises(Trap,match='invalid committed sector'):
        machine.rom_library.apply(prepared)
    assert (architectural_state(machine),machine.read(DESTINATION,19),
        machine.flash.snapshot(),machine.rom_library.summary())==before


def fetch_fixture(cpsr):
    class CPU:
        cpsr_reads=0
        @property
        def cpsr(self):self.cpsr_reads+=1; return cpsr
        def reg(self,index):pytest.fail('Fetch success must not query unused PC/LR/SP')
    cpu=CPU(); reads=[]
    class UC:
        def mem_read(self,address,width):reads.append((address,width)); return b'\x4D'*width
        def emu_stop(self):pass
    uc=UC()
    machine=SimpleNamespace(cpu=cpu,pending=None,uc=uc)
    contexts=[]
    def context():
        contexts.append(True)
        return dict(pc=EXEC_BASE,cpsr=cpsr,mode=cpsr&31,state='Thumb' if cpsr&32 else 'ARM',lr=0,sp=0)
    machine.context=context
    view=FlashExecute.__new__(FlashExecute)
    view.machine=machine; view._canonical=b'\x4D'*BANK_SIZE
    view._pending=[]; view._ram_pending={}; view._retry=None
    view._idle=lambda:None  # Separate existing image/ARRAY tests exercise this guard.
    return view,uc,cpu,reads,contexts


@pytest.mark.parametrize('mode',sorted(MODES))
@pytest.mark.parametrize('thumb,width', ((False,4),(True,2),(True,4)))
def test_fetch_reads_only_cpsr_but_still_checks_actual_instruction_bytes(mode,thumb,width):
    view,uc,cpu,reads,contexts=fetch_fixture(mode|(0x20 if thumb else 0))
    view._fetch(uc,EXEC_BASE,width,None)
    assert view.machine.pending is None and cpu.cpsr_reads==1
    assert reads==[(EXEC_BASE,width)] and contexts==[]


@pytest.mark.parametrize('address,width,cpsr', ((EXEC_BASE,2,0x13),(EXEC_BASE+1,2,0x33),
    (EXEC_BASE+2,4,0x13),(EXEC_END-2,4,0x33),(EXEC_BASE,4,0x16)))
def test_fetch_width_alignment_state_bounds_stay_strict(address,width,cpsr):
    view,uc,cpu,reads,contexts=fetch_fixture(cpsr)
    view._fetch(uc,address,width,None)
    assert view.machine.pending[0]=='trap' and cpu.cpsr_reads==1 and contexts
    assert reads==[]


def test_fetch_does_not_drop_current_opcode_tamper_check():
    view,uc,cpu,reads,contexts=fetch_fixture(0x33)
    uc.mem_read=lambda address,width:b'\0'*width
    view._fetch(uc,EXEC_BASE,2,None)
    assert view.machine.pending[0]=='trap' and 'instruction bytes changed' in view.machine.pending[1]
    assert cpu.cpsr_reads==1 and contexts
