"""Peel only the added state-free zero-shadow write capability."""


def before_external_shadow_variants(machine):
    from ot756 import state
    from ot756_jpeg_state_helpers import before_jpeg_variants
    current=state._before_jpeg_configuration(state.configuration(machine))
    previous=state._before_external_shadow_configuration(current)
    variants=before_jpeg_variants(machine)
    if previous==current:
        return variants
    assert variants[-1]==previous
    return variants[:-1]
