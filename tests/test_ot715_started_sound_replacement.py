"""Native replacement before DATA retains real FIFO bytes and transport counts."""
import struct
import json

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from ot715.state import dispose
from ot715.key_sound_resources import PACKED_PARAMETERS
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_key_sound_stream import publish, action, exhausted
from test_ot715_prestart_sound_update import original_refresh_queue
from test_ot715_started_sound_update import started_refresh
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_key_sound_update import copied_update, release


def native_replacement_setup(machine, guard, control_completed=False):
    model = started_refresh(machine, guard)
    slot = original_refresh_queue(machine)
    publish(machine, guard, guard.SOUND_PARAMETER, (slot, slot + 2))
    machine.dsp_mailbox.advance(2)
    assert model.started_configured == ('started_configuration', 1, 2)
    action(machine, 3, 7, 4)
    machine.write(0x03098738, b'\1')
    _, ring, buffer = model.allocation
    machine.write(buffer, PACKED_PARAMETERS)
    machine.write(ring, struct.pack('<4HI', model.CAPACITY, 8, 0, 8, buffer))
    machine.write(0x0307EBAC, struct.pack('<IHH', model.SOURCE, 8, 8))
    publish(machine, guard, model.CONTROL, model.CONTROL_SOURCES)
    assert model.phase == 'started' and model.inflight == model.CONTROL
    if control_completed:
        machine.dsp_mailbox.advance(2)
        assert model.phase == 'controlled' and model.inflight is None
    # Isolate the next original request descriptor and unrelated timer clients.
    # The actual CD8624 setup stores, callback provenance and arm execute.
    packet = 0x03001200
    machine.write(packet, bytes(0x20))
    machine.w32(packet + 0x14, 5000)
    machine.write(packet + 0x18, bytes((0, 255, 255, 3)))
    machine.w32(0x03093D6C, packet)
    machine.write(0x03093DA4, bytes(2))
    machine.w32(0x25D4, 0x1B20)
    machine.cpu.set_reg(13, 0x03001000)
    machine.cpu.set_reg(14, 0x03CB515B)
    machine.cpu.set_reg(5, 0x03093D6C)
    def service(uc, pc, size, data):
        machine.cpu.return_call(100 if pc == 0x03C3B190 else 0)
    hooks = [machine._code_hook(service, pc) for pc in
             (0x03CC0F1C, 0x03CDB0FC, 0x03C3B190, 0x03CDB0DC, 0x03CDBA1C)]
    try:
        execute_original(machine, 0x03CD8624, 0x03CB515A)
    finally:
        for hook in hooks: machine.uc.hook_del(hook)
    assert model.replacement_setup is not None
    if not control_completed:
        machine.dsp_mailbox.advance(2)
    assert model.phase == 'controlled'
    action(machine, 2, 6, 3)
    return model, (0x0437, 1, 0x1CBA, 0, 0x04F5, 5000, 3 << 8, 255)


@pytest.mark.parametrize('control_completed', [False, True])
def test_original_predata_replacement_retains_only_published_bytes_without_fake_stop_release(guarded, control_completed):
    machine, guard = guarded
    model, packet = native_replacement_setup(machine, guard, control_completed)
    publish(machine, guard, packet, model.START_SOURCES)
    assert model.discarded_before_data == 1
    assert model.stops == model.releases == model.replies == model.acknowledgements == 0
    machine.dsp_mailbox.advance(2)
    assert model.starts == 2 and model.controls == 1 and model.request_id == 3
    assert model._pending_bytes() == PACKED_PARAMETERS
    assert model.start_retained == 8
    action(machine, 3, 7, 4)
    machine.write(0x03098738, b'\1')
    publish(machine, guard, model.CONTROL, model.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    exhausted(machine, model)
    publish(machine, guard, model.DATA, model.DATA_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert machine.dsp_mailbox.reply == (0x02B7, 3)
    assert model.replies == 1 and model.starts == 2 and model.discarded_before_data == 1
    assert model.stops == model.releases == model.superseded == model.cleanup.completions == 0


@pytest.mark.parametrize('mutation', ['witness', 'generation', 'request', 'packed', 'control',
                                      'allocation', 'ring', 'prefix', 'offset', 'reply'])
def test_replacement_start_rejects_missing_or_changed_owned_provenance(guarded, mutation):
    machine, guard = guarded
    model, packet = native_replacement_setup(machine, guard)
    _, ring, buffer = model.allocation
    if mutation == 'witness': model.replacement_setup = None
    elif mutation == 'generation': model.replacement_setup['old_generation'] = 2
    elif mutation == 'request': model.replacement_setup['request'] = 4
    elif mutation == 'packed': machine.factory_fallback.key_sound_resources.packed += 1
    elif mutation == 'control': model.controls = 0
    elif mutation == 'allocation': model.replacement_setup['allocation'] = tuple(v+4 for v in model.allocation)
    elif mutation == 'ring': machine.write(ring + 6, b'\7\0')
    elif mutation == 'prefix': machine.write(buffer, b'\xff')
    elif mutation == 'offset': machine.write(0x0307EBB2, bytes(2))
    elif mutation == 'reply': model.reply_pending = True
    with pytest.raises(Trap):
        publish(machine, guard, packet, model.START_SOURCES)
    assert model.discarded_before_data == 0
    assert model.starts == 1 and model.stops == model.releases == 0


def test_predata_replacement_witness_roundtrips_before_native_start(guarded, tmp_path):
    machine, guard = guarded
    model, packet = native_replacement_setup(machine, guard)
    path = tmp_path / 'native-replacement.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.key_sound_stream
        assert restored.replacement_setup == model.replacement_setup
        publish(clone, clone.dsp_mailbox.guard, packet, restored.START_SOURCES)
        clone.dsp_mailbox.advance(2)
        assert restored.discarded_before_data == 1 and restored.starts == 2
        assert restored.stops == restored.releases == restored.replies == 0
        assert restored._pending_bytes() == PACKED_PARAMETERS
        json.dumps(model.snapshot())
    finally:
        dispose(clone)


def original_replacement_cancel(machine, guard, mutation=None):
    model, _ = native_replacement_setup(machine, guard, control_completed=True)
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    machine.w32(0x25D4, 0x1B20)
    machine.factory_fallback.key_sound_resources.packed += 1
    machine.write(0x03098714, b'\1\1')
    machine.write(0x03093DA4, b'\1\0')
    machine.w32(0x03093D74, 0x03CD8689)
    machine.write(0x03093E0C, bytes(32))
    machine.write(0x03093E0B, b'\0')
    _, ring, buffer = model.allocation
    if mutation == 'request': machine.write(0x03098733, b'\4')
    elif mutation == 'generation': model.replacement_setup['old_generation'] = 2
    elif mutation == 'row': machine.factory_fallback.key_sound_resources.packed += 1
    elif mutation == 'ring': machine.write(ring + 2, b'\7\0')
    elif mutation == 'prefix': machine.write(buffer, b'\xff')
    elif mutation == 'code': machine.write(0x03CD86AC, bytes(2))
    def service(uc, pc, size, data):
        machine.cpu.return_call(100 if pc == 0x03C3B190 else 0)
    hooks = [machine._code_hook(service, pc) for pc in
             (0x03CC0F1C, 0x03CDB0FC, 0x03C3B190, 0x03CDB0DC)]
    machine.cpu.set_reg(13, 0x03001000)
    machine.cpu.set_reg(5, 0x03093D6C)
    try:
        execute_original(machine, 0x03CB5154, 0x03CB515A)
    finally:
        for hook in hooks: machine.uc.hook_del(hook)
        if mutation == 'code':
            machine.write(0x03CD86AC, machine.firmware.data[0x2D86AC:0x2D86AE])
    return model


def test_original_replacement_state1_cancel_stops_preceding_transport_with_new_driver_id(guarded):
    machine, guard = guarded
    model = original_replacement_cancel(machine, guard)
    assert model.request_id == 2 and model._native_request() == 3
    assert model.cancel_candidate['returned'] and model.cancel_candidate['armed']
    assert model.replacement_setup is None
    assert model.starts == model.controls == 1 and model.discarded_before_data == 0
    assert model.replies == model.acknowledgements == model.stops == model.releases == 0
    action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    publish(machine, guard, model.STOP, model.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert model.cancelled == model.stops == 1 and model.cancel_candidate is None
    assert model.cancelled_driver_request == 3 and model.request_id == 2
    assert model.replies == model.acknowledgements == model.discarded_before_data == 0
    machine.write(0x0307EBA7, b'\4')
    sound, slot = copied_update(machine, guard, model)
    publish(machine, guard, guard.SOUND_PARAMETER, (slot, slot + 2))
    machine.dsp_mailbox.advance(2)
    release(machine, guard, model)
    assert model.superseded == model.releases == 1 and model.phase == 'idle'
    assert model.cleanup.completions == model.discarded_before_data == 0
    assert model.replies == model.acknowledgements == 0 and machine.dsp_mailbox.reply is None


@pytest.mark.parametrize('mutation', ['request', 'generation', 'row', 'ring', 'prefix', 'code'])
def test_original_replacement_cancellation_rejects_changed_owned_request(guarded, mutation):
    machine, guard = guarded
    with pytest.raises(Trap):
        original_replacement_cancel(machine, guard, mutation)
    model = guard.key_sound_stream
    assert model.cancel_candidate is None and model.cancelled == 0
    assert model.stops == model.releases == model.discarded_before_data == 0


def test_owned_replacement_cancellation_roundtrips_both_request_ids_before_real_stop(guarded, tmp_path):
    machine, guard = guarded
    model = original_replacement_cancel(machine, guard)
    path = tmp_path / 'replacement-cancellation.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.key_sound_stream
        assert restored.cancel_candidate == model.cancel_candidate
        assert restored.request_id == 2 and restored._native_request() == 3
        action(clone, 8, 6, 3)
        clone.write(0x03098738, b'\0')
        publish(clone, clone.dsp_mailbox.guard, restored.STOP, restored.CONTROL_SOURCES)
        clone.dsp_mailbox.advance(2)
        assert restored.cancelled == restored.stops == 1
        assert restored.cancelled_driver_request == 3 and restored.request_id == 2
        assert restored.replies == restored.acknowledgements == restored.releases == 0
    finally:
        dispose(clone)
