"""Next native-clear publications never promote unknown DSP bits."""
from collections import deque
from copy import copy, deepcopy
from dataclasses import replace
import os

import pytest

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state


@pytest.fixture(scope='module')
def machine():
    firmware, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_FRESH_AUDIO_OFF_STATE')
    if not firmware or not archive:
        pytest.skip('external firmware and genuine fresh-stop pre-clear archive required')
    p = replace(load_profile('profiles/ot208-unlocked.toml'), audio_cycle_policy='virtual-request-cycles')
    return load_state(OT208Machine(firmware, p), archive)


@pytest.fixture
def authority(machine):
    owner = copy(machine.board.sherif)
    owner._words, owner._known_masks = dict(owner._words), dict(owner._known_masks)
    owner.counts, owner.recent = owner.counts.copy(), deque(owner.recent, maxlen=owner.recent.maxlen)
    return owner


def test_independent_consecutive_publications_preserve_every_old_count_and_unknown_lane(authority):
    before = authority.snapshot()
    for serial in (4, 5):
        assert authority.record_audio_ctrl2_cycle_clear(cycle_serial=serial, request_sha256=f'{serial:064x}')
        assert authority.word_known_mask(0x5800037E) == 3
        assert authority.snapshot()['partial_words'][0x5800037E] == before['partial_words'][0x5800037E]
    assert authority.counts['audio_ctrl2_cycle_clears'] == 2
    assert authority.counts['second_audio_ctrl2_clears'] == before['counts']['second_audio_ctrl2_clears']
    assert authority.counts['third_audio_ctrl2_clears'] == before['counts']['third_audio_ctrl2_clears']
    assert authority.snapshot()['full_known_words_sha256'] == before['full_known_words_sha256']
    with pytest.raises(Trap):
        authority.read_override(0x5800037E, 2)


@pytest.mark.parametrize('changes', [dict(cycle_serial=3), dict(cycle_serial=5), dict(cycle_serial=True),
    dict(value=1), dict(pc=0x080D985E), dict(request_sha256='unknown'), dict(request_sha256='G'*64)])
def test_replayed_skipped_or_malformed_publication_does_not_mutate(authority, changes):
    before = deepcopy(authority.snapshot())
    args = dict(cycle_serial=4, request_sha256='a'*64) | changes
    with pytest.raises(Trap):
        authority.record_audio_ctrl2_cycle_clear(**args)
    after = authority.snapshot()
    assert after['partial_words'] == before['partial_words']
    assert after['full_known_words_sha256'] == before['full_known_words_sha256']
    assert after['counts'].get('audio_ctrl2_cycle_clears', 0) == 0
    assert after['counts']['partial_updates'] == before['counts']['partial_updates']
