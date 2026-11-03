"""New-reset TEST SIM data; never repair a paused undersized card.

Direct backend commands are explicitly protocol unit tests, not native reset
acceptance. Actual transport still has to run from a newly created phone.
"""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile,load_profile
from ot208.variant import load_unlocked
from ot208.virtual_sim_card import VirtualSIMCard,CARD_CONFIG,LEGACY_CARD_CONFIG,CARD_FILE_FIXTURE
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from phoneemu.sim_card import SimCard
from tests.ot208_state_comparison import compare
from tests.test_ot208_virtual_sim_no_atr import build_context
from tests.test_ot208_sim_later_select import stop_at


@pytest.fixture(scope='module')
def firmware():
    path=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:pytest.skip('external unlocked firmware required')
    return path


@pytest.fixture(scope='module')
def image(firmware):return load_unlocked(firmware)[0].data


@pytest.fixture
def owner(image):
    context=build_context(image)
    return VirtualSIMCard(image,enabled=False,**context['args'])


def test_new_reset_fixture_is_tagged_and_changes_only_bcch_geometry(owner):
    assert owner.card.config==CARD_CONFIG and CARD_CONFIG!=LEGACY_CARD_CONFIG
    assert owner.snapshot()['local_card_file_fixture']==CARD_FILE_FIXTURE
    legacy=SimCard(LEGACY_CARD_CONFIG)
    assert owner.card.files[0x6F74]==bytes(16) and legacy.files[0x6F74]==bytes(3)
    assert {k:v for k,v in owner.card.files.items()if k!=0x6F74}=={
        k:v for k,v in legacy.files.items()if k!=0x6F74}
    assert owner.card.transactions==owner.card.resets==owner._commands==owner._atr_events==0
    assert owner.next_deadline() is None
    owner.validate_state()


def test_shared_backend_and_other_phones_are_not_changed(owner):
    # The extra key is device-local metadata, not a new shared SimCard API.
    assert SimCard(CARD_CONFIG).files[0x6F74]==bytes(3)
    assert SimCard(LEGACY_CARD_CONFIG).config==LEGACY_CARD_CONFIG
    assert len(owner.card.files)==len(SimCard(LEGACY_CARD_CONFIG).files)


def test_new_backend_unit_returns_sixteen_actual_zero_bytes_and_reports_file_length(owner):
    card=owner.card
    assert card.command(bytes.fromhex('a0a4000002'),bytes.fromhex('6f74'))==bytes.fromhex('9f0f')
    descriptor=card.command(bytes.fromhex('a0c000000f'))
    assert descriptor[-2:]==bytes.fromhex('9000') and int.from_bytes(descriptor[2:4],'big')==16
    assert card.command(bytes.fromhex('a0b0000010'))==bytes(16)+bytes.fromhex('9000')
    assert card.read_files=={0x6F74:1}


def test_undersized_or_unknown_backend_data_never_becomes_padded_success(owner):
    assert owner.card.command(bytes.fromhex('a0a4000002'),bytes.fromhex('6f74'))==bytes.fromhex('9f0f')
    assert owner.card.command(bytes.fromhex('a0b0000011'))==bytes.fromhex('9402')
    assert owner.card.command(bytes.fromhex('a0a4000002'),bytes.fromhex('6fff'))==bytes.fromhex('9404')
    legacy=SimCard(LEGACY_CARD_CONFIG)
    assert legacy.command(bytes.fromhex('a0a4000002'),bytes.fromhex('6f74'))==bytes.fromhex('9f0f')
    assert legacy.command(bytes.fromhex('a0b0000010'))==bytes.fromhex('9402')


@pytest.mark.parametrize('bad',['legacy-sixteen','tagged-three','tagged-fifteen','tagged-seventeen',
    'missing','extra','bytearray','unknown-tag','missing-tag','config-bool','foreign-card'])
def test_geometry_requires_its_exact_label_and_does_not_resize_during_validation(owner,bad):
    if bad=='legacy-sixteen':owner.card.config=deepcopy(LEGACY_CARD_CONFIG)
    elif bad=='tagged-three':owner.card.files[0x6F74]=bytes(3)
    elif bad=='tagged-fifteen':owner.card.files[0x6F74]=bytes(15)
    elif bad=='tagged-seventeen':owner.card.files[0x6F74]=bytes(17)
    elif bad=='missing':owner.card.files.pop(0x6F74)
    elif bad=='extra':owner.card.files[0x6FFF]=bytes(1)
    elif bad=='bytearray':owner.card.files[0x6F74]=bytearray(16)
    elif bad=='unknown-tag':owner.card.config['ot208_file_fixture']='later'
    elif bad=='missing-tag':owner.card.config.pop('ot208_file_fixture')
    elif bad=='config-bool':owner.card.config['inserted']=1
    else:owner.card=None
    before=deepcopy(vars(owner.card))if owner.card is not None else None
    with pytest.raises(ValueError):owner.validate_state()
    assert (vars(owner.card)if owner.card is not None else None)==before


def test_legacy_backend_keeps_its_original_three_bytes_and_public_schema(owner):
    owner.card=SimCard(LEGACY_CARD_CONFIG)
    before=deepcopy(vars(owner.card));snapshot=owner.snapshot()
    owner.validate_state()
    assert vars(owner.card)==before and 'local_card_file_fixture'not in snapshot
    assert owner.snapshot()==snapshot


def test_complete_new_cold_archive_keeps_tag_geometry_and_zero_unspent_histories(firmware,tmp_path,monkeypatch):
    active=Path(__file__).resolve().parents[1]/'profiles/ot208-unlocked.toml'
    profile=load_profile(active,overrides=['sim_policy=virtual-card','sim_shutdown_policy=strict','sim_retry_policy=strict'])
    m=OT208Machine(firmware,profile)
    monkeypatch.setattr(OT208Machine,'run',lambda *a,**k:pytest.fail('cold fixture save/load executed firmware'))
    before=m.instruction_clock(),m.device_clock(),m.virtual_sim_card.snapshot()
    path=tmp_path/'new-bcch-cold.ppst';save_state(m,path)
    clone=load_state(OT208Machine(firmware,profile),path)
    proof=compare(m,clone);assert proof['equal'],proof['differences']
    assert clone.virtual_sim_card.card.files[0x6F74]==bytes(16)
    assert clone.virtual_sim_card.card.config==CARD_CONFIG
    assert clone.virtual_sim_card._commands==clone.virtual_sim_card._atr_events==0
    assert (m.instruction_clock(),m.device_clock(),m.virtual_sim_card.snapshot())==before


@pytest.fixture(scope='module')
def old_actual(firmware):
    run=os.environ.get('OT208_SIM_BCCH_OLD_RUN')
    if not run:pytest.skip('genuine legacy-card command44 pre-INS archive required')
    run=Path(run);path=run/'boundary.ppst';report=json.loads((run/'proof.json').read_text())
    assert report['error'] is None and report['source_changes']==[]
    assert sha256(path.read_bytes()).hexdigest()=='b48c3aa291292a6c2634999d384ee8ec7c672b5b8fdaeb6df1873dc3b55df1e9'
    profile=OT208Profile(**json.loads((run/'diagnostic.json').read_text())['settings'])
    return load_state(OT208Machine(firmware,profile),path),path,profile


def test_actual_paused_read_sixteen_remains_legacy_and_diagnostic(old_actual):
    m,path,profile=old_actual;card=m.virtual_sim_card
    assert m.cpu.reg(15)==0x081A94A6 and m.instruction_clock()==92440237
    assert card._commands==43 and card.card.selected==0x6F74 and card._tx==[0xA0,0xB0,0,0,16]
    assert card.card.config==LEGACY_CARD_CONFIG and card.card.files[0x6F74]==bytes(3)
    before=card.snapshot(),deepcopy(vars(card.card)),m.sim_dma.snapshot(),path.read_bytes()
    event=card._plan_t0(0xB0)
    assert event['payload']==b''and event['status']==(0x94,2)
    with pytest.raises(Trap):card._plan_later_receive(0xB0,pc=0x081A94A6,sp=m.cpu.reg(13),event=event)
    assert (card.snapshot(),vars(card.card),m.sim_dma.snapshot(),path.read_bytes())==before
    assert 'local_card_file_fixture'not in card.snapshot()


def test_legacy_actual_archive_normal_roundtrip_preserves_all_fortythree_transactions(old_actual,firmware,tmp_path):
    m,source,profile=old_actual;old=deepcopy(m.virtual_sim_card.card.files)
    path=tmp_path/'legacy-command44.ppst';save_state(m,path)
    clone=load_state(OT208Machine(firmware,profile),path)
    proof=compare(m,clone);assert proof['equal'],proof['differences']
    assert clone.virtual_sim_card.card.files==old and len(clone.sim_dma._completed)==43
    assert clone.virtual_sim_card.card.config==LEGACY_CARD_CONFIG
    assert clone.virtual_sim_card._commands==43 and 'local_card_file_fixture'not in clone.virtual_sim_card.snapshot()


def test_genuine_new_reset_executes_native_read16_and_preserves_all_old_receipts(firmware,tmp_path):
    value=os.environ.get('OT208_SIM_BCCH_FRESH_RUN')
    if not value:pytest.skip('genuine tagged-card reset and pre-BCCH INS checkpoint required')
    run=Path(value);path=run/'bcch-pre-ins.ppst'
    report=json.loads((run/'execution-source-manifest.json').read_text())
    assert report['starts_from_reset']is True and report['source_changes']==[]
    assert report['guest_patches']is report['reconstructed_history']is report['contacts_injected']is False
    assert sha256(path.read_bytes()).hexdigest()=='378c69a4b5029edaa4b07244cd6e31958c7c91de60273613ae47b098df5a99ca'
    profile=OT208Profile(**json.loads((run/'bcch-pre-ins-diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(firmware,profile),path)
    assert m.instruction_clock()==92440237 and m.virtual_sim_card._commands==43
    assert m.virtual_sim_card.card.config==CARD_CONFIG and m.virtual_sim_card.card.files[0x6F74]==bytes(16)
    old=deepcopy(m.sim_dma._completed);tokens=deepcopy(m.virtual_sim_card._dma_request['later_requests'])
    stop_at(m,0x08187C48,lambda:len(m.sim_dma._completed)==44)
    card=m.virtual_sim_card;request=card._dma_request['later_requests'][-1];transfer=m.sim_dma._completed[-1]
    assert card._commands==44 and request['command_serial']==44 and request['header']=='a0b0000010'
    assert request['phase']=='data-transferred' and request['transferred_bytes']==16
    assert request['planned_response']==request['transferred_payload']=='00'*16
    assert transfer['transfer_kind']=='receive' and transfer['byte_count']==16
    assert m.diagnostic_memory_read(transfer['destination_address'],16)==bytes(16)
    assert card._registers[0x80140068]==0x90 and card._registers[0x8014006C]==0
    assert card._dma_request['later_requests'][:-1]==tokens
    retained=deepcopy(m.sim_dma._completed[:-1])
    # Only the current command's later, genuinely observed RUN STOP/ACK is
    # appended to its preceding receipt. No old transfer is reset/replaced.
    for key in ('run_stop_pc','run_ack_pc','run_request_sha256'):
        retained[-1]['next_command_setup'].pop(key)
    assert retained==old
    target=tmp_path/'fresh-native-bcch16.ppst';save_state(m,target)
    clone=load_state(OT208Machine(firmware,profile),target)
    proof=compare(m,clone);assert proof['equal'],proof['differences']
