"""The real external image still creates a record through native SE transport."""
import os

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import load_profile


def test_real_firmware_native_record_creation_completes_with_default_allow_hle():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not firmware:
        pytest.skip('external OT208_UNLOCKED_FIRMWARE is required')
    machine = OT208Machine(firmware, load_profile('profiles/ot208-unlocked.toml'))
    codec = machine.security.nvram_codec

    def completed(uc, address, width, user):
        if codec.completed_encryptions:
            machine.pending = ('stop', 'native_nvram_created')
            uc.emu_stop()

    # After every output store, at the original inner wrapper return. The
    # callback only stops execution; it supplies no reply or guest-memory write.
    machine.uc.hook_add(UC_HOOK_CODE, completed, begin=0x080D691E, end=0x080D691E)
    assert machine.run(1000) == 'native_nvram_created'
    assert machine.security.completed_provisioning == 1
    assert codec.completed_encryptions == 1 and codec.completed_decryptions == 0
    assert codec._pending is machine.security.nvram_operation is None
    assert len(codec._registry) == 1
    block = next(iter(codec._registry.values()))
    provenance = dict(block.provenance)
    assert provenance['action'] == 'create' and provenance['created_in_runtime'] is True
    call = machine.native_security_calls[-1]
    assert call['nvram_provenance']['action'] == 'create'
    assert machine.read(call['destination'], call['length']) == block.ciphertext
    codec._checksum(block.plaintext, provenance['record_size'], provenance['packed_record_size'])
    assert machine.security.snapshot()['algorithm'] == 'UNKNOWN'
