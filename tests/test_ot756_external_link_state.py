"""Controlled external-link state/reset contracts, never native boot evidence.

The supported external image supplies real mappings and NOR backing. These
fixtures execute no guest instructions. Only synthetic archive metadata/graphs
are altered; no investigation archive or private runtime input is rewritten.
"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import zipfile

from ot756_sound_state_helpers import before_sound_variants

import pytest
from unicorn.arm_const import UC_ARM_REG_CP_REG

from ot756 import state
from ot756.external_link import ExternalLink, SOURCE, OWNER, STREAM, INDEX, DATA
from ot756.flash import BASE, PROGRAM_TICKS
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from phoneemu.savestates import (CP15, CPU_FIELDS, StateGraph, _json,
                                _matches_identity, export_context, load_state, save_state)
from ot756_sim_state_helpers import legacy_projection
from test_ot756_mailbox_rx_state import (before_gif_configuration,
    remove_pristine_transport, project_legacy_window)
from test_ot756_machine import firmware  # noqa: F401


RAM = 0x03000100
LINK_CLASS = 'ot756.external_link.ExternalLink'
PAGES = (STREAM, INDEX, DATA)


def cpu(machine):
    value = export_context(machine.cpu.save())
    value['cp15'] = {name: machine.uc.reg_read(UC_ARM_REG_CP_REG, register)
                     for name, register in CP15.items()}
    return value


def protected(machine):
    """Full banked CPU, graph/blobs, backed mappings and committed disk bytes."""
    encoder = StateGraph(state)
    graph = encoder.capture(machine)
    path = machine.flash.path
    return (cpu(machine), deepcopy({name: getattr(machine.cpu, name) for name in CPU_FIELDS}),
            graph, {name: sha256(data).hexdigest() for name, data in encoder.blobs.items()},
            tuple((region.snapshot(), sha256(machine.read(region.base, region.size)).hexdigest())
                  for region in machine.memory.descriptors),
            None if not path.exists() else sha256(path.read_bytes()).hexdigest())


def capture(machine, path):
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        return (json.loads(archive.read('manifest.json')),
                {name: archive.read(name) for name in archive.namelist() if name != 'manifest.json'})


def write_fixture(path, manifest, blobs):
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('manifest.json', _json(manifest))
        for name, data in blobs.items(): archive.writestr(name, data)


def node(manifest, name):
    found = [entry for entry in manifest['graph']['nodes'] if entry.get('cls') == name]
    assert len(found) == 1
    return found[0]


def mappings(machine):
    return {base: size for base, size, _ in machine.regions}


def commit_zero_word(machine):
    """Real NOR command protocol on test storage, not a fabricated sector map."""
    for value in (0xFF, 0x60, 0xD0, 0xFF, 0x40, 0):
        machine.flash.write(BASE, 2, value)
    machine.flash.advance(PROGRAM_TICKS)
    assert machine.flash.pending is None and machine.flash.completed_operations == 1
    machine.flash.write(BASE, 2, 0xFF)
    assert machine.flash.read(BASE, 2) == 0


@pytest.fixture
def phones(firmware, tmp_path):
    made = []
    def make(enabled, *, full_battery=True):
        machine = OT756Machine(firmware, OT756Profile(virtual_external_port=enabled,
                               virtual_full_battery=full_battery),
                               output=tmp_path/f'phone-{len(made)}', fresh=True)
        made.append(machine)
        return machine
    yield make
    for machine in made: state.dispose(machine)


@pytest.mark.parametrize('source_enabled', (False, True))
def test_opposite_profile_archive_rejects_before_construction_or_live_changes(
        phones, tmp_path, monkeypatch, source_enabled):
    source = phones(source_enabled)
    target = phones(not source_enabled)
    source.write(RAM, b'source archive')
    target.write(RAM, b'live sentinel!')
    commit_zero_word(target)
    archive = tmp_path/'opposite-profile.ppst'
    manifest, _ = capture(source, archive)
    assert manifest['identity']['configuration_sha256'] != sha256(_json(state.configuration(target))).hexdigest()
    before = protected(target)
    def forbidden(*args):
        pytest.fail('Opposite policy must reject before replacement construction')
    monkeypatch.setattr(state, 'construct', forbidden)
    with pytest.raises(ValueError, match='different device'):
        load_state(target, archive)
    assert protected(target) == before


def test_available_reset_archive_preserves_component_irq_owner_and_mapped_pages(phones, tmp_path):
    source = phones(True)
    source.write(RAM, b'owned reset-state sentinel')
    archive = tmp_path/'available-reset.ppst'
    manifest, _ = capture(source, archive)
    before = protected(source)
    restored = load_state(source, archive)
    try:
        assert restored is not source and protected(restored) == before
        assert restored.profile.virtual_external_port is True
        assert type(restored.board.external_link) is ExternalLink
        assert restored.board.external_link.machine is restored
        assert restored.board.external_port.machine is restored
        assert restored.board.external_link is not source.board.external_link
        assert restored.board.interrupts.owners[SOURCE] == OWNER
        assert not restored.board.interrupts.causes & (1 << SOURCE)
        assert all(mappings(restored).get(base) == 0x1000 for base in PAGES)
        assert mappings(restored) == mappings(source)
        assert restored.cpu.reg(15) == 0 and restored.cpu.cpsr == 0xD3
        assert restored.board.external_link.phase == 'reset'
        restored.board.external_link.validate_state()
        current, _ = capture(restored, tmp_path/'available-resaved.ppst')
        assert current['identity'] == manifest['identity']
        assert current['cpu'] == manifest['cpu']
        assert current['graph'] == manifest['graph']
        assert current['blobs'] == manifest['blobs']
        assert protected(source) == before
    finally:
        state.dispose(restored)


@pytest.mark.parametrize('changed', ('missing-attachment', 'missing-field',
                                     'aliased-component', 'aliased-containers',
                                     'foreign-machine', 'duplicate-owner'))
def test_available_archive_requires_explicit_unique_link_graph_without_live_changes(
        phones, tmp_path, changed):
    machine = phones(True)
    archive = tmp_path/'valid.ppst'
    manifest, blobs = capture(machine, archive)
    board = node(manifest, 'ot756.board.Board')['attrs']
    link_node = node(manifest, LINK_CLASS)
    link = link_node['attrs']
    if changed == 'missing-attachment':
        board.pop('external_link')
    elif changed == 'missing-field':
        link.pop('pending')
    elif changed == 'aliased-component':
        board['external_link'] = deepcopy(board['external_port'])
    elif changed == 'aliased-containers':
        link['pending'] = deepcopy(link['arguments'])
    elif changed == 'foreign-machine':
        link['machine'] = deepcopy(node(manifest, 'ot756.machine.OT756Machine')['attrs']['board'])
    else:
        manifest['graph']['nodes'].append(deepcopy(link_node))
    bad = tmp_path/'malformed.ppst'
    write_fixture(bad, manifest, blobs)
    before = protected(machine)
    with pytest.raises(ValueError):
        load_state(machine, bad)
    assert protected(machine) == before


@pytest.mark.parametrize('transient', ('pending-program', 'program-phase', 'ready-status'))
def test_profile_changing_reset_keeps_only_committed_nor_and_leaves_source_unchanged(
        phones, transient):
    source = phones(False)
    baseline_second = source.flash.read(BASE + 2, 2)
    commit_zero_word(source)
    committed = dict(source.flash.sectors)
    durable = source.flash.path.read_bytes()
    if transient == 'ready-status':
        source.flash.write(BASE, 2, 0x70)
    else:
        source.flash.write(BASE + 2, 2, 0x40)
        if transient == 'pending-program':
            source.flash.write(BASE + 2, 2, 0)
            source.flash.advance(1)
            assert source.flash.pending is not None
        else:
            assert source.flash.phase == 'program'
    source.cpu.set_reg(0, 0x12345678)
    source.write(RAM, b'controlled old RAM')
    source.board.keypad.set_contact(0, 1, True)
    source.board.timers.advance(9)
    before = protected(source)
    reset = source.reset(profile=replace(source.profile, virtual_external_port=True))
    try:
        assert reset is not source and reset.profile.virtual_external_port is True
        assert source.profile.virtual_external_port is False
        assert protected(source) == before
        assert reset.flash.sectors == committed and reset.flash.sectors is not source.flash.sectors
        assert reset.flash.path == source.flash.path and reset.flash.path.read_bytes() == durable
        assert reset.flash.read(BASE, 2) == 0 and reset.flash.read(BASE + 2, 2) == baseline_second
        assert reset.flash.mode == 'array' and reset.flash.status == 0x80
        assert reset.flash.pending is None and reset.flash.phase is None
        assert reset.flash.phase_address is None and reset.flash.status_address is None
        assert not reset.flash.unlocked
        assert reset.flash.elapsed_ticks == 0 and reset.flash.completed_operations == 0
        assert reset.cpu.reg(15) == 0 and reset.cpu.cpsr == 0xD3 and reset.cpu.reg(0) == 0
        assert reset.read(RAM, len(b'controlled old RAM')) == bytes(len(b'controlled old RAM'))
        assert not reset.remapped and not reset.milestones
        assert reset.pending is None and reset.device_transaction is None and reset.halted is None
        assert reset.quanta == reset.instruction_entries == reset.requested_instructions == reset.irq_entries == 0
        assert reset.board.timers.elapsed_ticks == reset.board.timers.epochs == 0
        assert reset.board.keypad.contacts == []
        assert reset.board.external_port.stage == 'reset' and reset.board.external_port.probe_count == 0
        assert reset.board.external_link.phase == 'reset'
        assert reset.board.interrupts.depth == 0 and reset.board.interrupts.causes == 0
        assert reset.board.interrupts.owners[SOURCE] == OWNER
        assert all(base not in mappings(source) and mappings(reset).get(base) == 0x1000 for base in PAGES)
        reset.board.external_link.validate_state()
    finally:
        state.dispose(reset)


def test_legacy_false_identity_without_new_profile_key_loads_and_resaves_current(
        phones, tmp_path):
    machine = phones(False, full_battery=False)
    machine.write(RAM, b'old-False metadata fixture')
    current = tmp_path/'current-false.ppst'
    manifest, blobs = capture(machine, current)
    original = deepcopy(manifest)
    # An omitted False option belongs to a complete historical composition,
    # not a current-policy graph with one profile key arbitrarily deleted.
    hybrid = deepcopy(state.configuration(machine))
    assert hybrid['profile'].pop('virtual_external_port') is False
    assert not _matches_identity(machine,state,dict(original['identity'],
        configuration_sha256=sha256(_json(hybrid)).hexdigest()))
    legacy_projection(machine,manifest)
    remove_pristine_transport(manifest['graph'])
    project_legacy_window(manifest['graph'])
    old_configuration = before_gif_configuration(machine)
    old_configuration.update(state._QUEUED_ACK_OLD_POLICIES)
    old_configuration.update(state._MAILBOX_RX_POLICIES)
    old_configuration.update(state._PRE_GENERAL_POLICIES)
    assert old_configuration['profile'].pop('virtual_external_port') is False
    assert 'external_link_policy' not in old_configuration
    assert old_configuration in before_sound_variants(machine)
    old_hash = sha256(_json(old_configuration)).hexdigest()
    assert old_hash != manifest['identity']['configuration_sha256']
    manifest['identity']['configuration_sha256'] = old_hash
    assert manifest['cpu'] == original['cpu']
    assert manifest['blobs'] == original['blobs']
    legacy = tmp_path/'synthetic-old-false.ppst'
    write_fixture(legacy, manifest, blobs)
    before = protected(machine)
    restored = load_state(machine, legacy)
    try:
        assert restored is not machine and protected(restored) == before
        assert restored.profile.virtual_external_port is False
        assert not hasattr(restored.board, 'external_link')
        assert SOURCE not in restored.board.interrupts.owners
        assert all(base not in mappings(restored) for base in PAGES)
        saved, _ = capture(restored, tmp_path/'current-again.ppst')
        assert saved['identity'] == original['identity']
        assert saved['cpu'] == original['cpu'] and saved['graph'] == original['graph']
        assert saved['blobs'] == original['blobs']
        assert protected(machine) == before
    finally:
        state.dispose(restored)
