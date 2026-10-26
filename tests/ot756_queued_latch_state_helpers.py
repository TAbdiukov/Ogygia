"""Explicit fixture projection of the unchanged pre-latch queued schema."""


def before_queued_latch_variants(machine):
    from ot756 import state
    current=state.configuration(machine)
    previous=state._before_queued_latch_configuration(current)
    variants=state.configuration_variants(machine)
    if previous==current:return variants
    assert variants[-1]==previous
    assert all(c.get('queued_timer_policy')!=state._QUEUED_LATCH_CURRENT_POLICY for c in variants)
    return variants[:-1]


def legacy_queued_latch_projection(machine,manifest):
    """Drop only the redundant copy of an old-representable due/active pair."""
    from ot756 import state
    queued=machine.board.queued_timer
    assert queued.counter_event==state._legacy_queued_latch_value(vars(queued))
    graph=manifest['graph'];nodes=graph['nodes']
    rows=[n for n in nodes if n.get('cls')=='ot756.queued_timer.QueuedTimerCounter']
    assert len(rows)==1
    attrs=rows[0]['attrs']
    if 'counter_event'not in attrs:return
    value=attrs.pop('counter_event')
    if value is None:return
    target=value['ref']
    assert nodes[target]['path']==state._QUEUED_LATCH_PATH+[['attr','counter_event']]
    assert nodes[target]['kind']=='dict'
    mapping={old:new for new,old in enumerate(i for i in range(len(nodes))if i!=target)}
    graph['nodes']=[n for i,n in enumerate(nodes)if i!=target]
    def renumber(value):
        if type(value)is dict:
            if set(value)=={'ref'}:value['ref']=mapping[value['ref']]
            else:
                for child in value.values():renumber(child)
        elif type(value)is list:
            for child in value:renumber(child)
    renumber(graph)
