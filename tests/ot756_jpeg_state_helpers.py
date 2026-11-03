"""Project only a wholly dormant JPEG adapter into exact older fixtures."""


def before_baseline_jpeg_variants(machine):
    from ot756 import state
    variants=state.configuration_variants(machine)
    current=state.configuration(machine)
    previous=state._before_baseline_jpeg_configuration(current)
    if previous!=current:
        assert variants[-1]==previous
        return variants[:-1]
    return variants


def before_camera_video_variants(machine):
    from ot756 import state
    variants=state.configuration_variants(machine)
    current=state.configuration(machine)
    baseline_previous=state._before_baseline_jpeg_configuration(current)
    if baseline_previous!=current:
        assert variants[-1]==baseline_previous
        variants=variants[:-1]
        current=baseline_previous
    previous=state._before_camera_video_configuration(current)
    if previous!=current:
        assert variants[-1]==previous
        return variants[:-1]
    return variants


def before_image_widget_variants(machine):
    from ot756 import state
    variants=before_camera_video_variants(machine)
    current=state._before_camera_video_configuration(state.configuration(machine))
    layout_previous=state._before_image_widget_layout_configuration(current)
    if layout_previous!=current:
        assert variants[-1]==layout_previous
        return variants[:-1]
    return variants


def before_jpeg_abort_variants(machine):
    from ot756 import state
    variants=before_image_widget_variants(machine)
    current=state._before_image_widget_layout_configuration(state.configuration(machine))
    previous=state._before_jpeg_abort_configuration(current)
    if previous==current:return variants
    assert variants[-1]==previous
    return variants[:-1]


def before_jpeg_variants(machine):
    from ot756 import state
    variants=before_jpeg_abort_variants(machine)
    previous=state._before_jpeg_configuration(state.configuration(machine))
    assert variants[-1]==previous
    assert all('jpeg_library_policy'not in c for c in variants)
    return variants[:-1]


def legacy_jpeg_projection(machine,manifest):
    from ot756 import state
    legacy_camera_video_projection(machine,manifest)
    state._jpeg_live_state(machine,pristine=True)
    graph=manifest['graph'];nodes=graph['nodes'];path=state._JPEG_PATH
    root=next(n for n in nodes if n.get('cls')=='ot756.machine.OT756Machine')['attrs']
    removed={i for i,n in enumerate(nodes)if n.get('cls')==state._JPEG_CLASS
             or type(n.get('path'))is list and n['path'][:1]==path}
    if 'jpeg_library'not in root:
        assert not removed
        return
    state._jpeg_saved_schema(machine,manifest,old=False)
    del root['jpeg_library']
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


def legacy_camera_video_projection(machine,manifest):
    """Project declared RGB-only fixtures into the unchanged v1 field shape."""
    from ot756 import state
    rows=[n for n in manifest['graph']['nodes']if n.get('cls')==state._CAMERA_CLASS]
    if not rows:return
    assert len(rows)==1
    attrs=rows[0]['attrs']
    if 'next_frame_ticks'not in attrs:return
    state._camera_saved_schema(machine,manifest,old=False)
    configuration=attrs['configuration']
    if configuration is not None:
        assert manifest['graph']['nodes'][configuration['ref']]['items'][2]==0
    del attrs['next_frame_ticks']
