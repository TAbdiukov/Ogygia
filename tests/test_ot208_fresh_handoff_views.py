"""Fresh, reduced handoff views preserve the full diagnostic projection.

Warm archives use the normal loader. Deliberately mutated component copies
below are isolated guard-test metadata, not observed runtime states or inputs.
"""
from copy import copy, deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208 import dsp_audio_configuration as audio_module
from ot208 import dsp_boot_peer as peer_module
from ot208 import dsp_configuration as configuration_module
from ot208 import opaque_dsp_word as opaque_module
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.sherif import KnownMCUSherif
from ot208.variant import UNLOCKED_IMAGE_SHA256, load_unlocked
from phoneemu.errors import Trap
from phoneemu.savestates import load_state


FIELDS = {
    'peer': ('firmware_sha256', 'phase', 'completed_control_exchange', 'consumed_patch_records',
             'chunk_ack_reads', 'post_ready_table_records', 'post_ready_table_applied',
             'post_ready_table_complete', 'post_ready_table_sha256'),
    'configuration': ('firmware_sha256', 'writes', 'expected_writes', 'complete', 'parent_writes',
                      'parent_expected_writes', 'parent_rmw_reads', 'parent_configuration_complete'),
    'audio': ('firmware_sha256', 'writes', 'expected_writes', 'complete', 'native_index'),
    'opaque': ('enabled', 'issued', 'sequence_pending', 'discarded_register_verified',
               'unknown_range', 'unknown_byte_mask'),
}


def owners(machine):
    return dict(peer=machine.board.dsp_peer, configuration=machine.board.dsp_configuration,
                audio=machine.board.dsp_audio_configuration, opaque=machine.opaque_dsp_word)


def projection(owner, name):
    full = owner.snapshot()
    return {key: full[key] for key in FIELDS[name]}


def ready(image, components, *, narrow):
    callbacks = {name + '_snapshot': (owner.readiness_snapshot if narrow else owner.snapshot)
                 for name, owner in components.items()}
    model = KnownMCUSherif(image, enabled=True, **callbacks,
                          peer_words=lambda: {}, configuration_words=lambda: {}, audio_words=lambda: {})
    return model


@pytest.fixture(scope='module')
def external():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    run = os.environ.get('OT208_NATIVE_STAR_ONE_RUN')
    if not firmware or not run:
        pytest.skip('external unlocked image and OT208_NATIVE_STAR_ONE_RUN archive are required')
    root = Path(run)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    profile = OT208Profile(**diagnostic['settings'])
    image = load_unlocked(firmware)[0].data
    assert sha256(image).hexdigest() == UNLOCKED_IMAGE_SHA256
    warm = load_state(OT208Machine(Path(firmware), profile), root / 'star-one.ppst')
    return SimpleNamespace(firmware=Path(firmware), image=image, profile=profile,
                           warm=warm, components=owners(warm))


@pytest.fixture
def isolated(external):
    # Component-only copies: CPU/guest memory are not imported or patched.
    result = {}
    for name, owner in external.components.items():
        clone = copy(owner)
        clone.__dict__ = {key: value if callable(value) else deepcopy(value)
                          for key, value in vars(owner).items()}
        result[name] = clone
    return result


def assert_projection(components):
    for name, owner in components.items():
        view = owner.readiness_snapshot()
        assert set(view) == set(FIELDS[name])
        assert view == projection(owner, name)


def test_real_reset_and_native_remap_keep_the_exact_fresh_projection(external):
    machine = OT208Machine(external.firmware, external.profile)
    assert machine.board.remap_state == 0
    assert_projection(owners(machine))
    for _ in range(10):
        assert machine.run(1, quantum=1000) == 'budget_exhausted'
        if machine.board.remap_state == 3:
            break
    assert machine.board.remap_state == 3 and machine.milestones['native_reset_window_copy']
    assert_projection(owners(machine))
    assert not ready(external.image, owners(machine), narrow=False)._ready()
    assert not ready(external.image, owners(machine), narrow=True)._ready()


def test_genuine_warm_archive_projection_and_readiness_match_without_guest_changes(external):
    machine = external.warm
    before = (machine.cpu.snapshot(), machine.instruction_clock(), machine.device_clock(),
              machine.native_key_event_count, machine.keypad.edge_count)
    assert_projection(external.components)
    for narrow in (False, True):
        model = ready(external.image, external.components, narrow=narrow)
        assert model._ready() and model.last_readiness == 'verified_native_handoff'
    assert before == (machine.cpu.snapshot(), machine.instruction_clock(), machine.device_clock(),
                      machine.native_key_event_count, machine.keypad.edge_count)


MUTATIONS = (
    ('peer', 'phase', lambda o: setattr(o, 'phase', 'final_ready')),
    ('peer', 'chunk_ack_reads', lambda o: setattr(o, 'chunk_ack_reads', 2)),
    ('peer', 'consumed_patch_records', lambda o: o._records.pop()),
    ('peer', 'post_ready_table_records', lambda o: setattr(o, '_post_records', o._post_records[:-1])),
    ('peer', 'post_ready_table_applied', lambda o: setattr(o, 'post_table_index', 128)),
    ('peer', 'post_ready_table_sha256', lambda o: setattr(o, '_post_table_bytes',
         bytes([o._post_table_bytes[0] ^ 1]) + o._post_table_bytes[1:])),
    ('configuration', 'writes', lambda o: setattr(o, 'index', 11)),
    ('configuration', 'parent_writes', lambda o: setattr(o, 'parent_index', 17)),
    ('configuration', 'parent_rmw_reads', lambda o: o._parent_reads.pop()),
    ('audio', 'writes', lambda o: setattr(o, 'index', 17)),
    ('audio', 'native_index', lambda o: setattr(o, 'index', 0)),
    ('audio', 'expected_writes', lambda o: setattr(o, '_values', o._values[:-1])),
    ('opaque', 'enabled', lambda o: setattr(o, 'enabled', False)),
    ('opaque', 'issued', lambda o: setattr(o, '_issued', False)),
    ('opaque', 'sequence_pending', lambda o: setattr(o, '_next_step', 0)),
    *(( 'opaque', 'unknown_mask_' + repr(mask), lambda o, mask=mask: setattr(o, '_unknown_mask', mask))
      for mask in (-1, 4, True, None)),
)


@pytest.mark.parametrize(('name', 'label', 'change'), MUTATIONS, ids=[name + '-' + label for name, label, _ in MUTATIONS])
def test_used_state_mutations_remain_fresh_and_reject_identically(external, isolated, name, label, change):
    full = ready(external.image, isolated, narrow=False)
    narrow = ready(external.image, isolated, narrow=True)
    assert full.try_activate() and narrow.try_activate()
    previous_view = deepcopy(isolated[name].readiness_snapshot())
    change(isolated[name])
    assert_projection(isolated)
    assert isolated[name].readiness_snapshot() != previous_view
    with pytest.raises(Trap, match='handoff proof changed') as original_error:
        full.try_activate()
    with pytest.raises(Trap, match='handoff proof changed') as reduced_error:
        narrow.try_activate()
    assert str(original_error.value) == str(reduced_error.value)
    assert full.snapshot() == narrow.snapshot()


@pytest.mark.parametrize(('module', 'attribute', 'replacement'), (
    (peer_module, 'UNLOCKED_SHA256', 'changed'),
    (configuration_module, 'UNLOCKED_SHA256', 'changed'),
    (audio_module, 'UNLOCKED_SHA256', 'changed'),
    (configuration_module, 'WRITE_CONTRACT', configuration_module.WRITE_CONTRACT[:-1]),
    (configuration_module, 'PARENT_STORES', configuration_module.PARENT_STORES[:-1]),
    (opaque_module, 'UNKNOWN_START', 0xBB426),
    (opaque_module, 'UNKNOWN_END', 0xBB42C),
))
def test_live_constants_and_range_are_projected_without_retained_validation(external, isolated, monkeypatch,
                                                                          module, attribute, replacement):
    full = ready(external.image, isolated, narrow=False)
    narrow = ready(external.image, isolated, narrow=True)
    assert full._ready() and narrow._ready()
    monkeypatch.setattr(module, attribute, replacement)
    assert_projection(isolated)
    assert full._ready() is narrow._ready() is False
    assert full.last_readiness == narrow.last_readiness


@pytest.mark.parametrize('mask', (0, 1, 2, 3))
def test_all_current_unknown_byte_masks_still_have_the_same_guard_result(external, isolated, mask):
    isolated['opaque']._unknown_mask = mask
    assert_projection(isolated)
    assert ready(external.image, isolated, narrow=False)._ready()
    assert ready(external.image, isolated, narrow=True)._ready()


def test_view_copies_are_detached_and_do_not_consult_memory_or_full_snapshots(isolated, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('readiness view performed unrelated guest/diagnostic work')
    before = {name: deepcopy(owner.readiness_snapshot()) for name, owner in isolated.items()}
    for owner in isolated.values():
        monkeypatch.setattr(owner, '_read', forbidden)
        monkeypatch.setattr(owner, 'snapshot', forbidden)
    for _ in range(5):
        for name, owner in isolated.items():
            view = owner.readiness_snapshot()
            assert view == before[name]
            view['unrelated'] = True
            if name == 'opaque':
                view['unknown_range'][0] = 0
    assert {name: owner.readiness_snapshot() for name, owner in isolated.items()} == before


def test_unused_value_diagnostics_are_not_silently_promoted_into_new_guards(external, isolated):
    before = {name: owner.readiness_snapshot() for name, owner in isolated.items()}
    peer, configuration, audio = (isolated[name] for name in ('peer', 'configuration', 'audio'))
    peer._records[0] = tuple(value ^ 1 for value in peer._records[0])
    first_configuration = next(iter(configuration.registers))
    configuration.registers[first_configuration] ^= 1
    first_audio = next(iter(audio.registers))
    audio.registers[first_audio] ^= 1
    assert_projection(isolated)
    assert {name: owner.readiness_snapshot() for name, owner in isolated.items()} == before
    assert ready(external.image, isolated, narrow=False)._ready()
    assert ready(external.image, isolated, narrow=True)._ready()


def test_post_table_digest_is_computed_again_on_every_view(isolated, monkeypatch):
    peer = isolated['peer']
    original, calls = peer_module._digest, []
    def observed(data):
        calls.append(data)
        return original(data)
    monkeypatch.setattr(peer_module, '_digest', observed)
    first = peer.readiness_snapshot()
    peer._post_table_bytes = peer._post_table_bytes[:-1] + bytes([peer._post_table_bytes[-1] ^ 1])
    second = peer.readiness_snapshot()
    assert calls == [calls[0], peer._post_table_bytes] and len(calls) == 2
    assert first['post_ready_table_sha256'] != second['post_ready_table_sha256']
