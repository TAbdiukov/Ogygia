"""Real host trace for controlled original native reset-pin fragments.

The retained fixture declares a completed upload and consumes its real66 reply.
The original enable-byte, low-store and high-store fragments execute separately;
the intervening kernel sleep is excluded, with explicit coherent device time.
No boot, callback, guest wait or display completion is supplied by the fixture.
"""
from copy import deepcopy
import json

from phoneemu.trace import Trace
from ot756.external_link import SOURCE
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_external_link import (link_machine,command_boundary,start,until,
                                     advance_epoch,protected)


def test_original_reset_pin_trace_retains_history_and_delays_owned_completion(link_machine,tmp_path):
    m=command_boundary(link_machine,0x66);link=m.board.external_link
    start(m,0x03B25000);until(m,0x03B2502C,budget=20,quantum=100)
    assert link.reply is link.event is None and not link.pending
    trace=Trace(tmp_path/'real-trace',categories='external_link')
    previous_trace=m.trace;m.trace=trace
    try:
        # Original three instructions enable the control byte consumed by the
        # pin observer. No host code supplies that native result.
        start(m,0x03B25476,((5,0x0315F6B0),))
        until(m,0x03B2547C,budget=10,quantum=10)
        assert m.read(0x0315F6E4,1)==b'\1'
        start(m,0x03B2548A)
        until(m,0x03B25492,budget=10,quantum=10)
        assert link.reset_low and not link.pending and link.resets==0
        assert m.board.configuration[0x06008028]==3
        advance_epoch(m,1000)  # Explicit time; no native sleep return claimed.
        prior_mode=m.read(0x0315F6E6,2)
        start(m,0x03B2549C)
        until(m,0x03B254A0,budget=10,quantum=10)
        assert not link.reset_low and link.resets==1
        assert m.board.configuration[0x06008028]==0x8003
        assert len(link.pending)==1 and link.pending[0]['kind']=='event'
        assert (link.pending[0]['code'],link.pending[0]['words'])==(0x63,[0,1])
        receipt=deepcopy(link.history[-1])
        assert receipt==dict(kind='reset_request',ticks=m.board.timers.elapsed_ticks,
            epoch=m.board.timers.epochs,event=0x63,words=[0,1])
        before=protected(m);link.observe_epoch()
        assert protected(m)==before and link.event is None
        link.validate_state()
        advance_epoch(m)
        assert link.event['code']==0x63 and link.event['words']==[0,1]
        assert link.irq_asserted and m.board.interrupts.causes&(1<<SOURCE)
        assert m.read(0x0315F6E6,2)==prior_mode  # Native callback has not run.
        assert any(r==receipt for r in link.history)
        link.validate_state()
    finally:
        m.trace=previous_trace
        trace.close()
    rows=[json.loads(line) for line in (trace.directory/'trace.jsonl').read_text().splitlines()]
    reset=[r for r in rows if r['category']=='external_link' and r['event']=='reset_request']
    assert len(reset)==1 and reset[0]['firmware_event']==0x63 and reset[0]['words']==[0,1]
    assert any(r['event']=='notification' and r['code']==0x63 for r in rows)
