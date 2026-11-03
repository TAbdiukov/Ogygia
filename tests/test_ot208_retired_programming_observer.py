"""A completed programming job keeps its records during later AM jobs."""
from copy import deepcopy

from ot208.audio_programming_cycle import NativeAudioProgrammingCycle, PRODUCER, ENQUEUE_COMMIT


def test_completed_838_retires_only_queue_observation_without_rewriting_old_history():
    # Explicit host fixture, not a fabricated guest request or device output.
    owner = object.__new__(NativeAudioProgrammingCycle)
    owner._request = {'fixture': 'old completed request'}
    owner._notification = {'fixture': 'old captured 838'}
    owner._queue_stores = [{'fixture': 'old native AM stores'}]
    before = deepcopy(vars(owner))
    # No source/device callback is installed: the retired observer must not
    # inspect a later queue or invalidate its own already completed history.
    assert owner.observe_native_store(PRODUCER, 4, 8, pc=0x080D9F8E, sp=0x27F6C) is False
    assert owner.observe_native_instruction(ENQUEUE_COMMIT) is False
    assert vars(owner) == before
