"""OT208 configuration uses the same local card profile fields as W5200."""
from dataclasses import asdict
import json
import os
from pathlib import Path

import pytest

from ot208 import cli
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile, load_profile
from phoneemu.savestates import load_state
from phoneemu.sim_card import LocalSIMProfile
from tests.test_ot208_launch_policy import arguments, stub_machine
from tests.test_ot208_shared_cli import install_window
from w5200.models.lg_w5200.profile import DEFAULT as LG_DEFAULT


ACTIVE = Path(__file__).resolve().parents[1] / 'profiles/ot208-unlocked.toml'


@pytest.mark.parametrize('headless', [True, False])
def test_sim_option_inserts_the_same_nts_profile_as_w5200(tmp_path, monkeypatch, capsys, headless):
    machines = stub_machine(monkeypatch, '1' * 64)
    windows = install_window(monkeypatch, [None, 'close'])
    args = arguments(tmp_path, stop_at='first-frame')
    if not headless:
        args.remove('--headless')
    assert cli.main(args + ['--config', str(ACTIVE), '--sim', '--no-storage']) == 0
    machine, = machines
    assert len(windows) == (0 if headless else 1)
    profile = machine.profile
    assert profile.sim_policy == 'virtual-card'
    assert profile.sim_shutdown_policy == profile.sim_retry_policy == 'strict'
    shared = asdict(LocalSIMProfile())
    assert shared == {name: LG_DEFAULT['sim'][name] for name in shared}
    assert profile.snapshot()['sim'] == dict(shared, inserted=True)
    output = capsys.readouterr().out
    assert 'Local SIM profile: NTS' in output and 'Ignored for locked' not in output


def test_configured_sim_uses_shared_fields_and_cli_can_change_presence_and_name(tmp_path):
    path = tmp_path / 'configured-unlocked.toml'
    path.write_text(ACTIVE.read_text(encoding='utf8') + '\n[sim]\ninserted = true\noperator_name = "Lab"\n'
                    'imsi = "001019876543210"\niccid = "89010000000000000002"\npin = "0042"\n'
                    'pin_required = true\n', encoding='utf8')
    profile = load_profile(path, ['sim.pin_required=false'], operator_name='New Lab')
    assert profile.sim == LocalSIMProfile(True, 'New Lab', '001019876543210', '89010000000000000002', '0042')
    assert OT208Profile(**profile.snapshot()) == profile
    removed = load_profile(path, sim_inserted=False)
    assert removed.sim == LocalSIMProfile(False, 'Lab', '001019876543210', '89010000000000000002', '0042', True)
    assert (removed.sim_policy, removed.sim_shutdown_policy, removed.sim_retry_policy) == (
        'virtual-no-atr', 'virtual-completion', 'virtual-no-response')
    assert load_profile(path).sim.inserted


@pytest.mark.parametrize(('override', 'error'), [
    ('sim.operator_name=invalid%', 'operator_name'), ('sim.imsi=123', 'imsi'),
    ('sim.iccid="8901000000000000000x"', 'iccid'), ('sim.pin="abcd"', 'pin'),
    ('sim.pin_required=0', 'boolean'), ('sim.inserted="false"', 'boolean'),
    ('sim.unknown=true', 'Unknown local SIM'), ('sim=true', 'sim settings must be an object'),
])
def test_invalid_card_profile_rejected_before_running_firmware(override, error):
    with pytest.raises(ValueError, match=error):
        load_profile(ACTIVE, [override])


def test_legacy_selections_keep_their_original_profile_snapshot():
    assert 'sim' not in OT208Profile().snapshot()
    assert 'sim' not in load_profile(ACTIVE).snapshot()
    old = load_profile(ACTIVE, ['sim_policy=virtual-card', 'sim_shutdown_policy=strict', 'sim_retry_policy=strict'])
    assert old.sim is None and 'sim' not in old.snapshot()


def test_native_nts_identity_and_receive_continuation_from_fresh_reset_capture():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    archive = os.environ.get('OT208_NTS_SIM_NATIVE_STATE')
    if not firmware or not archive:
        pytest.skip('external firmware and NTS pre-receive reset capture required')
    path = Path(archive)
    profile = OT208Profile(**json.loads(path.with_name('diagnostic.json').read_text())['settings'])
    machine = load_state(OT208Machine(firmware, profile), path)
    owner = machine.virtual_sim_card
    assert profile.sim == LocalSIMProfile(inserted=True)
    assert (owner.card.operator_name, owner.card.resets, owner.card.transactions) == ('NTS', 2, 64)
    for file_id in (0x2FE2, 0x6F07, 0x6F46):
        assert owner.card.read_files[file_id] == 1
    assert machine.cpu.reg(15) == 0x081835CE
    assert machine.virtual_receive_underflow.snapshot()['issued_test_words'] == 0
    assert machine.virtual_deferred_receive_underflow.snapshot()['issued_test_words'] == 0

    # Run the real callback, the next native IRQ frame and the SIM73 response recovery.
    fence = machine.opaque_completed_sim_dma_irq_fence
    for _ in range(2400):
        assert machine.run(1, quantum=100000) == 'budget_exhausted'
        if fence.completed_discards or machine.instruction_clock() > 102100000:
            break
    assert machine.virtual_receive_underflow.snapshot()['issued_test_words'] == 9
    assert machine.virtual_deferred_receive_underflow.snapshot()['issued_test_words'] == 3
    assert fence.completed_discards == 1
    receipt = fence.snapshot()['last_bus_proof']['completed_sim_response_source']
    assert (receipt['command_serial'], receipt['native_status_ordinal']) == (73, 145)
