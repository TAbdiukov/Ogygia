"""Test-only projection of the wholly unused Source0 sample attachment."""


def before_source0_sample_variants(machine):
    from ot756 import state
    from ot756_source0_power_state_helpers import before_source0_power_variants
    current=state._before_source0_power_configuration(state.configuration(machine))
    previous=state._before_source0_sample_configuration(current)
    variants=before_source0_power_variants(machine)
    if previous==current:return variants
    assert variants[-1]==previous
    assert all('source0_sample_policy'not in c for c in variants)
    return variants[:-1]


def legacy_source0_sample_projection(machine,manifest):
    from ot756 import state
    from ot756_source0_power_state_helpers import legacy_source0_power_projection
    legacy_source0_power_projection(machine,manifest)
    sample=state._source0_sample_live_state(machine)
    assert sample.phase=='idle'and sample.owner is sample.pending is sample.receipt is None
    assert sample.observed is False and sample.calls==0 and not sample.history
    graph=manifest['graph'];nodes=graph['nodes'];path=state._SOURCE0_SAMPLE_PATH
    board=next(n for n in nodes if n.get('cls')=='ot756.board.Board')['attrs']
    removed={i for i,n in enumerate(nodes)if n.get('cls')==state._SOURCE0_SAMPLE_CLASS
        or type(n.get('path'))is list and n['path'][:len(path)]==path}
    if 'source0_sample'not in board:
        assert not removed
        return
    state._source0_sample_saved_schema(machine,manifest,{},old=False)
    del board['source0_sample']
    mapping={old:new for new,old in enumerate(i for i in range(len(nodes))if i not in removed)}
    graph['nodes']=[n for i,n in enumerate(nodes)if i not in removed]
    def renumber(value):
        if type(value)is dict:
            if set(value)=={'ref'}:value['ref']=mapping[value['ref']]
            else:
                for child in value.values():renumber(child)
        elif type(value)is list:
            for child in value:renumber(child)
    renumber(graph)
