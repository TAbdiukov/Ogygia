"""Retained RF TX timing and real pre-getter copied-wrapper ownership."""
import pytest

from phoneemu.errors import Trap
from test_ot715_radio_transport import native_transport,queue_header,publish  # noqa: F401
from test_ot715_radio_resources import radio  # noqa: F401
from test_ot715_factory_resources import abi,firmware  # noqa: F401


@pytest.mark.parametrize('mutation',['late-due','negative-ticks','bool-ticks','bool-sequence',
                                   'large-sequence','bool-delay','zero-delay','joint-delay'])
def test_saved_rf_tx_requires_typed_bounded_board_deadline(native_transport,mutation):
    m,guard,endpoint,box=native_transport
    queue_header(m,endpoint)
    publish(m,guard,endpoint,box)
    endpoint.validate_state()
    if mutation=='late-due': box.due=box.ticks+10**9
    elif mutation=='negative-ticks': box.ticks=-1
    elif mutation=='bool-ticks': box.ticks=False
    elif mutation=='bool-sequence': box.sequence=True
    elif mutation=='large-sequence':
        box.sequence=256
        box.header=2<<8|255
    elif mutation=='bool-delay': box.reply_ticks=True
    elif mutation=='joint-delay': box.reply_ticks=10**9; box.due=box.ticks+box.reply_ticks
    else: box.reply_ticks=0
    with pytest.raises((ValueError,Trap)): endpoint.validate_state()
    assert endpoint.completed==0 and box.reply is None


def test_native_rf_owners_require_copied_wrapper_before_any_getter(radio):
    m=radio
    resources=m.factory_fallback.radio_resources
    # The inherited fixture executed original16F2E and allocated actual20/21/22
    # handles; no RF data getter/cache store has executed yet.
    assert resources.reads==0
    resources.validate_state()
    original=m.read(0x16F2E,2)
    m.write(0x16F2E,b'\0\0')
    try:
        with pytest.raises(Trap,match='copied resource wrapper'):
            resources.validate_state()
    finally: m.write(0x16F2E,original)


def test_completed_rf_history_does_not_restrict_unrelated_configured_delay(native_transport):
    m,guard,endpoint,box=native_transport
    queue_header(m,endpoint)
    publish(m,guard,endpoint,box)
    box.advance(2)
    box.reply_ticks=200  # Independent frame/IRQ fixtures retain this option.
    endpoint.validate_state()
    assert endpoint.completed==1 and endpoint.inflight is None
