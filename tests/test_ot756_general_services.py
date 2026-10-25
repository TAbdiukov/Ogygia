"""General stored services, unsafe bus refusals, and exact old-core restoration."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256

from ot756_sound_state_helpers import before_sound_variants

import pytest

from test_ot756_mailbox_rx_state import project_legacy_window
from ot756_sim_state_helpers import legacy_projection

from ot756 import state
from ot756.board import PIN_MODE
from phoneemu.errors import Trap
from phoneemu.savestates import _identity, _json, _matches_identity, load_state
from test_ot756_clock_control import clock_board  # noqa:F401
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library, architectural_state  # noqa:F401
from test_ot756_mailbox_rx_state import capture, write_fixture,before_gif_configuration


@pytest.mark.parametrize('cpsr', (0x10,0x11,0x12,0x13,0x17,0x1B,0x1F,0x33))
def test_stored_registers_are_available_without_callers_or_clocks(clock_board,cpsr):
    b=clock_board;m=b.machine;m.pc=0x3100000;m.cpsr=cpsr
    addresses=(0x06000000,0x06000004,0x06000808,0x0600604C,0x06002000,0x06008004,0x06000810,0x0600E02C)
    before=b.timers.elapsed_ticks,b.interrupts.snapshot()
    for address in addresses:
        if address!=0x06000004:assert b.read(address,2)==0 and address not in b.configuration
        b.write(address,2,0xFFFF)
        assert b.read(address,2)==0xFFFF
    b.write(PIN_MODE,2,0x4A5A)
    assert b.read(PIN_MODE,2)==0x4A5A
    b.validate_state()
    assert (b.timers.elapsed_ticks,b.interrupts.snapshot())==before
    assert b.requested_clock_mask==0


@pytest.mark.parametrize('write',(False,True))
@pytest.mark.parametrize('conflict',('foreign','fragmented','pending'))
def test_configuration_refuses_conflicting_transactions_before_mutation(clock_board,write,conflict):
    b=clock_board;m=b.machine;address=0x06000004
    m.device_transaction=(b.timers,address,address+2) if conflict=='foreign' else (b,address,address+4)
    if conflict=='pending':m.device_transaction=None;m.pending=('stop','fixture')
    before=deepcopy(b.configuration),b.requested_clock_mask,b.timers.elapsed_ticks,b.interrupts.snapshot()
    with pytest.raises(Trap,match='conflicting transaction'):
        if write:b.write(address,2,123)
        else:b.read(address,2)
    assert (b.configuration,b.requested_clock_mask,b.timers.elapsed_ticks,b.interrupts.snapshot())==before


def test_only_exact_architectural_store_lease_can_update_configuration(clock_board):
    b=clock_board;m=b.machine;address=0x06002000
    m.device_transaction=(b,address,address+2)
    b.write(address,2,0xBCDE)
    assert b.configuration[address]==0xBCDE and m.device_transaction==(b,address,address+2)
    with pytest.raises(Trap,match='conflicting transaction'):b.read(address,2)
    m.device_transaction=None
    assert b.read(address,2)==0xBCDE
    for address in (0x06002034,0x06008054,0x0600E008):
        with pytest.raises(Trap):b.read(address,2)


@pytest.mark.parametrize('available',(False,True))
def test_only_complete_previous_core_policy_is_admitted(controlled_library,available):
    m=controlled_library;m.profile=replace(m.profile,virtual_external_port=available)
    current=state.configuration(m);variants=before_sound_variants(m)
    assert variants[-1] == state._before_bank2_configuration(current)
    variants = variants[:-1]  # Exact historical catalog; one explicit new predecessor follows it.
    previous=before_gif_configuration(m);previous.update(state._QUEUED_ACK_OLD_POLICIES);previous.update(state._MAILBOX_RX_POLICIES);previous.update(state._PRE_GENERAL_POLICIES)
    assert previous in variants and len(variants)==(18 if available else 29)
    identity=_identity(m,state)
    assert _matches_identity(m,state,dict(identity,configuration_sha256=sha256(_json(previous)).hexdigest()))
    for key,value in state._PRE_GENERAL_POLICIES.items():
        mixed=deepcopy(current);mixed[key]=value
        assert not _matches_identity(m,state,dict(identity,configuration_sha256=sha256(_json(mixed)).hexdigest()))
    foreign=deepcopy(previous);foreign['profile']['virtual_external_port']=not available
    assert not _matches_identity(m,state,dict(identity,configuration_sha256=sha256(_json(foreign)).hexdigest()))


def test_previous_core_archive_loads_without_changing_guest_state(controlled_library,tmp_path):
    m=controlled_library
    manifest,blobs=capture(m,tmp_path/'current.ppst')
    legacy_projection(m,manifest)
    from test_ot756_mailbox_rx_state import remove_pristine_transport
    remove_pristine_transport(manifest['graph'])
    previous=before_gif_configuration(m);previous.update(state._QUEUED_ACK_OLD_POLICIES);previous.update(state._MAILBOX_RX_POLICIES);previous.update(state._PRE_GENERAL_POLICIES)
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()
    project_legacy_window(manifest['graph'])
    path=tmp_path/'CONTROLLED-previous-core.ppst';write_fixture(path,manifest,blobs)
    before=architectural_state(m),deepcopy(m.board.configuration),m.flash.snapshot(),m.read(0x50000,64)
    restored=load_state(m,path)
    assert restored is not m
    assert (architectural_state(restored),restored.board.configuration,restored.flash.snapshot(),restored.read(0x50000,64))==before
    assert (architectural_state(m),m.board.configuration,m.flash.snapshot(),m.read(0x50000,64))==before
