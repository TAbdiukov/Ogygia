"""The approved external input is copied by actual firmware stores."""
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile


def test_real_unlocked_native_wrapper_copies_exact_supplied_secro_then_returns():
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external package is not configured')
    machine = OT208Machine(value, OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
                                               mode='ui-first', secro_policy='provided-clear'))
    def completed(uc, address, width, user):
        if machine.security.completed_provisioning:
            machine.pending = ('stop', 'native_secro_copied')
            uc.emu_stop()
    # Stop after the actual inner wrapper returns, after all guest stores.
    machine.uc.hook_add(UC_HOOK_CODE, completed, begin=0x080D691E, end=0x080D691E)
    assert machine.run(1000) == 'native_secro_copied'
    directory = Path(value)
    directory = directory if directory.is_dir() else directory.parent
    assert machine.read(0x1E5A8, 0x808) == (directory / 'SECURE_RO').read_bytes()
    assert machine.security.provisioned_words == 514
    assert machine.security.source_writes == machine.security.output_reads == 514
    assert machine.security.snapshot()['algorithm'] == 'UNKNOWN'
    assert machine.security.snapshot()['compatibility_not_authenticity']
    assert machine.display.frame_count == 1
