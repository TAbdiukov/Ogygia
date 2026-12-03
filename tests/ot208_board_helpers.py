"""Minimal machine state for tests that exercise the OT-208 board alone."""
from types import SimpleNamespace


def board_machine(profile, *, registers=None, tdma_clock=None):
    return SimpleNamespace(
        profile=profile, cpu=SimpleNamespace(reg=registers or (lambda index: 0)),
        tdma_clock=tdma_clock, trace=lambda *args, **kwargs: None,
        _active_opaque_control=None, voice_dac_route_requests=None,
        headset_route_analog_ff_request=None, opaque_vapdn_route_update=None,
        voice_afe_requests=None, voice_analog_bias_request=None,
        opaque_voice_analog_nonzero_read=None,
    )
