"""The native responsiveness runner must exercise physical SDL keys correctly."""
from pathlib import Path
from types import SimpleNamespace
import sys

import pygame
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import validate_ot715_game_responsiveness as validator
from ot715.input import KEY_LOGICAL_CODES
from ot715.window import OT715HostKeyMap


@pytest.mark.parametrize('arrangement', ['phone', 'original'])
@pytest.mark.parametrize('key', ['6', '4', '2', '8', '5'])
def test_validator_numpad_uses_actual_device_keymap(arrangement, key):
    window = SimpleNamespace(numpad_arrangement=arrangement)
    mapping = OT715HostKeyMap({'numpad_arrangement': arrangement, 'allow_any': False})
    pressed = validator.keypad_event(window, key, 'numpad', True)
    released = validator.keypad_event(window, key, 'numpad', False)
    assert mapping.transition_event(pressed)[:2] == (KEY_LOGICAL_CODES[key], 1)
    assert mapping.transition_event(released)[:2] == (KEY_LOGICAL_CODES[key], 0)
    assert mapping.pressed == {}


def test_validator_mouse_C_targets_the_printed_native_contact():
    rect = pygame.Rect(50, 100, 30, 20)
    window = SimpleNamespace(buttons=[(pygame.Rect(0, 0, 5, 5), 'phone', 'Phone'),
                                      (rect, 'back', 'C')])
    pressed = validator.keypad_event(window, 'back', 'mouse', True)
    released = validator.keypad_event(window, 'back', 'mouse', False)
    assert (pressed.type, released.type) == (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP)
    assert pressed.pos == released.pos == rect.center
    assert pressed.button == released.button == 1


@pytest.mark.parametrize('events,expected', [
    ([{'name': 'runner_return', 'action': 13, 'facing': 1}], None),
    ([{'name': 'runner_face_right', 'player': validator.RUNNER_PLAYER, 'facing': 1}], True),
    ([{'name': 'runner_face_left', 'player': validator.RUNNER_PLAYER, 'facing': 0}], True),
    ([{'name': 'runner_face_left', 'player': validator.RUNNER_PLAYER, 'facing': 1}], False),
    ([{'name': 'runner_face_right', 'player': validator.RUNNER_PLAYER+4, 'facing': 1}], False),
    ([{'name': 'runner_face_left'}], False),
])
def test_direction_validation_requires_the_original_player_store(events, expected):
    assert validator.native_direction_effect(events) is expected
