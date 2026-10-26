"""Completion cannot persist before the backed ARRAY observer is authenticated."""
import pytest

from ot756.flash import FACTORY_START, PROGRAM_TICKS
from phoneemu.errors import Trap
from test_ot756_flash import synthetic_flash, unlock, program  # noqa:F401
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401


@pytest.mark.parametrize('change', ['none', 'callable', 'foreign-bound', 'owner-none',
    'owner-object', 'mapped-flash', 'machine-flash', 'machine-view'])
def test_foreign_observer_fails_before_clock_pending_array_or_disk_publication(controlled_library, change):
    m = controlled_library
    flash, view = m.flash, m.flash_execute
    flash.read_only = False
    unlock(flash, FACTORY_START)
    program(flash, FACTORY_START, 0)
    assert flash.pending is not None and not flash.path.exists()
    called = []
    if change == 'none': flash._commit_observer = None
    elif change == 'callable': flash._commit_observer = lambda *args: called.append(args)
    elif change == 'foreign-bound':
        class Foreign:
            def committed(self, *args): called.append(args)
        flash._commit_observer = Foreign().committed
    elif change == 'owner-none': flash._commit_owner = None
    elif change == 'owner-object': flash._commit_owner = object()
    elif change == 'mapped-flash': view._mapped_flash = object()
    elif change == 'machine-flash': m.flash = object()
    else: m.flash_execute = object()
    before = flash.snapshot(), m.read(FACTORY_START, 4), bytes(view._rollback_array)
    with pytest.raises(Trap, match='observer ownership'):
        flash.advance(PROGRAM_TICKS)
    assert (flash.snapshot(), m.read(FACTORY_START, 4), bytes(view._rollback_array)) == before
    assert not called and not flash.path.exists()


def test_genuine_bound_owner_publishes_once_after_durable_completion(controlled_library):
    m = controlled_library; flash, view = m.flash, m.flash_execute
    flash.read_only = False
    unlock(flash, FACTORY_START); program(flash, FACTORY_START, 0)
    flash.advance(PROGRAM_TICKS)
    assert flash.completed_operations == 1 and flash.pending is None
    assert flash.path.exists() and m.read(FACTORY_START, 2) == b'\0\0'
    from ot756.flash_execute import EXEC_BASE
    assert bytes(view._rollback_array[FACTORY_START-EXEC_BASE:FACTORY_START-EXEC_BASE+2]) == b'\0\0'


@pytest.mark.parametrize('attached', [False, True])
def test_standalone_flash_accepts_only_no_owner_and_no_callback(synthetic_flash, attached):
    flash = synthetic_flash(); unlock(flash, FACTORY_START); program(flash, FACTORY_START, 0)
    if attached: flash._commit_observer = lambda *args: None
    before = flash.snapshot()
    if attached:
        with pytest.raises(Trap, match='observer ownership'): flash.advance(PROGRAM_TICKS)
        assert flash.snapshot() == before
    else:
        flash.advance(PROGRAM_TICKS)
        assert flash.completed_operations == 1 and flash.pending is None
