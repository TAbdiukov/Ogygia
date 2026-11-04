"""Real V48 producer fields stay mandatory when adding V49 passive owners."""
from hashlib import sha256
import json
import os
from pathlib import Path
import zipfile

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare, fingerprint


@pytest.fixture(scope='module')
def evidence():
    firmware, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_V48_UNISSUED_SCHEMA_RUN')
    if not firmware or not value:
        pytest.skip('external image and normal unissued archive from the actual V48 producer required')
    root = Path(value); path = root / 'unissued-v48.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '35ca2ff0adca35215835fbf731225ce5ee3f48285b359cf4d5582fc3f7d7c51f'
    proof = json.loads((root / 'proof.json').read_text())
    assert proof['policy'] == 'coherent-native-boundary-sealed-cold-first-tone-request-v48'
    assert proof['cpu'] == proof['device'] == 0 and proof['graph_nodes'] == 522
    profile = OT208Profile(**json.loads((root / 'profile.json').read_text()))
    return firmware, path, profile


def rewrite(evidence, target, mutate):
    with zipfile.ZipFile(evidence[1]) as archive:
        entries = {name:archive.read(name) for name in archive.namelist()}
    data = json.loads(entries['manifest.json']); mutate(data)
    entries['manifest.json'] = json.dumps(data).encode()
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, raw in entries.items(): archive.writestr(name, raw)


def test_actual_v48_required_none_migrates_with_only_fresh_unissued_retired_owners(evidence, tmp_path):
    image, path, profile = evidence
    m = load_state(OT208Machine(image, profile), path)
    assert m.instruction_clock() == m.device_clock() == 0
    assert m.dsp_second_upsample_fir_copy._cold_followup_request is None
    source = m.retired_sim_dma_status_receipt
    assert source._observed == 0 and source._receipt is source._last_read is None
    assert m.opaque_retired_sim_dma_fence.admitted_reads == 0
    assert m.opaque_retired_sim_dma_fence._status.__self__ is source
    output = tmp_path / 'normal-current49.ppst'; save_state(m, output)
    clone = load_state(OT208Machine(image, profile), output)
    assert compare(m, clone)['equal']


def test_prior_v48_still_requires_its_cold_field_even_when_the_value_was_none(evidence, tmp_path):
    image, _, profile = evidence; target = tmp_path / 'missing-required48.ppst'
    def remove(data):
        node = next(n for n in data['graph']['nodes'] if n.get('cls') == 'ot208.dsp_second_upsample_fir_copy.DSPSecondUpsampleFIRCopy')
        assert node['attrs'].pop('_cold_followup_request') is None
    rewrite(evidence, target, remove)
    m = OT208Machine(image, profile); before = fingerprint(m)
    with pytest.raises(ValueError, match='Incomplete OT208 state fields'):
        load_state(m, target)
    assert fingerprint(m) == before


@pytest.mark.parametrize('field', ['retired_sim_dma_status_receipt', 'opaque_retired_sim_dma_fence'])
def test_past_producer_identity_cannot_import_future_retired_observer_fields(evidence, tmp_path, field):
    target = tmp_path / (field + '.ppst')
    def inject(data):
        root = data['graph']['nodes'][data['graph']['root']['ref']]['attrs']
        assert field not in root; root[field] = None  # Explicitly malformed archive fixture, never run.
    rewrite(evidence, target, inject)
    with pytest.raises(ValueError, match='cannot supply future retired SIM DMA observers'):
        load_state(OT208Machine(evidence[0], evidence[2]), target)
