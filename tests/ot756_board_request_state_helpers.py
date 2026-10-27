"""Explicitly peel only the appended Board-request compatibility layer."""


def before_board_request_variants(machine):
    from ot756 import state
    from ot756_external_reset_state_helpers import before_external_reset_variants
    current=state.configuration(machine)
    previous=state._before_board_request_configuration(current)
    variants=before_external_reset_variants(machine)
    if previous==current:
        return variants
    assert variants[-1]==previous
    return variants[:-1]
