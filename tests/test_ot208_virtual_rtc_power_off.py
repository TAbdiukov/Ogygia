"""Actual native final-command evidence; isolated virtual-board actuator tests."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.shutdown_lifecycle import PDN2,BBPU
from ot208.virtual_rtc_power_off import VirtualRTCPowerOff,CUT_PC
from phoneemu.errors import Trap
from phoneemu.savestates import load_state


@pytest.fixture(scope='module')
def actual():
    firmware,state=(os.environ.get(k)for k in('OT208_UNLOCKED_FIRMWARE','OT208_RTC_POWER_OFF_STATE'))
    if not firmware or not state:pytest.skip('external unlocked image and genuine native post-BBPU archive required')
    state=Path(state);profile=OT208Profile(**json.loads(state.with_name('diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(firmware,profile),state)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(227402971,551763803,CUT_PC)
    return m


@pytest.fixture
def f(actual):
    m=actual
    f=SimpleNamespace(image=bytearray(m.firmware.data),low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        flags=m.cpu.cpsr,life=deepcopy(m.native_shutdown_lifecycle.snapshot()),rtc=deepcopy(m.rtc.snapshot()),
        storage=deepcopy(m.shutdown_storage_status()),instruction=m.instruction_clock(),tick=m.device_clock())
    # These are copied actual owner views, explicitly isolated test callbacks.
    # No native receipt, status word, or device output is reconstructed.
    def read(address,size):
        for base,source in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(source):return bytes(source[address-base:address-base+size])
        pytest.fail('power-cut proof attempted MMIO or undeclared memory')
    f.args=dict(memory_read=read,registers=lambda n:f.regs[n],cpsr=lambda:f.flags,
        lifecycle_snapshot=lambda:f.life,rtc_snapshot=lambda:f.rtc,storage_snapshot=lambda:f.storage,
        instruction_clock=lambda:f.instruction,device_clock=lambda:f.tick)
    f.owner=VirtualRTCPowerOff(m.firmware.data,enabled=True,**f.args)
    return f


def test_actual_command_can_select_one_virtual_cut_without_mutating_any_guest_or_owner(f):
    before=deepcopy((f.regs,f.flags,f.life,f.rtc,f.storage,f.instruction,f.tick,bytes(f.low),bytes(f.sram),bytes(f.image)))
    assert f.owner.observe_instruction(CUT_PC)is True
    assert f.owner.powered_off and f.owner.snapshot()['power_off_events']==1
    assert f.owner.snapshot()['hardware_replies_guest_writes_irqs_and_storage_flushes']==0
    assert f.owner.snapshot()['receipt']['device_tick']==551763803
    assert before==(f.regs,f.flags,f.life,f.rtc,f.storage,f.instruction,f.tick,bytes(f.low),bytes(f.sram),bytes(f.image))
    f.owner.validate_state()
    copied=f.owner.snapshot();copied['receipt']['registers'][0]=0
    assert f.owner.snapshot()['receipt']['registers'][0]==BBPU


def test_strict_default_never_reads_callbacks_or_issues_a_cut(f):
    def forbidden(*a):pytest.fail('disabled actuator consulted current owners')
    owner=VirtualRTCPowerOff(bytes(f.image),**{name:forbidden for name in f.args})
    assert owner.observe_instruction(CUT_PC)is False
    assert not owner.powered_off and owner.snapshot()['power_off_events']==0
    owner.validate_state()


def test_unrelated_pc_is_not_an_off_event(f):
    assert f.owner.observe_instruction(CUT_PC+2)is False
    assert not f.owner.powered_off


@pytest.mark.parametrize('bad',['width','bool-width','pc-register','register','flags','tick','bool-tick',
    'instruction','bool-instruction','code','frame','task','request','missing-call','reordered-call',
    'raw-call','missing-command','command-width','command-before','command-value','command-tick',
    'command-hash','rtc-chain','rtc-key','rtc-live','storage-pending','storage-volume','storage-counter',
    'predriver-storage','command-transaction','current-transaction','lifecycle-pending'])
def test_unproved_final_boundary_never_changes_the_board_state(f,bad):
    width=2
    if bad=='width':width=4
    elif bad=='bool-width':width=True
    elif bad=='pc-register':f.regs[15]+=2
    elif bad=='register':f.regs[1]^=1
    elif bad=='flags':f.flags^=0x20000000
    elif bad=='tick':f.tick+=1
    elif bad=='bool-tick':f.tick=True
    elif bad=='instruction':f.instruction=f.tick+1
    elif bad=='bool-instruction':f.instruction=True
    elif bad=='code':f.image[CUT_PC-0x08000000]^=1
    elif bad=='frame':f.low[f.regs[13]]^=1
    elif bad=='task':f.low[f.life['task']['address']+0x10]^=1
    elif bad=='request':f.low[0x96A3D]=0
    elif bad=='missing-call':f.life['calls'].pop(2)
    elif bad=='reordered-call':f.life['calls'][2],f.life['calls'][3]=f.life['calls'][3],f.life['calls'][2]
    elif bad=='raw-call':f.life['calls'][2]['raw_return_r0']=0
    elif bad=='missing-command':f.life['accepted_rtc_commands'].pop()
    elif bad.startswith('command-'):
        k={'command-width':'width','command-before':'before_word','command-value':'value',
            'command-tick':'device_tick','command-hash':'preceding_calls_sha256'}.get(bad)
        if bad=='command-transaction':f.life['accepted_rtc_commands'][1]['storage']['device_transaction_pending']=False
        else:f.life['accepted_rtc_commands'][1][k]=0 if bad!='command-hash'else '0'*64
    elif bad=='rtc-chain':f.life['accepted_rtc_commands'][1]['before_rtc_sha256']='0'*64
    elif bad=='rtc-key':f.rtc['registers'][0x80210050]=0
    elif bad=='rtc-live':f.rtc['registers'][BBPU]^=1
    elif bad=='storage-pending':f.storage['codec_pending']=True
    elif bad=='storage-volume':f.storage['fs_volume_sha256']='0'*64
    elif bad=='storage-counter':f.storage['nor_program_requests']+=1
    elif bad=='predriver-storage':f.life['calls'][-2]['storage']['nor_program_requests']+=1
    elif bad=='current-transaction':f.storage['device_transaction_pending']=True
    else:f.life['pending_rtc_preflight']=True
    before=f.owner.snapshot()
    with pytest.raises(Trap):f.owner.observe_instruction(CUT_PC,width=width)
    assert f.owner.snapshot()==before and not f.owner.powered_off


def test_a_second_observation_cannot_issue_or_replay_another_cut(f):
    assert f.owner.observe_instruction(CUT_PC)
    before=f.owner.snapshot()
    with pytest.raises(Trap):f.owner.observe_instruction(CUT_PC)
    assert f.owner.snapshot()==before


@pytest.mark.parametrize('bad',['receipt','enabled','clock','register','rtc','storage','parent'])
def test_closed_power_off_state_requires_the_unchanged_boundary_and_sources(f,bad):
    assert f.owner.observe_instruction(CUT_PC)
    if bad=='receipt':f.owner._receipt['native_commands_sha256']='0'*64
    elif bad=='enabled':f.owner.enabled=False
    elif bad=='clock':f.tick+=1
    elif bad=='register':f.regs[0]=0
    elif bad=='rtc':f.rtc['registers'][PDN2]=0
    elif bad=='storage':f.storage['nor_program_requests']+=1
    else:f.life['calls'][2]['raw_return_r0']=0
    with pytest.raises(ValueError):f.owner.validate_state()
