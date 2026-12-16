"""Model-owned CLI inputs; diagnostic and explicit saved-profile values stay exact."""
import json

import pytest

from ot756.profile import OT756Profile, RUNTIME_DEFAULTS, load_profile, load_runtime_profile


# Native144/147 startup inputs with the current virtual clock/work and NOR defaults.
# SIM presence is not a profile field.
EXPECTED = {
    'machine': 'alcatel-ot756', 'quantum': 2000,
    'virtual_frame_timebase': 'counter32768',
    'virtual_epoch_policy': 'instruction-budget',
    'virtual_reset_remap': True, 'rom_library_hle': True,
    'virtual_revision_id': 8387, 'hold_startup_contact': True,
    'startup_latch': 16, 'reset_cause': 1, 'counter_ticks_per_opportunity': 4,
    'virtual_startup_sample': True, 'virtual_periodic_clock': True,
    'virtual_property_word': 2564, 'virtual_property_pair': 270472716,
    'virtual_nor_property': '9a09570600000071', 'virtual_task_query_status': 0,
    'virtual_dsp_mailbox': True, 'virtual_external_port': True,
    'virtual_full_battery': True, 'fast_nor': True,
}


def config(tmp_path, values):
    path = tmp_path / 'profile.json'
    path.write_text(json.dumps(values), encoding='utf8')
    return path


def test_runtime_inputs_match_native_profile_and_cannot_be_changed_by_a_previous_load():
    first = load_runtime_profile()
    assert first.snapshot() == EXPECTED == dict(RUNTIME_DEFAULTS)
    snapshot = first.snapshot()
    snapshot['counter_ticks_per_opportunity'] = 1
    assert load_runtime_profile().snapshot() == EXPECTED
    with pytest.raises(TypeError):
        RUNTIME_DEFAULTS['counter_ticks_per_opportunity'] = 1
    assert not {'sim', 'sim_inserted', 'sim_operator_name'} & EXPECTED.keys()


def test_diagnostic_constructor_and_loader_keep_existing_minimal_defaults(tmp_path):
    diagnostic = OT756Profile()
    assert diagnostic == load_profile() == load_profile(config(tmp_path, {}))
    assert diagnostic.hold_startup_contact is False and diagnostic.startup_latch == 0
    assert diagnostic.counter_ticks_per_opportunity == 1
    assert diagnostic.virtual_periodic_clock is False
    assert diagnostic.fast_nor is False
    assert diagnostic.virtual_dsp_mailbox is False and diagnostic.virtual_external_port is False
    assert diagnostic.virtual_property_word is None and diagnostic.virtual_task_query_status is None


def test_partial_json_merges_with_runtime_defaults_then_cli_quantum(tmp_path):
    path = config(tmp_path, {'quantum': 77, 'reset_cause': 0})
    assert load_runtime_profile(path, quantum=99).snapshot() == dict(EXPECTED, quantum=99, reset_cause=0)
    assert load_runtime_profile(path, quantum=None).quantum == 77
    # Direct diagnostic JSON loading deliberately does not inherit CLI inputs.
    assert load_profile(path).virtual_periodic_clock is False


@pytest.mark.parametrize('field', [
    'virtual_reset_remap', 'rom_library_hle', 'hold_startup_contact',
    'virtual_startup_sample', 'virtual_periodic_clock', 'virtual_dsp_mailbox',
    'virtual_external_port', 'virtual_full_battery', 'fast_nor',
])
def test_explicit_false_is_never_replaced_by_a_truthy_default(tmp_path, field):
    assert getattr(load_runtime_profile(config(tmp_path, {field: False})), field) is False
    assert getattr(load_runtime_profile(**{field: False}), field) is False


@pytest.mark.parametrize('field', [
    'virtual_revision_id', 'virtual_property_word', 'virtual_property_pair',
    'virtual_nor_property', 'virtual_task_query_status',
])
def test_explicit_json_null_disables_optional_input(tmp_path, field):
    assert getattr(load_runtime_profile(config(tmp_path, {field: None})), field) is None
    assert getattr(load_runtime_profile(**{field: None}), field) == EXPECTED[field]


def test_complete_explicit_legacy_profile_remains_exact(tmp_path):
    old = OT756Profile(quantum=71, virtual_full_battery=False).snapshot()
    path = config(tmp_path, old)
    assert load_profile(path).snapshot() == old
    # Historical snapshots omit legacy clock fields and stock NOR. Exact
    # runtime replay explicitly selects the historical clock and NOR options.
    assert load_runtime_profile(path).snapshot() == dict(old,
        virtual_frame_timebase='counter32768', virtual_epoch_policy='instruction-budget', fast_nor=True)
    explicit = dict(old, virtual_frame_timebase='legacy1024',
                    virtual_epoch_policy='legacy-yields', fast_nor=False)
    assert load_runtime_profile(config(tmp_path,explicit)).snapshot() == old
    assert load_runtime_profile(config(tmp_path, EXPECTED)).snapshot() == EXPECTED


@pytest.mark.parametrize('values', [
    [], {'machine': 'alcatel-ot715'}, {'sim_inserted': True},
    {'virtual_dsp_mailbox': 0}, {'virtual_full_battery': 1}, {'fast_nor': 1},
    {'virtual_periodic_clock': None}, {'counter_ticks_per_opportunity': True},
    {'quantum': 0}, {'startup_latch': 1},
])
def test_foreign_settings_and_wrong_types_keep_strict_model_validation(tmp_path, values):
    with pytest.raises(ValueError):
        load_runtime_profile(config(tmp_path, values))


def test_missing_and_malformed_config_are_errors(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_runtime_profile(tmp_path / 'missing.json')
    path = tmp_path / 'bad.json'
    path.write_text('{', encoding='utf8')
    with pytest.raises(ValueError):
        load_runtime_profile(path)
