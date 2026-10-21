"""Virtual revision selection is separate from recovered factory identity."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from ot756.board import Board, REVISION_SITES
from ot756.firmware import IMAGE_SHA256
from ot756.profile import OT756Profile
from phoneemu.errors import Trap


def owner(value, pc=0x03B4A7B2, *, mode=0x13, state='Thumb', identity=IMAGE_SHA256, modified=False):
    data = bytearray(0xB4A7B4)
    # The precise halfword forms are not used to infer the profile value.
    for site in REVISION_SITES:
        data[site-0x03000000:site-0x03000000+2] = b'\x89\x8b'
    return SimpleNamespace(profile=OT756Profile(virtual_revision_id=value),
        firmware=SimpleNamespace(sha256=identity, data=bytes(data)),
        context=lambda: dict(pc=pc, mode=mode, state=state, cpsr=mode | (32 if state == 'Thumb' else 0),
                             lr=0x1650D, sp=0x2A24),
        trace=lambda *args, **kwargs: None,
        read=lambda address, size: b'\0\0' if modified else bytes(data[address-0x03000000:address-0x03000000+size]))


@pytest.mark.parametrize('value', [0x1043, 0x20C3])
@pytest.mark.parametrize('pc', sorted(REVISION_SITES))
def test_explicit_virtual_revision_is_stable_and_does_not_open_neighbor_registers(value, pc):
    board = Board(owner(value, pc))
    assert board.read(0x0600403C, 2) == value
    assert board.read(0x0600403C, 2) == value
    assert board.configuration == {0x06000004: 0} and board.interrupts.causes == 0
    with pytest.raises(Trap, match='unimplemented MMIO'):
        board.read(0x06004038, 2)


def test_strict_revision_policy_diagnoses_unknown_factory_input():
    board = Board(owner(None))
    with pytest.raises(Trap, match='identity unresolved'):
        board.read(0x0600403C, 2)


@pytest.mark.parametrize('options,width', [({'pc': 0x03B4A7B0}, 2), ({'mode': 0x12}, 2),
    ({'state': 'ARM'}, 2), ({'identity': '0'*64}, 2), ({'modified': True}, 2), ({}, 1), ({}, 4)])
def test_revision_service_is_caller_independent_but_width_and_image_are_bounded(options, width):
    board = Board(owner(0x20C3, **options))
    if width != 2 or 'identity' in options:
        with pytest.raises(Trap, match='configuration storage'):board.read(0x0600403C, width)
    else:
        assert board.read(0x0600403C, width) == 0x20C3
        assert board.interrupts.causes == 0 and board.timers.elapsed_ticks == 0


@pytest.mark.parametrize('value', [True, False, 0, 1, 0xFFFF, '0x20C3', 8387.0])
def test_revision_profile_rejects_unrecognized_values_and_types(value):
    with pytest.raises(ValueError, match='virtual_revision_id'):
        replace(OT756Profile(), virtual_revision_id=value)
