"""Real shutdown resource context; isolated native CPU outputs, no DSP reply."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.shutdown_audio_programming import NativeShutdownAudioProgramming, ASSET_ADDRESS, ASSET_SIZE
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.dsp_upsample_fir_copy import DESTINATION, STORE_PC, FRAME_SP
from ot208.audio_programming_cycle import CONFIGURATION, OPERATION
from phoneemu.savestates import load_state
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def actual():
    firmware, filename = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SHUTDOWN_FIR_STATE')
    if not firmware or not filename:
        pytest.skip('external unlocked image and genuine shutdown Feeling_Off pre-FIR archive required')
    path = Path(filename)
    diagnostic = json.loads(path.with_name('diagnostic.json').read_text())
    m = load_state(OT208Machine(firmware, OT208Profile(**diagnostic['settings'])), path)
    assert m.cpu.reg(15) == STORE_PC and m.instruction_clock() == 210544602
    assert m.virtual_commanded_off.snapshot()['issued_test_inputs'] == 1
    return m


@pytest.fixture
def f(actual):
    m = actual
    c = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)),
        regs=[m.cpu.reg(n) for n in range(16)], cpsr=m.cpu.cpsr, backing=deepcopy(m.board.afe.backing),
        previous=deepcopy(m.native_audio_programming_epoch._previous()),
        stop=deepcopy(m.audio_runtime_epochs.active.stop.snapshot()),
        off=deepcopy(m.audio_runtime_epochs.active.off.snapshot()),
        shutdown=deepcopy(m.audio_runtime_epochs.active.shutdown.snapshot()),
        zero=deepcopy(m.analog_shutdown_queued_zero.snapshot()),
        virtual=deepcopy(m.virtual_commanded_off.snapshot()), clear=deepcopy(m.opaque_afe_shutdown_clear.snapshot()),
        analog=deepcopy(m.analog_audio_power_request.snapshot()), afe=deepcopy(m.afe_pending_audio_start.snapshot()),
        sherif=deepcopy(m.board.sherif.snapshot()), words=deepcopy(m.board.sherif.known_words), clock=m.device_clock())
    def read(address, size):
        if 0x08000000 <= address < address + size <= 0x08400000:
            start = address-0x08000000
            return c.image[start:start+size]
        data, start = (c.sram, address-0x40000000) if address >= 0x40000000 else (c.low, address)
        return bytes(data[start:start+size])
    def previous():
        result = deepcopy(c.previous)
        for row in result['med']:
            row['shared_configuration_word'] = c.backing[CONFIGURATION]
            row['shared_pending_operation_word'] = c.backing[OPERATION]
        for row in result['vbi']:
            if 'med' in row:
                row['med']['shared_configuration_word'] = c.backing[CONFIGURATION]
                row['med']['shared_pending_operation_word'] = c.backing[OPERATION]
        return result
    c.kwargs = dict(memory_read=read, registers=lambda n:c.regs[n], previous_programming_snapshots=previous,
        stop_snapshot=lambda:c.stop, off_snapshot=lambda:c.off, analog_shutdown_snapshot=lambda:c.shutdown,
        shutdown_zero_snapshot=lambda:c.zero, virtual_off_snapshot=lambda:c.virtual, afe_clear_snapshot=lambda:c.clear,
        analog_power_snapshot=lambda:c.analog, afe_start_snapshot=lambda:c.afe,
        sherif_snapshot=lambda:c.sherif, sherif_words=lambda:c.words,
        sherif_write_count=lambda:c.sherif['counts']['writes'], device_clock=lambda:c.clock)
    c.owner = NativeShutdownAudioProgramming(c.image, c.backing, **c.kwargs)
    return c


def issue(f, **changes):
    return f.owner.write_override(**(dict(address=DESTINATION, width=2, value=0x88, pc=STORE_PC, sp=FRAME_SP) | changes))


def test_default_off_no_guest_inspection_or_input_budget(f):
    f.owner._read = lambda *args:pytest.fail('disabled owner inspected guest')
    f.owner._regs = lambda *args:pytest.fail('disabled owner inspected registers')
    assert not issue(f)
    state = f.owner.snapshot()
    assert state['phase'] == 'unissued' and state['captured_native_request'] is state['shutdown_asset'] is None
    assert state['native_queue_baseline'] is None and state['prefix_stores'] == []


def test_actual_resource99_is_exact_seven_track_feeling_off_smf(f):
    f.owner.enabled = True
    assert issue(f)
    descriptor = f.owner.snapshot()['shutdown_asset']
    assert descriptor['resource_id'] == 0x99 and descriptor['resource_name'] == 'Feeling_Off_mid'
    assert descriptor['asset_address'] == ASSET_ADDRESS and descriptor['asset_size'] == ASSET_SIZE
    assert descriptor['asset_sha256'] == 'dea0e9c22911f809a9415acd58e4802853338239b8c7b4c3c3b9481b46f099f7'
    data = f.image[ASSET_ADDRESS-0x08000000:ASSET_ADDRESS-0x08000000+ASSET_SIZE]
    cursor, lengths = 14, []
    while cursor < len(data):
        assert data[cursor:cursor+4] == b'MTrk'
        count = int.from_bytes(data[cursor+4:cursor+8], 'big')
        lengths.append(count); cursor += 8+count
    assert cursor == len(data) and lengths == [73,59,59,51,50,89,402]
    assert descriptor['smf_track_count'] == 7 and descriptor['smf_division'] == 480
    assert f.owner.snapshot()['captured_native_request']['source'] == 'continuously-observed-native-shutdown-asset-first-FIR-store'
    assert f.owner.snapshot()['native_queue_baseline']['am_cursor'] == 24
    f.owner.validate_state()


@pytest.mark.parametrize('bad', ['width','value','pc','sp','old-asset','catalog','resource-id','argument',
    'caller','track-count','parser','shutdown-flag','am','regqueue','analog-mask','op-mask','virtual-zero',
    'stop-frame','prior-fir','prior-med','prior-op','prior-vbi','code','source'])
def test_unproved_shutdown_asset_cannot_capture_any_output_or_rewrite_history(f, bad):
    f.owner.enabled = True
    changes = {}
    if bad in ('width','value','pc','sp'):
        changes[bad] = dict(width=4,value=0,pc=STORE_PC+2,sp=FRAME_SP+4)[bad]
    elif bad in ('old-asset','resource-id','argument','caller','track-count','parser','shutdown-flag','am','regqueue'):
        address = {'old-asset':0x1C9EC, 'resource-id':0x62374+22, 'argument':0x10E68+5,
            'caller':FRAME_SP+0x9C, 'track-count':FRAME_SP+0x18, 'parser':0x1C54C+8,
            'shutdown-flag':0x96A3D, 'am':0x45BB4, 'regqueue':0x45B7C}[bad]
        f.low[address] ^= 1
    elif bad in ('catalog','code','source'):
        at = dict(catalog=0x292AA8,code=0x1B6198,source=ASSET_ADDRESS-0x08000000)[bad]
        f.image = f.image[:at] + bytes([f.image[at]^1]) + f.image[at+1:]
    elif bad == 'analog-mask':f.analog['partial_control_word']['unknown_mask'] = 0
    elif bad == 'op-mask':f.clear['operation_partial_word']['unknown_mask'] = 0
    elif bad == 'virtual-zero':f.virtual['input']['zero_request_sha256'] = '0'*64
    elif bad == 'stop-frame':f.stop['request']['frame_sp'] = 0x27FE4
    elif bad == 'prior-fir':f.previous['fir'][0]['captured_writes'][0]['value'] ^= 1
    elif bad == 'prior-med':f.previous['med'][0]['captured_accesses'][1]['value'] ^= 1
    elif bad == 'prior-op':f.previous['operation'][0]['operation_partial_word']['known_mask'] = 0xFFFF
    else:f.previous['vbi'][3]['captured_notification']['proof']['enqueue_sha256'] = '0'*64
    before = deepcopy((f.previous,f.stop,f.off,f.shutdown,f.zero,f.virtual,f.clear,f.analog,f.afe,f.backing))
    with pytest.raises(Trap):issue(f, **changes)
    state = f.owner.snapshot()
    assert state['fir']['captured_halfwords'] == 0 and state['captured_native_request'] is None
    assert state['native_queue_baseline'] is None and state['shutdown_asset'] is None
    assert (f.previous,f.stop,f.off,f.shutdown,f.zero,f.virtual,f.clear,f.analog,f.afe,f.backing) == before


def test_original_native_fir_and_med_run_from_actual_shutdown_context(f):
    """Isolated original CPU leaf; no invented callback or request metadata."""
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
    from unicorn import arm_const as arm
    registers = tuple(getattr(arm,'UC_ARM_REG_R'+str(n)) for n in range(13)) + (
        arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)
    cpu = Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in ((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.cpsr)
    for register,value in zip(registers,f.regs):cpu.reg_write(register,value)
    owner = NativeShutdownAudioProgramming(f.image,f.backing,**(f.kwargs | dict(enabled=True,
        memory_read=cpu.mem_read,registers=lambda n:cpu.reg_read(registers[n]))))
    accesses=[]
    def read(cpu,offset,width,base):
        address,pc=base+offset,cpu.reg_read(registers[15])
        value=owner.read_override(address,width,pc=pc,sp=cpu.reg_read(registers[13]))
        assert value is not None
        accesses.append(('read',address,width,value,pc));return value
    def write(cpu,offset,width,value,base):
        address,pc=base+offset,cpu.reg_read(registers[15])
        assert owner.write_override(address,width,value,pc=pc,sp=cpu.reg_read(registers[13]))
        accesses.append(('write',address,width,value,pc))
    for base in (0x68100000,0x80400000):cpu.mmio_map(base,0x10000,read,base,write,base)
    cpu.hook_add(UC_HOOK_CODE,lambda cpu,pc,size,user:cpu.emu_stop() if pc==0x080D97D2 else None)
    before=deepcopy((f.previous,f.stop,f.off,f.shutdown,f.zero,f.virtual,f.clear,f.analog,f.afe))
    cpu.emu_start(STORE_PC|1,0,count=256)
    state=owner.snapshot()
    assert state['phase']=='await-enqueue' and state['fir']['captured_halfwords']==16 and state['med']['completed']
    assert len(accesses)==20 and all(row[2]==2 for row in accesses)
    assert [row[3]for row in accesses[-4:]]==[0x900,0x100,0x100,0x900]
    assert f.backing[OPERATION]==0 and f.backing[0x80500208]==0
    assert state['captured_am_enqueue'] is state['captured_am_dequeue'] is state['captured_notification'] is None
    assert bytes(cpu.mem_read(0,len(f.low)))==bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000,len(f.sram)))==bytes(f.sram)
    assert (f.previous,f.stop,f.off,f.shutdown,f.zero,f.virtual,f.clear,f.analog,f.afe)==before
    owner.validate_state()
    with pytest.raises(Trap):owner.read_override(OPERATION,2,pc=0x0818459C,sp=0x40005C14)


@pytest.mark.parametrize('bad', ['descriptor','request','fir','baseline','parents','phase','future-operation'])
def test_separate_owner_cannot_validate_lost_or_borrowed_state(f,bad):
    f.owner.enabled=True
    assert issue(f)
    owner=f.owner
    if bad=='descriptor':owner._shutdown_descriptor['resource_id']-=1
    elif bad=='request':owner._request['source']='continuously-observed-native-programming-store'
    elif bad=='fir':owner._fir._writes[0]['value']^=1
    elif bad=='baseline':owner._native_am_before=None
    elif bad=='parents':owner._parents_hash='0'*64
    elif bad=='phase':owner._phase='operation'
    else:owner._operation._issued=True
    with pytest.raises(ValueError):owner.validate_state()
