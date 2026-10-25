"""Controlled pre-card schema loads; no shipped archive is rewritten or replayed.

Each synthetic old archive starts from an actual current save with an untouched
new bank, then removes only that object, its empty dict and its Board attribute.
Original auxiliary initializer fragments establish reset, active and done states.
"""
from copy import deepcopy
from hashlib import sha256
import json
import zipfile

from ot756_sound_state_helpers import before_sound_variants

import pytest
from unicorn.arm_const import UC_ARM_REG_CP_REG

from test_ot756_mailbox_rx_state import project_legacy_window
from ot756_sim_state_helpers import legacy_projection

from ot756 import state
from phoneemu.savestates import (_identity, _json, CPU_FIELDS, StateGraph, CP15,
                                export_context, load_state, save_state)
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import remove_pristine_rx
from test_ot756_aux_serial_config import seed, stop


CARD = 'ot756.card_channel_config.CardChannelConfig'
CARD_KEY = 'card_channel_config_policy'
REGS = (0x0600C300, 0x0600C30C, 0x0600C310, 0x0600C31C, 0x06000008)


def object_node(graph, name):
    found = [n for n in graph['nodes'] if n.get('cls') == name]
    assert len(found) == 1
    return found[0]


def remove_pristine_card(graph):
    """Test-fixture schema projection only; never used by the production loader."""
    nodes = graph['nodes']
    board = object_node(graph, 'ot756.board.Board')['attrs']
    index = board.pop('card_channel_config')['ref']
    card = nodes[index]
    assert card['cls'] == CARD and set(card['attrs']) == {'machine', 'initialized', 'configuration'}
    assert card['attrs']['initialized'] is False
    config_index = card['attrs']['configuration']['ref']
    assert nodes[config_index] == dict(kind='dict', path=card['path'] + [['attr', 'configuration']], items=[])
    removed = {index, config_index}
    renumber = {old: new for new, old in enumerate(i for i in range(len(nodes)) if i not in removed)}
    graph['nodes'] = [n for i, n in enumerate(nodes) if i not in removed]
    def rewrite(value):
        if type(value) is dict:
            if set(value) == {'ref'}:
                assert value['ref'] not in removed
                value['ref'] = renumber[value['ref']]
            else:
                for item in value.values(): rewrite(item)
        elif type(value) is list:
            for item in value: rewrite(item)
    rewrite(graph)


def protected(machine):
    """All prior graph data, component blobs, backed memory and full banked CPU."""
    encoder = StateGraph(state)
    graph = encoder.capture(machine)
    # Drop only the independently proved pristine new SIM subtree first; it
    # legitimately contains a second reference to the existing bank.
    legacy_projection(machine,dict(graph=graph,identity={}))
    remove_pristine_card(graph)
    context=export_context(machine.cpu.save())
    context['cp15']={key:machine.uc.reg_read(UC_ARM_REG_CP_REG,reg) for key,reg in CP15.items()}
    return (context,
            deepcopy({key: getattr(machine.cpu, key) for key in CPU_FIELDS}), graph,
            {name: sha256(blob).hexdigest() for name, blob in encoder.blobs.items()},
            tuple((r.snapshot(), sha256(machine.read(r.base, r.size)).hexdigest())
                  for r in machine.memory.descriptors))


def capture(machine, path):
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        blobs = {name: archive.read(name) for name in archive.namelist() if name != 'manifest.json'}
    return manifest, blobs


def write_fixture(path, manifest, blobs):
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('manifest.json', _json(manifest))
        for name, blob in blobs.items(): archive.writestr(name, blob)


def pre_card_identity(machine, manifest):
    legacy_projection(machine,manifest)
    remove_pristine_rx(manifest['graph'])
    config = before_sound_variants(machine)[1]
    assert CARD_KEY not in config
    assert all(config[k] == value for k, value in state._MAILBOX_CURRENT_POLICIES.items())
    manifest['identity']['configuration_sha256'] = sha256(_json(config)).hexdigest()
    project_legacy_window(manifest['graph'])


@pytest.mark.parametrize('step, boundary', ((0, 0x03BB93A0), (2, 0x03BB93B2), (29, 0x03B3D768)))
def test_pre_card_reset_active_and_done_load_as_replacement_without_seeding(controlled_library, tmp_path, step, boundary):
    machine = seed(controlled_library)
    stop(machine, boundary)
    assert machine.board.aux_serial_config.step == step
    bank = machine.board.card_channel_config
    assert bank.initialized is False and bank.configuration == {}
    manifest, blobs = capture(machine, tmp_path / 'current.ppst')
    pre_card_identity(machine, manifest)
    remove_pristine_card(manifest['graph'])
    legacy = tmp_path / 'CONTROLLED-pre-card.ppst'
    write_fixture(legacy, manifest, blobs)
    before = protected(machine)
    restored = load_state(machine, legacy)
    assert restored is not machine and protected(restored) == before and protected(machine) == before
    assert restored.board.card_channel_config is not bank
    assert restored.board.card_channel_config.machine is restored
    assert restored.board.card_channel_config.initialized is False
    assert restored.board.card_channel_config.configuration == {}
    # The current resave records the new object explicitly without seeding it.
    current = tmp_path / 'normal-current-resave.ppst'
    saved = save_state(restored, current)
    assert saved['identity'] == _identity(restored, state)
    assert object_node(saved['graph'], CARD)['attrs']['initialized'] is False
    adopted = load_state(restored, current)
    assert adopted is not restored and protected(adopted) == before
    assert protected(restored) == before and protected(machine) == before


@pytest.mark.parametrize('changed', ('pre-card-presence', 'current-missing', 'foreign-policy',
    'bank-alias', 'machine-backref', 'missing-field', 'bool-register', 'unknown-register', 'orphan-component'))
def test_card_policy_schema_and_storage_reject_without_adopting_original(controlled_library, tmp_path, monkeypatch, changed):
    machine = controlled_library
    manifest, blobs = capture(machine, tmp_path / 'current.ppst')
    graph = manifest['graph']; nodes = graph['nodes']
    card = object_node(graph, CARD)['attrs']
    board = object_node(graph, 'ot756.board.Board')['attrs']
    if changed == 'pre-card-presence':
        pre_card_identity(machine, manifest)
    elif changed == 'current-missing':
        # Retain the still referenced object: the missing current Board field
        # itself must reject before replacement, not an editor's ref assertion.
        del board['card_channel_config']
    elif changed == 'foreign-policy':
        config = state.configuration(machine); config[CARD_KEY] = 'foreign-card-policy'
        manifest['identity']['configuration_sha256'] = sha256(_json(config)).hexdigest()
        monkeypatch.setattr(state, 'construct', lambda *args: pytest.fail('foreign policy reached construction'))
    elif changed == 'bank-alias':
        aux = object_node(graph, 'ot756.aux_serial_config.AuxSerialConfig')['attrs']
        card['configuration'] = deepcopy(aux['configuration'])
    elif changed == 'machine-backref':
        card['machine'] = deepcopy(object_node(graph, 'ot756.machine.OT756Machine')['attrs']['board'])
    elif changed == 'missing-field':
        del card['initialized']
    elif changed in ('bool-register', 'unknown-register'):
        card['initialized'] = True
        values = {address: 0 for address in REGS}
        if changed == 'bool-register': values[REGS[0]] = True
        else: values[0x0600C304] = values.pop(REGS[0])
        nodes[card['configuration']['ref']]['items'] = [[k, v] for k, v in values.items()]
    else:
        # An unreferenced component cannot hide behind pre-card metadata.
        del board['card_channel_config']
        pre_card_identity(machine, manifest)
    path = tmp_path / 'CONTROLLED-invalid.ppst'
    write_fixture(path, manifest, blobs)
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before
