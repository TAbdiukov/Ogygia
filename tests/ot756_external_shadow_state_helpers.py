"""Peel only the added state-free zero-shadow write capability."""


def before_external_shadow_variants(machine):
    from ot756 import state
    current=state.configuration(machine)
    previous=state._before_external_shadow_configuration(current)
    variants=state.configuration_variants(machine)
    if previous==current:
        return variants
    assert variants[-1]==previous
    return variants[:-1]
