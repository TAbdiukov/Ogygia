"""Retired stop observations cannot claim a later native callback as their own."""
from copy import deepcopy

from ot208.virtual_second_wt_stop_service import VirtualSecondWTStopService
from ot208.virtual_wt_stop_service import END_COMMIT


def test_retired_second_stop_does_not_revalidate_its_old_queue_on_a_later_end_commit():
    owner = VirtualSecondWTStopService.__new__(VirtualSecondWTStopService)
    owner._regs = lambda index: END_COMMIT if index == 15 else 0
    owner._event, owner._end_store, owner._native_state2 = 7, True, True
    owner._invalid = {'address': 0x12749, 'width': 1, 'value': 1, 'pc': 0x080E90CE}
    def reject_read(*args):
        raise AssertionError('A retired owner must not inspect a later queue')
    owner._read = reject_read
    before = deepcopy({k: v for k, v in vars(owner).items() if not callable(v)})
    assert owner.observe_native_instruction(END_COMMIT) is False
    assert {k: v for k, v in vars(owner).items() if not callable(v)} == before
