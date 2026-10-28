"""Test-only projection of a wholly dormant camera into old complete cores."""


def before_camera_variants(machine):
    from ot756 import state
    from ot756_factory_state_helpers import before_factory_variants
    current=state._before_factory_configuration(state.configuration(machine))
    variants=before_factory_variants(machine)
    if 'camera_policy'not in current:return variants
    previous=dict(current);previous.pop('camera_policy')
    assert variants[-1]==previous
    assert all('camera_policy'not in c for c in variants)
    return variants[:-1]


def legacy_camera_projection(machine,manifest):
    from ot756 import state
    from ot756_queued_latch_state_helpers import legacy_queued_latch_projection
    legacy_queued_latch_projection(machine,manifest)
    from ot756.camera import VirtualCamera
    link=getattr(machine.board,'external_link',None)
    if link is None:return
    assert vars(link.camera)==vars(VirtualCamera(machine))
    graph=manifest['graph'];nodes=graph['nodes'];path=state._CAMERA_PATH
    owner=next(n for n in nodes if n.get('cls')=='ot756.external_link.ExternalLink')['attrs']
    removed={i for i,n in enumerate(nodes) if n.get('cls')==state._CAMERA_CLASS
             or type(n.get('path'))is list and n['path'][:3]==path}
    if 'camera'not in owner:
        assert not removed
        return
    camera_attrs=next(n for n in nodes if n.get('cls')==state._CAMERA_CLASS)['attrs']
    state._camera_saved_schema(machine,manifest,old=False,
        legacy_v1='next_frame_ticks'not in camera_attrs)
    del owner['camera']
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
