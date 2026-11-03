"""Host routing doubles: no external reply, firmware state or physical input."""
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Board
from ot208.virtual_keytone_start import ADDRESS, REQUEST_PC


@pytest.mark.parametrize('width', [1, 2, 4])
def test_fresh_cycle_claim_precedes_retired_stop_without_changing_width(width):
    calls = []
    class Candidate:
        def read_override(self, address, size, **context):
            calls.append((address, size, context))
            return 0 if size == 2 else None
        def snapshot(self): return {'fixture': 'host-only routing'}
    class Retired:
        def read_override(self, *args, **kwargs):
            raise ValueError('retired stop stays diagnostic')
    host = SimpleNamespace(profile=SimpleNamespace(), virtual_keytone_cycle=Candidate(),
        virtual_third_wt_stop_service=Retired(), cpu=SimpleNamespace(reg=lambda n: 0x1000+n),
        trace=lambda *a, **k: None)
    board = OT208Board.__new__(OT208Board)
    board.machine = host
    if width == 2:
        assert board.read_value(ADDRESS, width) == 0
    else:
        with pytest.raises(ValueError, match='retired stop'): board.read_value(ADDRESS, width)
    assert calls == [(ADDRESS, width, dict(pc=0x100F, sp=0x100D))]


@pytest.mark.parametrize('width', [1, 2, 4])
def test_only_fresh_cycle_request_permission_bypasses_old_stops_and_authority_still_writes(width):
    calls = []
    class Candidate:
        def preflight_native_request(self, address, size, value, **context):
            calls.append(('preflight', address, size, value))
            return size == 2
        def observe_native_request(self, address, size, value, **context):
            calls.append(('new-observer', address, size, value))
            return False
    class OldTone:
        def preflight_native_request(self, *args, **kwargs): return False
        def observe_native_request(self, address, size, value, **context):
            calls.append(('old-observer', address, size, value))
            return False
    class OldStop:
        def preflight_native_control_output(self, *args, **kwargs):
            raise ValueError('unclaimed retired output remains diagnostic')
        def write_override(self, *args, **kwargs): pytest.fail('old output owner must be bypassed')
    class Authority:
        def write_override(self, address, size, value, **context):
            calls.append(('authority', address, size, value))
            return True
    host = SimpleNamespace(virtual_keytone_cycle=Candidate(),
        virtual_third_wt_stop_service=OldStop(), virtual_second_wt_stop_service=OldStop(),
        virtual_wt_stop_service=OldStop(), virtual_keytone_start=OldTone(),
        virtual_second_keytone_start=OldTone(), cpu=SimpleNamespace(reg=lambda n: REQUEST_PC if n == 15 else 0x27F94),
        trace=lambda *a, **k: None)
    board = OT208Board.__new__(OT208Board)
    board.machine, board.access, board.dsp_configuration, board.dma, board.sherif = (
        host, lambda *a: None, None, None, Authority())
    board.slow_clock = None
    if width == 2:
        board.write(ADDRESS, width, 1)
        assert calls[-4:] == [('authority', ADDRESS, 2, 1),
            ('old-observer', ADDRESS, 2, 1), ('old-observer', ADDRESS, 2, 1), ('new-observer', ADDRESS, 2, 1)]
    else:
        with pytest.raises(ValueError, match='unclaimed retired output'): board.write(ADDRESS, width, 1)
        assert not any(row[0] == 'authority' for row in calls)
