"""Supplied-image resource evidence and the current strict original boot limit."""
import hashlib
import os
from pathlib import Path

import pytest

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.resources import FLASH_BASE, REQUIRED_BOOT_TAGS, ROOT, inspect_directory
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def firmware():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to an external original OT-715 raw image')
    return Path(filename)


def test_external_physical_resource_chain_ends_at_erased_required_factory_tail(firmware):
    raw = firmware.read_bytes()
    directory = inspect_directory(raw)
    assert len(raw) == 0x600000
    assert directory['root'] == ROOT == 0x03BFC014
    assert len(directory['entries']) == 47
    assert directory['reason'] == 'erased linked record'
    assert directory['stop_address'] == 0x03FFE014
    assert directory['missing_boot_tags'] == list(REQUIRED_BOOT_TAGS)
    assert directory['entries'][0]['tag'] == 0x70
    assert directory['entries'][-1]['tag'] == 0x16
    assert directory['entries'][-1]['next'] == 0x03FFE014
    assert raw[-0x2000:] == b'\xff' * 0x2000
    for current, following in zip(directory['entries'], directory['entries'][1:]):
        assert current['next'] == following['address']


def test_external_native_boot_reaches_os_then_reports_erased_resource_without_patching(firmware, tmp_path):
    raw = firmware.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    events = []
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                           profile=OT715Profile(factory_resource_fallback=False),
                           trace=lambda category, event, **fields: events.append((category, event, fields)))
    with pytest.raises(Trap, match=r'OT715 resource blocker:.*requires tag 0x10.*0x03ffe014.*0xffffffff'):
        machine.run(1000, quantum=1000)
    assert machine.cpu.reg(15) == 0x03C2145A
    assert machine.cpu.reg(1) == 0x03FFE014
    assert machine.cpu.cpsr & 0x20
    assert all(machine.milestones.get(name) for name in (
        'MILESTONE_RESET_VECTOR', 'MILESTONE_RESET_HANDLER',
        'MILESTONE_THUMB_BOOTSTRAP', 'MILESTONE_OS_BOOTSTRAP'))
    assert not machine.milestones.get('MILESTONE_FIRST_TASK_CREATED')
    assert not machine.milestones.get('MILESTONE_FIRST_FRAMEBUFFER_WRITE')
    assert machine.tasks == []
    missing = [fields for category, event, fields in events
               if category == 'resource' and event == 'missing_record']
    assert len(missing) == 1
    assert missing[0]['address'] == 0x03FFE014 and missing[0]['requested_tag'] == 0x10
    assert machine.read(FLASH_BASE, len(raw)) == raw
    assert machine.read(0x03200000, 0x400000) == raw[0x200000:]
    assert bytes(machine.flash.data) == raw
    assert machine.firmware.sha256 == digest
    assert hashlib.sha256(firmware.read_bytes()).hexdigest() == digest
