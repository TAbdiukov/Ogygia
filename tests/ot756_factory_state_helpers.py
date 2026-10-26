"""Test-only projection of the unchanged pre-factory archive catalog."""


def before_factory_variants(machine):
    from ot756 import state
    current=state.configuration(machine)
    previous=state._before_factory_configuration(current)
    variants=state.configuration_variants(machine)
    if previous==current:return variants
    assert variants[-1]==previous
    assert all(all(c.get(k)==v for k,v in state._FACTORY_PREVIOUS_POLICIES.items())
               for c in variants)
    return variants[:-1]
