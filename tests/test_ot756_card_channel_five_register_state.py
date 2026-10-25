"""Controlled four-to-five register compatibility; no live archive is rewritten.

Original Aux fragments establish historical active initializer states. Closed
old bank metadata is declared separately from the retained native current
configuration/reset route; only pristine new transport state is projected away.
"""
from copy import deepcopy
from hashlib import sha256

from ot756_sound_state_helpers import before_sound_variants

import pytest
from unicorn.arm_const import UC_ARM_REG_CP_REG

from test_ot756_mailbox_rx_state import project_legacy_window
from ot756_sim_state_helpers import legacy_projection,closed_metadata

from ot756 import state
from phoneemu.errors import Trap
from phoneemu.savestates import (_identity, _json, CPU_FIELDS, StateGraph, CP15,
                                export_context, load_state, save_state)
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import remove_pristine_rx
from test_ot756_aux_serial_config import seed, stop as stop_aux
from test_ot756_card_channel_config import enter, stop, RETURN
from test_ot756_card_channel_state import capture, write_fixture, object_node


CARD = 'ot756.card_channel_config.CardChannelConfig'
KEY = 'card_channel_config_policy'
OLD = 'ot756-native-card-channel-stored-bank-v1'
C30C = 0x0600C30C
OLD_REGS = {0x0600C300, 0x0600C310, 0x0600C31C, 0x06000008}


def protected(machine):
    encoder = StateGraph(state)
    graph = encoder.capture(machine)
    # Restoring the new scalar register may append its key after the saved four.
    # Canonicalize only this bank's scalar item order, retaining every value and
    # all other graph nodes, references, payloads and ordering unchanged.
    card = object_node(graph, CARD)['attrs']
    bank = graph['nodes'][card['configuration']['ref']]
    bank['items'] = sorted(bank['items'], key=lambda pair: pair[0])
    context=export_context(machine.cpu.save())
    context['cp15']={key:machine.uc.reg_read(UC_ARM_REG_CP_REG,reg) for key,reg in CP15.items()}
    return (context,
            deepcopy({key: getattr(machine.cpu, key) for key in CPU_FIELDS}), graph,
            {name: sha256(blob).hexdigest() for name, blob in encoder.blobs.items()},
            tuple((r.snapshot(), sha256(machine.read(r.base, r.size)).hexdigest())
                  for r in machine.memory.descriptors))


def old_four_identity(machine, manifest):
    configs = before_sound_variants(machine)
    assert configs[-1]==state._before_bank2_configuration(state.configuration(machine))
    configs=configs[:-1]  # Exact earlier catalog; prefix indices remain unchanged.
    # Exact historical prefix plus the complete preceding SIM-absent policy.
    assert len(configs) == 29 and configs[3][KEY] == OLD
    assert all(configs[3][k] == value for k, value in state._MAILBOX_CURRENT_POLICIES.items())
    legacy_projection(machine,manifest)
    remove_pristine_rx(manifest['graph'])
    manifest['identity']['configuration_sha256'] = sha256(_json(configs[3])).hexdigest()
    project_legacy_window(manifest['graph'])


def four_graph(manifest):
    attrs = object_node(manifest['graph'], CARD)['attrs']
    assert set(attrs) == {'machine', 'initialized', 'configuration'}
    bank = manifest['graph']['nodes'][attrs['configuration']['ref']]
    assert bank['kind'] == 'dict'
    if attrs['initialized']:
        assert len(bank['items']) == 5
        before = dict(bank['items'])
        assert set(before) == OLD_REGS | {C30C} and before[C30C] == 0xA000
        bank['items'] = [pair for pair in bank['items'] if pair[0] != C30C]
        assert dict(bank['items']) == {k: v for k, v in before.items() if k != C30C}
    else:
        assert bank['items'] == []
    return attrs, bank


def native_configured(machine):
    enter(machine); stop(machine, RETURN)
    assert machine.board.card_channel_config.initialized is True
    assert machine.board.card_channel_config.configuration[C30C] == 0xA000
    return machine


def configured(machine):
    # Explicit historical closed scalar bank, not a replayed native reset or
    # erased transport history. Keep the original native configuration route
    # independently below with its actual current SIM transport state.
    closed_metadata(machine)
    machine.board.card_channel_config.configuration[C30C]=0xA000
    assert machine.board.card_channel_transport.reset_generation==0
    assert not machine.board.card_channel_transport.history
    return machine


def test_current_native_configured_bank_keeps_actual_transport_across_replacement(controlled_library,tmp_path):
    machine=native_configured(controlled_library)
    transport=machine.board.card_channel_transport
    assert transport.powered and transport.reset_generation==1
    assert transport.reset_phase=='active' and not transport.card.inserted
    assert transport.pending is None and transport.event is None
    before=protected(machine);path=tmp_path/'CONTROLLED-current-native-bank.ppst'
    save_state(machine,path);restored=load_state(machine,path)
    assert restored is not machine and protected(restored)==before==protected(machine)
    assert restored.board.card_channel_config.configuration==machine.board.card_channel_config.configuration
    assert restored.board.card_channel_transport.history==transport.history


@pytest.mark.parametrize('phase', (0, 2, 29, 'initialized'))
def test_old_four_policy_loads_without_losing_live_values_or_seeding_dormant_bank(
        controlled_library, tmp_path, phase):
    machine = controlled_library
    if phase == 'initialized':
        configured(machine)
    else:
        seed(machine)
        stop_aux(machine, {0: 0x03BB93A0, 2: 0x03BB93B2, 29: 0x03B3D768}[phase])
        assert machine.board.aux_serial_config.step == phase
    old_values = dict(machine.board.card_channel_config.configuration)
    aux_values = dict(machine.board.aux_serial_config.configuration)
    manifest, blobs = capture(machine, tmp_path / 'current.ppst')
    four_graph(manifest); old_four_identity(machine, manifest)
    legacy = tmp_path / 'CONTROLLED-old-four.ppst'
    write_fixture(legacy, manifest, blobs)
    before = protected(machine)
    restored = load_state(machine, legacy)
    assert restored is not machine and protected(restored) == before and protected(machine) == before
    card = restored.board.card_channel_config
    assert card._restore_c30c is False
    assert restored.board.aux_serial_config.configuration == aux_values
    if phase == 'initialized':
        assert {k: card.configuration[k] for k in OLD_REGS} == {k: old_values[k] for k in OLD_REGS}
        assert card.configuration[C30C] == 0xA000
        assert card.configuration is not restored.board.aux_serial_config.configuration
        assert any(card.configuration[k] != aux_values[k] for k in OLD_REGS)
    else:
        assert card.initialized is False and card.configuration == {}
    current = tmp_path / 'normal-v2-resave.ppst'
    saved = save_state(restored, current)
    assert saved['identity'] == _identity(restored, state)
    assert set(object_node(saved['graph'], CARD)['attrs']) == {'machine', 'initialized', 'configuration'}
    adopted = load_state(restored, current)
    assert adopted is not restored and protected(adopted) == before
    assert adopted.board.card_channel_config._restore_c30c is False
    assert protected(restored) == before and protected(machine) == before


@pytest.mark.parametrize('changed', ('current-missing-fifth', 'old-has-five', 'old-aux-seed',
                                    'serialized-marker', 'extra-old-mailbox-combination'))
def test_four_register_compatibility_does_not_mask_current_or_foreign_corruption(
        controlled_library, tmp_path, monkeypatch, changed):
    machine = configured(controlled_library)
    manifest, blobs = capture(machine, tmp_path / 'current.ppst')
    if changed == 'current-missing-fifth':
        four_graph(manifest)  # Current identity must never fill an omitted key.
    else:
        old_four_identity(machine, manifest)
        if changed != 'old-has-five': four_graph(manifest)
        if changed == 'old-aux-seed':
            aux = object_node(manifest['graph'], 'ot756.aux_serial_config.AuxSerialConfig')['attrs']
            values = manifest['graph']['nodes'][aux['configuration']['ref']]['items']
            pair = next(pair for pair in values if pair[0] == C30C)
            assert pair[1] == 0xA000; pair[1] ^= 1
        elif changed == 'serialized-marker':
            object_node(manifest['graph'], CARD)['attrs']['_restore_c30c'] = True
        elif changed == 'extra-old-mailbox-combination':
            config = dict(before_sound_variants(machine)[3]); config.update(state._MAILBOX_OLD_POLICIES)
            manifest['identity']['configuration_sha256'] = sha256(_json(config)).hexdigest()
            project_legacy_window(manifest['graph'])
            monkeypatch.setattr(state, 'construct', lambda *args: pytest.fail('undeclared combination constructed'))
    path = tmp_path / 'CONTROLLED-invalid-four.ppst'
    write_fixture(path, manifest, blobs)
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before
    assert machine.board.card_channel_config._restore_c30c is False


def test_unconsumed_restore_marker_is_not_saveable_or_a_bus_permission(controlled_library, tmp_path):
    machine = configured(controlled_library)
    card = machine.board.card_channel_config
    before = protected(machine)
    card._restore_c30c = True  # Explicitly malformed host-only restore lifecycle.
    path = tmp_path / 'must-not-exist.ppst'
    with pytest.raises(ValueError): save_state(machine, path)
    with pytest.raises(ValueError): card.validate_state()
    with pytest.raises(Trap): card.read(0x06000008, 2)
    assert not path.exists() and protected(machine) == before
    assert card._restore_c30c is True  # A failed save never silently repairs it.
