"""Future SIM DMA ownership must not intercept reset-idle STOP/ACK stores."""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest

from ot208.dma_idle import DMAIdleStatus
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.sim_dma import SIMDMAChannel,START,ACK
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_sim_later_select import stop_at


@pytest.fixture(scope='module')
def firmware():
    p=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not p:pytest.skip('external unlocked image required')
    return p


@pytest.fixture(scope='module')
def image(firmware):return load_unlocked(firmware)[0].data


@pytest.fixture
def f(image):
    # Deliberate owner/callback doubles. These do not mint a native request.
    def forbidden(*a,**k):pytest.fail('future DMA owner queried a proof or moved data for an idle control')
    owner=SIMDMAChannel(image,memory_read=forbidden,registers=forbidden,
        card_snapshot=forbidden,idle_snapshot=forbidden,clock=forbidden,
        card_transmit=forbidden,on_start=forbidden,byte_delay=forbidden,
        receive_port=forbidden,memory_write=forbidden,enabled=True)
    return owner,DMAIdleStatus()


def route(f,address=START,width=4,value=0,pc=0x08187C48):
    owner,idle=f
    if owner.write_override(address,width,value,pc=pc,sp=0x24724):return True
    return idle.write_override(address,width,value)


def test_original_quiet_stores_reach_existing_idle_owner_without_creating_a_transfer(f):
    owner,idle=f;before=owner.snapshot()
    assert route(f) and route(f,address=ACK,value=0x8000,pc=0x08187C4E)
    assert owner.snapshot()==before and owner._records==owner._completed==[]
    assert owner._active is owner._pending is None
    assert idle.quiet_stop_writes==idle.quiet_ack_writes==1 and not idle.quiet_stop_pending
    assert idle.accepted_dma_starts==0 and idle.known_quiet is True


@pytest.mark.parametrize('width,value',[(2,0),(1,0),(8,0),(True,0),(4,False),(4,1),(4,0xFFFF)])
def test_delegation_keeps_wrong_widths_and_nonquiet_values_diagnostic(f,width,value):
    owner,idle=f;before=owner.snapshot()
    with pytest.raises(Trap):route(f,width=width,value=value)
    assert owner.snapshot()==before and idle.accepted_dma_starts==0
    assert idle.quiet_stop_writes==idle.quiet_ack_writes==0 and not idle.quiet_stop_pending


def test_acknowledgement_still_requires_its_real_preceding_stop(f):
    with pytest.raises(Trap):route(f,address=ACK,value=0x8000,pc=0x08187C4E)
    assert f[1].quiet_ack_writes==0


def test_delegation_cannot_revive_retired_idle_authority(f):
    owner,idle=f;idle.record_external_transfer_start()
    before=owner.snapshot()
    with pytest.raises(Trap):route(f)
    assert owner.snapshot()==before and idle.accepted_dma_starts==1 and idle.known_quiet is False


def test_quiet_control_delegation_does_not_authorize_a_start_register_read(f):
    owner,idle=f
    assert owner.read_override(START,4,pc=0x08187C48,sp=0x24724)is None
    with pytest.raises(Trap):idle.read_override(START,4)
    assert idle.quiet_stop_writes==idle.quiet_ack_writes==idle.accepted_dma_starts==0


def test_transfer_start_is_not_delegated_to_reset_idle(f):
    owner,idle=f
    # A real transfer value still enters the complete native request guard.
    # With no native context it is rejected before any data callback.
    observed=[]
    owner._regs=lambda n:(observed.append(n)or 0x08187C48)
    with pytest.raises(Trap):route(f,value=0x8000,pc=0x08187C48)
    assert observed==[15]
    assert idle.quiet_stop_writes==idle.quiet_ack_writes==idle.accepted_dma_starts==0
    assert owner._records==[] and owner._completed==[]


@pytest.fixture(scope='module')
def actual(firmware):
    name=os.environ.get('OT208_SIM_COLD_QUIET_RUN')
    if not name:pytest.skip('genuine fresh-reset pre-STOP archive required')
    run=Path(name);path=run/'cold-quiet.ppst'
    profile=OT208Profile(**json.loads((run/'cold-quiet-diagnostic.json').read_text())['settings'])
    return firmware,profile,path


def test_actual_native_cold_stop_ack_through_board_preserves_future_card_and_full_archive(actual,tmp_path):
    fw,profile,path=actual;m=load_state(OT208Machine(fw,profile),path)
    assert m.cpu.reg(15)==0x08187C48 and m.instruction_clock()==84397236
    assert m.virtual_sim_card._armed is False and m.virtual_sim_card._atr_events==0
    card=deepcopy(m.virtual_sim_card.snapshot());dma=deepcopy(m.sim_dma.snapshot())
    memory=m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000)
    stop_at(m,0x08187C50)
    assert m.instruction_clock()==84397240 and m.device_clock()==95922322
    assert m.virtual_sim_card.snapshot()==card and m.sim_dma.snapshot()==dma
    assert m.board.dma.quiet_stop_writes==m.board.dma.quiet_ack_writes==1
    assert m.board.dma.accepted_dma_starts==0 and m.board.dma.known_quiet is True
    assert memory==(m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000))
    target=tmp_path/'original-quiet-return.ppst';save_state(m,target)
    clone=load_state(OT208Machine(fw,profile),target)
    proof=compare(m,clone);assert proof['equal'],proof['differences']
