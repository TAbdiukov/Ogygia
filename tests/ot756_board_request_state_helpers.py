"""Explicitly peel only the appended Board-request compatibility layer."""


def before_board_request_variants(machine):
    from ot756 import state
    current=state.configuration(machine)
    previous=state._before_board_request_configuration(current)
    variants=state.configuration_variants(machine)
    if previous==current:
        return variants
    assert variants[-1]==previous
    return variants[:-1]
