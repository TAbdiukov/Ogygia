"""BPI output is a guest latch, even though generic 'output' is host-only."""
import json
import os
from pathlib import Path
import zipfile

import pytest

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from ot208.bpi import BASE
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_savestates import rewrite


@pytest.fixture(scope='module')
def firmware():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware required')
    return path


def fresh(firmware):
    return OT208Machine(firmware, load_profile('profiles/ot208-unlocked.toml'))


@pytest.mark.parametrize('value', [None, 0, 0x3FF])
def test_current_model_latch_is_serialized_and_roundtrips_exactly(firmware, tmp_path, value):
    # Explicit model-only latch fixture; no native RF or firmware execution claim.
    m = fresh(firmware)
    if value is not None:
        m.bpi.write(BASE+0xAC, 2, value)
    target = tmp_path/'current.ppst'
    manifest = save_state(m, target)
    nodes = manifest['graph']['nodes']
    bpi = next(n for n in nodes if n.get('cls') == 'ot208.bpi.BPIRegisters')
    assert 'output' in bpi['attrs'] and bpi['attrs']['output'] == value
    restored = load_state(fresh(firmware), target)
    assert restored.bpi.output == value
    assert compare(m, restored)['equal']
    if value is None:
        with pytest.raises(Trap, match='UNKNOWN'):
            restored.bpi.read(BASE+0xAC, 2)
    else:
        assert restored.bpi.read(BASE+0xAC, 2) == value


@pytest.mark.parametrize('mutation', ['missing', 'boolean', 'wide'])
def test_new_format_cannot_omit_or_corrupt_the_guest_latch(firmware, tmp_path, mutation):
    m = fresh(firmware)
    m.bpi.write(BASE+0xAC, 2, 0)
    source, target = tmp_path/'source.ppst', tmp_path/'bad.ppst'
    save_state(m, source)
    def change(manifest):
        bpi = next(n for n in manifest['graph']['nodes'] if n.get('cls') == 'ot208.bpi.BPIRegisters')['attrs']
        if mutation == 'missing':
            bpi.pop('output')
        else:
            bpi['output'] = True if mutation == 'boolean' else 0x400
    rewrite(source, target, change)
    with pytest.raises(ValueError, match='Incomplete|BPI'):
        load_state(m, target)
    assert m.bpi.output == 0


def test_old_real_archive_retains_unknown_and_cannot_import_reconstructed_zero(firmware, tmp_path):
    path = os.environ.get('OT208_LEGACY_BPI_STATE')
    if not path:
        pytest.skip('genuine pre-v27 archive required')
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
    assert all('output' not in n['attrs'] for n in manifest['graph']['nodes'] if n.get('cls') == 'ot208.bpi.BPIRegisters')
    m = load_state(fresh(firmware), path)
    assert m.bpi.output is None
    with pytest.raises(Trap, match='UNKNOWN'):
        m.bpi.read(BASE+0xAC, 2)
    bad = tmp_path/'false-reconstruction.ppst'
    def change(manifest):
        next(n for n in manifest['graph']['nodes'] if n.get('cls') == 'ot208.bpi.BPIRegisters')['attrs']['output'] = 0
    rewrite(path, bad, change)
    with pytest.raises(ValueError, match='previously omitted'):
        load_state(m, bad)
