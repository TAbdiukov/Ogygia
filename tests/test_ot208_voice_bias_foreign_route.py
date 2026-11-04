"""A distinct proven CPU route owns24 without creating a Bias20 history."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from ot208.voice_analog_bias_request import VoiceAnalogBiasRequest
from tests.test_ot208_voice_dac_route_requests import actual, f, route, VAPDN


def bias(f, backing=None):
    return VoiceAnalogBiasRequest(f.image, f.backing if backing is None else backing,
        memory_read=f.owner._read, registers=f.owner._regs, headset_snapshot=lambda: {},
        device_clock=lambda: f.tick, enabled=True)


def test_distinct_validated_native24_does_not_create_a_bias_receipt(f):
    owner = bias(f); before = deepcopy(owner.snapshot())
    assert route(f) and f.backing[VAPDN] == 0x24
    owner.validate_state(shared_control_owner=f.owner)
    assert owner.snapshot() == before and owner._requests == []
    assert f.owner.snapshot()['mcu_vapdn_requests'] == 1


@pytest.mark.parametrize('bad', ['absent', 'fake', 'alias', 'unissued', 'proof', 'width', 'value', 'disabled'])
def test_active_shared_word_requires_its_exact_other_owner_and_receipt(f, bad):
    assert route(f)
    owner = bias(f); foreign = f.owner
    if bad == 'absent': foreign = None
    elif bad == 'fake': foreign = SimpleNamespace(enabled=True, backing=f.backing, _route=deepcopy(f.owner._route))
    elif bad == 'alias': owner.backing = dict(f.backing)
    elif bad == 'unissued': foreign._route = None
    elif bad == 'proof': foreign._route['proof']['tone_request_sha256'] = '0'*64
    elif bad == 'width': foreign._route['width'] = 4
    elif bad == 'value': owner.backing[VAPDN] = 0x25
    elif bad == 'disabled': foreign.enabled = False
    before = deepcopy(owner.snapshot())
    with pytest.raises(ValueError):
        owner.validate_state(shared_control_owner=foreign)
    assert owner.snapshot() == before
