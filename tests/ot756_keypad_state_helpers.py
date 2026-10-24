"""Pure fixture projection of a proven old polling-only keypad contract."""


def legacy_keypad_projection(machine,manifest):
    """Remove only unused v2 scalars; never erase edges, contacts or host work."""
    from ot756_uart_state_helpers import legacy_uart_projection
    legacy_uart_projection(machine,manifest)
    k=machine.board.keypad;q=machine.board.interrupts
    assert k.irq_armed is False and type(k.irq_latch)is int and k.irq_latch==0
    assert type(q.owners)is dict and 2 not in q.owners
    assert type(q.causes)is int and not q.causes&4
    assert not getattr(k,'_host_contacts',{})
    nodes=manifest['graph']['nodes']
    found=[n for n in nodes if n.get('cls')=='ot756.keypad.Keypad']
    assert len(found)==1
    node=found[0];a=node['attrs']
    assert node['path']==[['attr','board'],['attr','keypad']]
    assert set(a) in ({'machine','drive_latch','contacts'},
                      {'machine','drive_latch','contacts','irq_armed','irq_latch'})
    contacts=nodes[a['contacts']['ref']]
    assert contacts==dict(kind='list',path=node['path']+[['attr','contacts']],items=k.contacts)
    assert a['drive_latch']==k.drive_latch and type(a['drive_latch'])is int
    if 'irq_armed' in a:
        assert a['irq_armed'] is False and type(a['irq_latch'])is int and a['irq_latch']==0
        del a['irq_armed'];del a['irq_latch']
