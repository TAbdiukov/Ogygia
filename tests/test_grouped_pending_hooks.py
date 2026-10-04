"""Explicit opt-in groups preserve live callback order and stop boundaries."""
import ctypes
import gc
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from phoneemu import native_hooks as module
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from test_pending_code_hooks import pending_backend  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401


def core(backend, grouped=True):
    machine = CoreMachine(native_hooks=backend, grouped_pending_hooks=grouped)
    machine.memory.map(MemoryRegion(0x1000, 0x2000, 'group fixture', 'rwx', 0))
    machine.write(0x1000, bytes.fromhex('010080e2010080e2feffffea'))
    machine.cpu.branch(0x1000)
    return machine


def native_group(machine):
    group = machine.cpu.native_hooks.pending_group
    if group is None:
        pytest.skip('optional native pending-group export has not been built')
    return group


def test_group_opt_in_and_old_library_fallback(pending_backend):
    machine = core(pending_backend)
    helper = machine.cpu.native_hooks
    assert (helper.pending_group is not None) == (pending_backend == 'native' and helper.pending_group_available)
    assert core(pending_backend, False).cpu.native_hooks.pending_group is None
    legacy = module.NativeHooks('python')
    legacy.library = SimpleNamespace()
    assert legacy.enable_pending_code_group(machine.uc) is None
    assert legacy.pending_group is None


def test_live_arm_disarm_and_rearm_order(pending_backend):
    machine = core(pending_backend)
    calls = []
    helper = machine.cpu.native_hooks
    first = second = None

    def a(uc, pc, size, data):
        calls.append(('a', pc))
        first.disarm()
        if pc == 0x1000:
            second.arm()
            first.arm()
        else:
            second.disarm()

    def b(uc, pc, size, data):
        calls.append(('b', pc))
        second.disarm()

    first = helper.pending_code_hook(machine.uc, a)
    second = helper.pending_code_hook(machine.uc, b)
    machine.uc.hook_add(UC_HOOK_CODE, lambda uc, pc, size, data: calls.append(('observer', pc)))
    first.arm()
    machine.cpu.run(2)
    assert calls == [('a', 0x1000), ('b', 0x1000), ('observer', 0x1000),
                     ('a', 0x1004), ('observer', 0x1004)]
    assert machine.cpu.reg(0) == 2
    assert not first.active and not second.active


@pytest.mark.parametrize('kind', ['stop', 'error', 'interrupt', 'recursive-start', 'nested-callback'])
def test_stops_errors_and_reentry_do_not_execute_later_members(pending_backend, kind):
    machine = core(pending_backend)
    group = native_group(machine)
    calls = []
    before = {name: machine.uc.__dict__.get(name) for name in ('emu_stop', 'emu_start')}

    def first(uc, pc, size, data):
        calls.append('first')
        if kind == 'stop': uc.emu_stop()
        elif kind == 'error': raise RuntimeError('sentinel')
        elif kind == 'interrupt': raise KeyboardInterrupt('sentinel')
        elif kind == 'recursive-start': uc.emu_start(0x1000, 0x1008, count=1)
        else: group._callbacks[1](uc._uch, pc, size, None)

    a = group.add(first)
    b = group.add(lambda *args: calls.append('later'))
    a.arm(); b.arm()
    if kind == 'stop':
        machine.cpu.run(2)
    else:
        error = KeyboardInterrupt if kind == 'interrupt' else RuntimeError
        with pytest.raises(error): machine.cpu.run(2)
    assert calls == ['first']
    assert machine.cpu.reg(0) == 0
    assert not group._dispatching
    assert {name: machine.uc.__dict__.get(name) for name in before} == before


@pytest.mark.parametrize('replacement', [False, True])
def test_stop_wrapper_preserves_existing_and_callback_installed_methods(pending_backend, replacement):
    machine = core(pending_backend)
    group = native_group(machine)
    standard = machine.uc.emu_stop
    calls = []
    def original(): calls.append('original'); standard()
    def installed(): calls.append('installed'); standard()
    machine.uc.emu_stop = original
    gate = None
    def consume(uc, *args):
        gate.disarm()
        uc.emu_stop()
        if replacement: uc.emu_stop = installed
    gate = group.add(consume)
    later = group.add(lambda *args: calls.append('later'))
    gate.arm()
    later.arm()
    machine.cpu.run(1)
    assert machine.uc.emu_stop is (installed if replacement else original)
    assert calls == ['original']


def test_cached_pre_dispatch_stop_is_explicitly_outside_group_contract(pending_backend):
    machine = core(pending_backend)
    group = native_group(machine)
    cached_stop = machine.uc.emu_stop
    calls = []
    first = group.add(lambda *args: (calls.append('first'), cached_stop()))
    later = group.add(lambda *args: calls.append('later'))
    first.arm(); later.arm()
    machine.cpu.run(1)
    # Unicorn exposes no public stop-request query. Only the supplied live
    # method marks this opt-in dispatcher; its users must not cache that method.
    assert calls == ['first', 'later']
    assert machine.cpu.reg(0) == 0 and group._state.stopped == 0


def test_group_limits_lifetime_and_close(pending_backend):
    machine = core(pending_backend)
    group = native_group(machine)
    calls = []
    with pytest.raises(TypeError): group.add(None)
    gate = group.add(lambda uc, pc, size, data: (calls.append(pc), uc.emu_stop()))
    gate.arm()
    del gate
    gc.collect()
    machine.cpu.run(1)
    assert calls == [0x1000]
    group._members[0].close()
    for _ in range(31): group.add(lambda *args: None)
    with pytest.raises(ValueError, match='32'): group.add(lambda *args: None)
    group.close(); group.close()
    assert group.hook is None
    assert not any(member.active for member in group._members)
    with pytest.raises(RuntimeError, match='closed'): group.add(lambda *args: None)
    with pytest.raises(RuntimeError, match='closed'): group._members[1].arm()
    with pytest.raises(RuntimeError): machine.cpu.native_hooks.enable_pending_code_group(machine.uc)


@pytest.mark.parametrize('operation', ['add', 'close'])
def test_registration_and_group_close_rejected_during_dispatch(pending_backend, operation):
    machine = core(pending_backend)
    group = native_group(machine)
    gate = group.add(lambda *args: group.add(lambda *args: None) if operation == 'add' else group.close())
    gate.arm()
    with pytest.raises(RuntimeError, match='dispatch'): machine.cpu.run(1)
    assert machine.cpu.reg(0) == 0
    assert not group._dispatching
    group.close()


def test_native_group_layout_and_inactive_flag(pending_backend):
    machine = core(pending_backend)
    group = native_group(machine)
    library = machine.cpu.native_hooks.library
    assert library.phoneemu_pending_group_size() == ctypes.sizeof(module._PendingGroupState)
    calls = []
    gate = group.add(lambda *args: calls.append(args[1]))
    machine.cpu.run(2)
    assert calls == [] and machine.cpu.reg(0) == 2
    other = core('python')
    with pytest.raises(ValueError, match='another engine'):
        machine.cpu.native_hooks.pending_code_hook(other.uc, lambda *args: None)
    gate.close()


@pytest.mark.parametrize('invalid', [None, 1, 'yes'])
def test_group_option_requires_boolean(invalid):
    with pytest.raises(ValueError, match='boolean'): CoreMachine(grouped_pending_hooks=invalid)


@pytest.fixture
def grouped_constructor(pending_backend, monkeypatch):
    native_group(core(pending_backend))
    original = CoreMachine.__init__
    def grouped(self, *args, **kwargs):
        kwargs['grouped_pending_hooks'] = True
        original(self, *args, **kwargs)
    monkeypatch.setattr(CoreMachine, '__init__', grouped)
    return pending_backend


@pytest.mark.parametrize('thumb', [False, True])
def test_grouped_alias_flush_preserves_translated_peer_code(grouped_constructor, monkeypatch, thumb):
    import test_memory_alias as fixture
    monkeypatch.setattr(fixture, 'BACKEND', 'native')
    fixture.test_guest_alias_store_invalidates_code_translated_through_rom(thumb)


def test_grouped_nor_restore_and_alias_flush_preserve_original_commands(grouped_constructor, monkeypatch):
    import test_ot715_flash_bus as fixture
    monkeypatch.setattr(fixture, 'BACKEND', 'native')
    fixture.test_original_halfword_commands_restore_array_and_completion_updates_both_views()


def test_grouped_cooperative_wait_preserves_original_load_and_successor(grouped_constructor):
    from test_ot715_poll_wait import test_original_load_commits_before_yield_without_executing_or_replacing_successor
    test_original_load_commits_before_yield_without_executing_or_replacing_successor('native')


def test_grouped_frame_return_preserves_original_handler_boundary(grouped_constructor, firmware):
    from test_ot715_frame_pacing import handler, test_original_handler_drains_a_new_coalesced_frame_before_committed_return
    fixture = handler.__wrapped__(firmware, SimpleNamespace(param='native'))
    machine = next(fixture)
    try:
        test_original_handler_drains_a_new_coalesced_frame_before_committed_return(machine)
    finally:
        with pytest.raises(StopIteration): next(fixture)
