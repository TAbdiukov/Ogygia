"""Run the OT-715 transfer against supplied original firmware and isolated NOR."""
from hashlib import sha256
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot715.display_views import native_view_id
from ot715.file_transfer import NativeFileTransfer, READ
from ot715.machine import OT715Machine
from ot715.melody_resources import MelodyResources
from ot715.profile import OT715Profile
from ot715.startup_settings import arm
from ot715.state import dispose


def run_until(machine, condition, limit):
    for _ in range(limit // 32):
        if condition():
            return
        assert machine.run(32) == 'budget_exhausted'
    assert condition(), f'Condition unmet at quantum {machine.quanta:#x}'


def test_native_media_transfer_rejects_duplicate_and_persists_through_cold_boot(tmp_path):
    image = os.environ.get('OT715_FIRMWARE')
    if not image:
        pytest.skip('Set OT715_FIRMWARE to the external KK188451 raw image')
    image = Path(image)
    image_bytes = image.read_bytes()
    source = tmp_path / 'Transfer test.seq'
    payload = next(item.data for item in MelodyResources(image_bytes).resources
                   if item.data.startswith(b'.SEQ') and len(item.data) > 1024)
    source.write_bytes(payload)
    nvram = tmp_path / 'phone.nv'

    def boot(name, *, sim):
        machine = OT715Machine(image, profile=OT715Profile(sim_inserted=sim), nvram=nvram,
                               output_dir=tmp_path / name,
                               audio_config={'enabled': False, 'playback': False})
        arm(machine, 'optimized-first')
        machine.display.dump_frames = False
        run_until(machine, lambda: native_view_id(machine, visible=True) == (0x19 if sim else 0x08), 20000)
        return machine

    writer = boot('writer', sim=True)
    try:
        transfer = NativeFileTransfer(writer)
        transfer.request(source)
        stages = set()
        while transfer.busy:
            stages.add(transfer.progress['stage'])
            assert writer.run(1) == 'budget_exhausted'
        receipt = transfer.last_result
        assert receipt['status'] == 'PASS', receipt
        assert {'waiting', 'sending', 'cleanup', 'verifying'} <= stages
        assert receipt['verified'] == receipt['accepted'] == len(payload)
        assert receipt['path'] == '/user_data/MELO/Transfer test.SEQ'
        assert receipt['sha256'] == sha256(payload).hexdigest()
        assert receipt['verification_complete'] and receipt['durable'] and nvram.is_file()

        transfer.request(source)
        run_until(writer, lambda: not transfer.busy, 10000)
        duplicate = transfer.last_result
        assert duplicate['status'] == 'FAIL' and duplicate['rejected'], duplicate
        assert duplicate['accepted'] == 0 and 'already exists' in duplicate['error']
    finally:
        dispose(writer)

    reader = boot('reader', sim=False)
    try:
        transfer = NativeFileTransfer(reader)
        native_reads = []
        reader.uc.hook_add(UC_HOOK_CODE, lambda uc, pc, width, data: native_reads.append(width),
                           begin=READ, end=READ)
        transfer.verify_existing(source)
        run_until(reader, lambda: not transfer.busy, 10000)
        reopened = transfer.last_result
        assert reopened['status'] == 'PASS', reopened
        assert reopened['file_id'] == receipt['file_id']
        assert reopened['verified'] == len(payload) and reopened['verification_complete']
        assert len(native_reads) > 2 and set(native_reads) == {2}
        assert reopened['sha256'] == receipt['sha256']
    finally:
        dispose(reader)
    assert image.read_bytes() == image_bytes
