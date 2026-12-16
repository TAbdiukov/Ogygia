"""Fresh clock defaults and explicit legacy selection; no firmware executes."""
import json
from hashlib import sha256

import pytest

from ot756 import cli
from ot756.profile import OT756Profile, load_profile, load_runtime_profile
from w5200 import machine_selection as routing
from test_ot756_cli_defaults import launch  # noqa: F401
from test_ot756_machine_selection import identity_claim, parsers  # noqa: F401


def clock(profile):
    return (profile.virtual_frame_timebase, profile.virtual_epoch_policy, profile.quantum,
            profile.counter_ticks_per_opportunity)


def test_fresh_runtime_uses_corrected_grid_with_instruction_budget():
    assert clock(load_runtime_profile()) == ('counter32768', 'instruction-budget', 2000, 4)
    assert load_runtime_profile().quantum//load_runtime_profile().counter_ticks_per_opportunity == 500
    assert clock(OT756Profile()) == clock(load_profile()) == ('legacy1024', 'legacy-yields', 1000, 1)


def test_old_omitted_clock_fields_keep_exact_diagnostic_profile_identity(tmp_path):
    old = OT756Profile(hold_startup_contact=True, counter_ticks_per_opportunity=32,
                       virtual_periodic_clock=True)
    recorded = old.snapshot()
    assert 'virtual_frame_timebase' not in recorded and 'virtual_epoch_policy' not in recorded
    path = tmp_path/'old-profile.json'
    path.write_text(json.dumps(recorded))
    assert load_profile(path).snapshot() == recorded


def test_explicit_legacy_json_remains_available(tmp_path):
    path = tmp_path/'legacy.json'
    path.write_text(json.dumps(dict(virtual_frame_timebase='legacy1024',
                                   virtual_epoch_policy='legacy-yields', quantum=1000,
                                   counter_ticks_per_opportunity=32)))
    assert clock(load_runtime_profile(path)) == ('legacy1024', 'legacy-yields', 1000, 32)


@pytest.mark.parametrize('headless', (False, True))
def test_ordinary_cli_default_reaches_constructor_before_execution(launch, headless):
    options = ['--headless'] if headless else []
    assert cli.main(launch.arguments+options) == (2 if headless else 0)
    assert clock(launch.machines[0].profile) == ('counter32768', 'instruction-budget', 2000, 4)


@pytest.mark.parametrize('explicit', (None, '37'))
@pytest.mark.parametrize('headless', (False, True))
def test_legacy_flag_selects_matching_clock_and_explicit_quantum_wins(launch, headless, explicit):
    options = (['--headless'] if headless else [])+['--legacy-clock']
    if explicit is not None:
        options += ['--quantum', explicit]
    assert cli.main(launch.arguments+options) == (2 if headless else 0)
    assert clock(launch.machines[0].profile) == ('legacy1024', 'legacy-yields',
                                              1000 if explicit is None else int(explicit), 32)
    assert launch.machines[0].profile.fast_nor is True


def test_legacy_flag_overrides_json_clock_work_settings(launch, tmp_path):
    path = tmp_path/'override.json'
    path.write_text(json.dumps(dict(virtual_frame_timebase='counter32768',
                                   virtual_epoch_policy='instruction-budget', quantum=123,
                                   counter_ticks_per_opportunity=9)))
    assert cli.main(launch.arguments+['--headless', '--config', str(path), '--legacy-clock']) == 2
    assert clock(launch.machines[0].profile) == ('legacy1024', 'legacy-yields', 1000, 32)


def test_legacy_clock_and_stock_nor_preserve_the_historical_complete_runtime_hash(launch, tmp_path):
    path = tmp_path / 'stock-nor.json'
    path.write_text(json.dumps({'fast_nor': False}), encoding='utf8')
    assert cli.main(launch.arguments+['--headless', '--legacy-clock', '--config', str(path)]) == 2
    snapshot=launch.machines[0].profile.snapshot()
    canonical=json.dumps(snapshot,sort_keys=True,separators=(',',':')).encode()
    assert sha256(canonical).hexdigest() == '9b266d6bbf2b24ac005a639b7525b888a2d060183888d57cd97de5d8532988d1'


def test_named_diagnostic_recipes_keep_their_minimal_legacy_defaults(launch):
    assert cli.main(launch.arguments+['--headless'], diagnostic_profile=True) == 2
    assert clock(launch.machines[0].profile) == ('legacy1024', 'legacy-yields', 1000, 1)


@pytest.mark.parametrize('selector', ([], ['--machine', 'alcatel-ot756']))
def test_shared_launcher_forwards_legacy_selection_and_work_override(identity_claim, selector):
    arguments = [*selector, str(identity_claim), '--headless', '--legacy-clock', '--quantum', '41']
    machine, forwarded, detected = routing.select_machine(arguments, parsers())
    assert machine == 'alcatel-ot756'
    assert forwarded == arguments[len(selector):]
    args = cli.build_parser().parse_args(forwarded)
    assert args.legacy_clock is True and args.quantum == 41
    assert detected is (not selector)
