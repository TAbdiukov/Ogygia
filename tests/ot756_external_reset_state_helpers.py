"""Explicitly peel only the external reset-completion capability append."""


def before_external_reset_variants(machine):
    from ot756 import state
    from ot756_external_shadow_state_helpers import before_external_shadow_variants
    current=state._before_jpeg_configuration(state.configuration(machine))
    previous=state._before_external_reset_configuration(current)
    variants=before_external_shadow_variants(machine)
    if previous==current:
        return variants
    assert variants[-1]==previous
    return variants[:-1]


def reset_boundary(machine,stage='pending'):
    """Declared post-upload fragments; no native application/wait is supplied.

    The original enable/low/high stores and indexed event consumers execute.
    The uninitialized fixture's kernel sleep/event-group signal is excluded;
    only the existing coherent test epoch helper advances declared time.
    """
    from test_ot756_external_link import (command_boundary,start,until,advance_epoch,
                                         half,PACKET,RETURN)
    m=command_boundary(machine,0x66)
    link=m.board.external_link
    start(m,0x03B25000)
    until(m,0x03B2502C,budget=20,quantum=100)
    assert link.reply is link.event is None and not link.pending
    start(m,0x03B25476,((5,0x0315F6B0),))
    until(m,0x03B2547C,budget=10,quantum=10)
    assert m.read(0x0315F6E4,1)==b'\1'
    start(m,0x03B2548A)
    until(m,0x03B25492,budget=10,quantum=10)
    assert link.reset_low and not link.pending
    advance_epoch(m,1000)
    start(m,0x03B2549C)
    until(m,0x03B254A0,budget=10,quantum=10)
    assert not link.reset_low and link.pending[0]['words']==[0,1]
    assert link.camera.mode is None and link.camera.phase=='closed'
    if stage=='pending':return m
    advance_epoch(m)
    assert link.event['code']==0x63 and link.event['words']==[0,1]
    if stage=='notified':return m
    start(m,0x03B24CE6)
    until(m,0x03B24D16,budget=10,quantum=50)
    if stage=='irq-acked':return m
    half(m,PACKET,0x63)
    half(m,PACKET+0x40,2)
    start(m,0x03BBA458,((0,PACKET),))
    if stage=='partial-word':
        for _ in range(300):
            m.cpu.run(1)
            if link.event is not None and link.event['cursor']==1:return m
        raise AssertionError('Original event reader did not reach its first-word boundary')
    until(m,RETURN,budget=10,quantum=100)
    assert link.event['cursor']==2 and m.read(PACKET+4,4)==b'\0\0\1\0'
    if stage=='payload-read':return m
    start(m,0x03B252B0,((5,0x3FC0),))
    until(m,0x03B252BE,budget=10,quantum=20)
    assert link.event is None and link.response_code==0x63
    if stage=='response-pending':return m
    half(m,PACKET+0x40,0)
    start(m,0x03BBA418,((0,PACKET),))
    if stage=='before-response':
        until(m,0x03BBA454,budget=10,quantum=100)
        assert link.response_code==0x63
        return m
    assert stage=='completed','Unknown declared reset boundary: '+stage
    until(m,RETURN,budget=10,quantum=100)
    assert link.response_code is None
    return m


def finish_reset_boundary(machine,stage):
    """Continue the declared original consumers without repeating reset input."""
    from test_ot756_external_link import start,until,advance_epoch,half,PACKET,RETURN
    m=machine
    if stage=='completed':return m
    if stage=='pending':
        advance_epoch(m)
        stage='notified'
    if stage=='notified':
        start(m,0x03B24CE6)
        until(m,0x03B24D16,budget=10,quantum=50)
        stage='irq-acked'
    if stage=='irq-acked':
        half(m,PACKET,0x63)
        half(m,PACKET+0x40,2)
        start(m,0x03BBA458,((0,PACKET),))
        stage='partial-word'
    if stage=='partial-word':
        until(m,RETURN,budget=10,quantum=100)
        stage='payload-read'
    if stage=='payload-read':
        start(m,0x03B252B0,((5,0x3FC0),))
        until(m,0x03B252BE,budget=10,quantum=20)
        stage='response-pending'
    if stage=='response-pending':
        half(m,PACKET+0x40,0)
        start(m,0x03BBA418,((0,PACKET),))
        stage='before-response'
    assert stage=='before-response','Unknown declared reset continuation: '+stage
    until(m,RETURN,budget=10,quantum=100)
    return m
