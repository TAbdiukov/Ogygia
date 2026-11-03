"""The known first548 path retains its established primitive receipt shape."""
from copy import deepcopy

from ot208.receive_job_epoch_credit import validate_credit_inputs
from ot208.receive_job_epoch_first_empty_context import SOURCE,source_for_read
from tests.test_ot208_receive_job_epoch_credit import evidence,actual,source,issue


def test_fresh_legacy_source_uses_the_same_receipt_without_new_history_fields(source):
    f=source;o=f.owner;before=deepcopy(o._input_last_job)
    assert source_for_read(o) is None and o._input_last_job==before
    assert issue(f)==0;validate_credit_inputs(o)
    assert SOURCE not in o._input_last_job and SOURCE not in o._input_triplet
    assert (o._input_last_job['tdma_frame'],o._input_last_job['fifo_producer'],o._input_last_job['fifo_consumer'])==(767,1123,1122)
