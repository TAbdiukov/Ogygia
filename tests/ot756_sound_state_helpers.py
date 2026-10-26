"""Test-only projection of a proven unused sound controller, never live audio."""


def before_sound_variants(machine):
    """Keep every pinned earlier catalog assertion while checking the new tail."""
    from ot756 import state
    from ot756_camera_state_helpers import before_camera_variants
    variants=before_camera_variants(machine)
    assert variants[-1]==state._before_sound_configuration(state.configuration(machine))
    assert all('sound_policy'not in c for c in variants)
    return variants[:-1]


def legacy_sound_projection(machine,manifest):
    from ot756 import state
    from ot756_camera_state_helpers import legacy_camera_projection
    legacy_camera_projection(machine,manifest)
    from ot756.sound import LAYOUT,BUFFERS,link_inactive
    sound=state._sound_live_state(machine,payloads=True)
    assert sound.pristine() and link_inactive(getattr(machine.board,'external_link',None))
    link=getattr(machine.board,'external_link',None)
    if link is not None:
        assert link.index not in (*LAYOUT,*(v-1 for v in BUFFERS.values()))
        assert all(link.configuration.get(k,0)==0 for k in LAYOUT)
        assert not any(r.get('opcode')in(0x40,0x44) or r.get('code')in(0x40,0x44,0x46) for r in link.history)
    graph=manifest['graph'];nodes=graph['nodes'];path=[['attr','board'],['attr','sound']]
    board=next(n for n in nodes if n.get('cls')=='ot756.board.Board')['attrs']
    removed={i for i,n in enumerate(nodes) if n.get('cls')=='ot756.sound.SoundChip'
        or type(n.get('path'))is list and n['path'][:2]==path}
    if 'sound'not in board:
        assert not removed
        return
    del board['sound']
    # Empty tuples are immutable shared Python defaults; preserve one if an
    # older non-sound component also owns a reference to the singleton.
    for i,n in enumerate(nodes):
        if i in removed:continue
        def retain(value,owner_path):
            if type(value)is dict and set(value)=={'ref'} and value['ref']in removed:
                target=value['ref'];shared=nodes[target]
                assert shared.get('kind')=='tuple' and shared.get('items')==[]
                removed.remove(target);shared['path']=owner_path
            elif type(value)is list:
                for child in value:retain(child,owner_path)
        if n.get('kind')=='object':
            for key,value in n['attrs'].items():retain(value,n['path']+[['attr',key]])
        elif n.get('kind')=='dict':
            for key,value in n['items']:retain(value,n['path']+[['key',key]])
        else:
            for k,value in enumerate(n.get('items',[])):retain(value,n['path']+[['index',k]])
    mapping={old:new for new,old in enumerate(i for i in range(len(nodes)) if i not in removed)}
    graph['nodes']=[n for i,n in enumerate(nodes) if i not in removed]
    def renumber(value):
        if type(value)is dict:
            if set(value)=={'ref'}:value['ref']=mapping[value['ref']]
            else:
                for child in value.values():renumber(child)
        elif type(value)is list:
            for child in value:renumber(child)
    renumber(graph)
