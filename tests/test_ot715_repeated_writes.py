"""Two original OT shadow stores: filtering changes no native CPU/device state."""
import os

import pytest

from ot715.machine import OT715Machine
from ot715.state import dispose
from phoneemu.native_hooks import NativeHooks


class Trace:
    def __init__(self, categories=()):
        self.categories = set(categories)
        self.events = []

    def __call__(self, category, event, **fields):
        if category in self.categories:
            self.events.append((category, event, fields))


def phone(tmp_path, enabled, categories=()):
    firmware = os.environ.get('OT715_FIRMWARE')
    if not firmware:
        pytest.skip('OT715_FIRMWARE is required for original shadow stores')
    if not NativeHooks('auto').repeated_counter_available:
        pytest.skip('optional repeated-counter native extension is unavailable')
    return OT715Machine(firmware, native_hooks='native', native_repeat_writes=enabled,
                        trace=Trace(categories), output_dir=tmp_path, fresh_nvram=True,
                        read_only_nvram=True, audio_config={'enabled': False})


def original(instance, pc):
    if pc == 0x03C00942:
        instance.cpu.set_reg(0, 0x060028C8)
    elif pc == 0x03C0B1C4:
        instance.cpu.set_reg(4, 0x060028C0)
        instance.cpu.set_reg(6, 3)
    else:
        instance.cpu.set_reg(1, 0x06003000)
        instance.cpu.set_reg(0, 1)
    instance.cpu.branch(pc | 1)
    instance.cpu.run(1)
    assert instance.pending is None and instance.cpu.reg(15) == pc+2


def test_original_store_and_counter_sequences_have_identical_cpu_bus_irq_state(tmp_path):
    slow, fast = phone(tmp_path/'slow', False), phone(tmp_path/'fast', True)
    try:
        assert fast.repeat_writes.enabled
        for instance in (slow, fast):
            instance.irq_boundary.running = True
            instance.irq_gate_reads.begin_slice()
            try:
                for _ in range(40):
                    for pc in (0x03C00942, 0x03C0B1C4, 0x03C00942, 0x03C0B22A):
                        original(instance, pc)
                # Live observations must publish pending stores without
                # treating their ring rows as extra reads.
                assert instance.devices.reads == 80
                assert instance.devices.writes == 80
            finally:
                instance.irq_boundary.running = False
                instance.irq_gate_reads.end_slice()
        assert fast.cpu.snapshot() == slow.cpu.snapshot()
        assert fast.devices.snapshot() == slow.devices.snapshot()
        assert fast.irq.snapshot() == slow.irq.snapshot()
        assert fast.time == slow.time == 0
        assert fast.repeat_writes.fast_writes > 60
        # Unestablished 0x06003000 hardware remains an unknown retained shadow.
        assert any(r['operation']=='write' and r['address']==0x06003000 and not r['known']
                   for r in fast.devices.recent)
    finally:
        dispose(slow); dispose(fast)


@pytest.mark.parametrize('categories', [('mmio',), ('irq',)])
def test_detailed_trace_uses_all_original_callbacks(tmp_path, categories):
    instance = phone(tmp_path, True, categories)
    try:
        assert not instance.repeat_writes.enabled
        instance.trace.events.clear()
        for _ in range(4):
            instance.cpu.set_reg(4, 0x060028C0)
            instance.cpu.set_reg(6, 3)
            instance.cpu.branch(0x03C0B1C5)
            instance._run_cpu(1)
        assert instance.repeat_writes.fast_writes == 0
        assert instance.devices.writes == 4 and len(instance.trace.events) == 4
    finally:
        dispose(instance)


def test_direct_mutation_route_and_policy_changes_revoke_write_proofs(tmp_path):
    instance = phone(tmp_path, True)
    try:
        for _ in range(2):
            instance.cpu.set_reg(4, 0x060028C0)
            instance.cpu.set_reg(6, 3)
            instance.cpu.branch(0x03C0B1C5)
            instance._run_cpu(1)
        cache = instance.repeat_writes.cache
        assert cache.repeated.rule_count and cache.repeated.rules[0].enabled
        instance.devices.write(0x060028DC, 2, 0)
        assert not cache.repeated.rules[0].enabled
        instance.configure_host({'native_poll_cache': False})
        assert not instance.repeat_writes.enabled and cache.repeated.rule_count == 0
        instance.configure_host({'native_poll_cache': True})
        assert instance.repeat_writes.enabled
        instance.devices.route(0x06003000, 0x06003002, object())
        assert not instance.repeat_writes.enabled and cache.repeated.rule_count == 0
    finally:
        dispose(instance)


@pytest.mark.parametrize('value', [None, 0, 1, 'yes'])
def test_write_filter_selection_requires_bool_before_image_loading(tmp_path, value):
    with pytest.raises(ValueError, match='repeated-write selection must be boolean'):
        OT715Machine('no-firmware-opened', output_dir=tmp_path, native_repeat_writes=value)
